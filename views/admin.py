import streamlit as st
from streamlit_option_menu import option_menu
import database as db
import utils
import pandas as pd
import plotly.express as px
from datetime import date, timedelta
import time
import os
import json

def painel_adm_filial(renderizar_sidebar=True):
    user = st.session_state.usuario
    id_filial = user['id_filial']
    perfil = user['perfil']
    
    eh_admin = perfil in ['adm_filial', 'lider']
    
    # --- AUTO-CORREÇÃO DE BANCO DE DADOS (PATCH DE LIMPEZA GERAL) ---
    
    # 1. Resolve o bug do 1º Grau antecipado (Sincroniza o relógio)
    db.executar_query("""
        UPDATE usuarios u
        SET data_ultimo_grau = (
            SELECT MAX(data_graduacao) 
            FROM historico_graduacoes 
            WHERE id_aluno = u.id
        )
        WHERE u.graus = 0 
        AND (
            u.data_ultimo_grau < (SELECT MAX(data_graduacao) FROM historico_graduacoes WHERE id_aluno = u.id)
            OR u.data_ultimo_grau IS NULL
        )
    """)

    # 2. Limpa solicitações duplicadas
    db.executar_query("""
        DELETE FROM solicitacoes_graduacao
        WHERE id NOT IN (
            SELECT MAX(id) FROM solicitacoes_graduacao 
            WHERE status IN ('Pendente', 'Aceito', 'Realizado') 
            GROUP BY id_aluno
        ) AND status IN ('Pendente', 'Aceito', 'Realizado')
    """)

    # 3. Restaura a faixa de quem ficou com "A Definir"
    db.executar_query("""
        UPDATE usuarios u
        SET faixa = COALESCE(
            (SELECT faixa FROM historico_graduacoes WHERE id_aluno = u.id AND faixa != 'A Definir' ORDER BY data_graduacao DESC LIMIT 1),
            'Branca'
        )
        WHERE faixa = 'A Definir'
    """)

    # =======================================================
    # --- NAVEGAÇÃO & SIDEBAR ---
    # =======================================================
    if renderizar_sidebar:
        nome_filial = db.executar_query("SELECT nome FROM filiais WHERE id=%s", (id_filial,), fetch=True)
        nome_f = nome_filial[0]['nome'] if nome_filial else "Filial"
        
        try: 
            st.sidebar.image("logoser.jpg", width=150)
        except: 
            pass
        
        st.sidebar.markdown(f"## {nome_f}")
        st.sidebar.caption(f"Olá, {user['nome_completo'].strip()}")
        st.sidebar.caption(f"🛡️ {utils.CARGOS.get(perfil, perfil).upper()}")
        st.sidebar.markdown("---")
        
        with st.sidebar:
            menu_selecionado = option_menu(
                menu_title=None, 
                options=["Painel", "Chamada", "Rankings", "Graduações", "Turmas", "Alunos"],
                icons=["bar-chart-fill", "check-square-fill", "trophy-fill", "mortarboard-fill", "calendar-week-fill", "people-fill"],
                menu_icon="cast", 
                default_index=0,
                styles={
                    "container": {"padding": "0!important", "background-color": "transparent"},
                    "icon": {"color": "#A0A0A0", "font-size": "18px"}, 
                    "nav-link": {"font-size": "15px", "text-align": "left", "margin":"0px", "--hover-color": "#262730"},
                    "nav-link-selected": {"background-color": "#E50914", "color": "white", "font-weight": "bold"},
                }
            )
        st.sidebar.markdown("---")
        
        if st.sidebar.button("Sair", width='stretch'):
            st.session_state.logado = False
            st.rerun()
    else:
        c_menu_btn, c_menu_info = st.columns([1.2, 2.8], vertical_alignment="center")
        with c_menu_btn:
            if st.button("☰ Mostrar Menu", key="mostrar_menu_admin", width='stretch'):
                st.session_state.sidebar_state = "expanded"
                st.rerun()
        with c_menu_info:
            st.caption("Menu lateral oculto — navegue pelas abas abaixo ou clique em Mostrar Menu.")

        menu_selecionado = option_menu(
            menu_title=None, 
            options=["Painel", "Chamada", "Rankings", "Graduações", "Turmas", "Alunos"],
            icons=["bar-chart-fill", "check-square-fill", "trophy-fill", "mortarboard-fill", "calendar-week-fill", "people-fill"],
            menu_icon="cast", 
            default_index=0,
            orientation="horizontal",
            styles={
                "container": {"padding": "0!important", "background-color": "transparent"},
                "icon": {"color": "#A0A0A0", "font-size": "18px"}, 
                "nav-link": {"font-size": "15px", "text-align": "center", "margin":"0px", "--hover-color": "#262730"},
                "nav-link-selected": {"background-color": "#E50914", "color": "white", "font-weight": "bold"},
            }
        )
        st.divider()

    # =======================================================
    # 1. DASHBOARD (PAINEL DE CONTROLE REPAGINADO)
    # =======================================================
    if menu_selecionado == "Painel":
        
        # --- AVISOS IMPORTANTES (ALERTA NO TOPO) ---
        avisos = db.executar_query("""
            SELECT titulo, mensagem FROM avisos 
            WHERE ativo=TRUE AND publico_alvo IN ('Todos', 'Admins Filiais', 'Professores') 
            ORDER BY id DESC LIMIT 1
        """, fetch=True)
        if avisos:
            st.markdown(f"""
            <div style="background-color: #3b0704; border-left: 5px solid #E50914; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                <h4 style="margin-top: 0; color: #ffcccc;">📢 {avisos[0]['titulo']}</h4>
                <p style="margin-bottom: 0; font-size: 14px;">{avisos[0]['mensagem']}</p>
            </div>
            """, unsafe_allow_html=True)
        
        # --- MÉTRICAS GLOBAIS (CARDS CUSTOMIZADOS HTML) ---
        dados_status = db.executar_query(
            "SELECT status_conta, COUNT(*) FROM usuarios WHERE id_filial=%s AND perfil IN ('aluno', 'monitor') AND COALESCE(anonimizado, FALSE)=FALSE GROUP BY status_conta",
            (id_filial,),
            fetch=True
        )
        mapa = {s: q for s, q in dados_status} if dados_status else {}
        qtd_pendentes = mapa.get('Pendente', 0)
        
        treinos_hoje = db.executar_query("SELECT COUNT(*) FROM checkins WHERE data_aula=CURRENT_DATE AND id_filial=%s AND validado=TRUE", (id_filial,), fetch=True)[0][0]
        
        html_cards = f"""
        <div style="display: flex; gap: 15px; flex-wrap: wrap; margin-bottom: 20px;">
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 20px; border-radius: 12px; border-top: 4px solid #00C851; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
                <p style="margin: 0; color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase;">✅ Ativos</p>
                <h2 style="margin: 5px 0 0 0; color: white;">{mapa.get('Ativo', 0)}</h2>
            </div>
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 20px; border-radius: 12px; border-top: 4px solid #ff4444; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
                <p style="margin: 0; color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase;">🚫 Inativos</p>
                <h2 style="margin: 5px 0 0 0; color: white;">{mapa.get('Inativo', 0)}</h2>
            </div>
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 20px; border-radius: 12px; border-top: 4px solid #ffbb33; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
                <p style="margin: 0; color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase;">⏳ Pendentes</p>
                <h2 style="margin: 5px 0 0 0; color: white;">{qtd_pendentes}</h2>
            </div>
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 20px; border-radius: 12px; border-top: 4px solid #33b5e5; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
                <p style="margin: 0; color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase;">🥋 Tatame Hoje</p>
                <h2 style="margin: 5px 0 0 0; color: white;">{treinos_hoje}</h2>
            </div>
        </div>
        """
        st.markdown(html_cards, unsafe_allow_html=True)

        # --- SEÇÃO DE APROVAÇÃO DE NOVOS ALUNOS ---
        if qtd_pendentes > 0:
            st.warning(f"🔔 Existem {qtd_pendentes} novos cadastros aguardando aprovação!")
            novos = db.executar_query(
                "SELECT id, nome_completo, faixa, graus, telefone, data_nascimento FROM usuarios WHERE id_filial=%s AND status_conta='Pendente' AND COALESCE(anonimizado, FALSE)=FALSE",
                (id_filial,),
                fetch=True
            )
            cols_new = st.columns(3)
            for i, novo in enumerate(novos):
                with cols_new[i % 3]:
                    with st.container(border=True):
                        idade_n = utils.calcular_idade_ano(novo['data_nascimento'])
                        st.markdown(f"**{novo['nome_completo'].strip()}**")
                        st.caption(f"🥋 {novo['faixa']} ({novo['graus']}º G) | 🎂 {idade_n} anos")
                        
                        b_aprov, b_recus = st.columns(2)
                        if b_aprov.button("✅ Aprovar", key=f"acp_p_{novo['id']}", width='stretch', type="primary"):
                            db.executar_query("UPDATE usuarios SET status_conta='Ativo' WHERE id=%s", (novo['id'],))
                            db.registrar_nova_faixa(novo['id'], novo['faixa'], manter_graus=True)
                            db.registrar_log_lgpd(novo['id'], "APROVACAO_CADASTRO", "Cadastro aprovado na administração.", id_ator=user['id'])
                            st.rerun()
                        if b_recus.button("❌ Recusar", key=f"rcs_p_{novo['id']}", width='stretch'):
                            db.executar_query("DELETE FROM usuarios WHERE id=%s", (novo['id'],))
                            st.rerun()
            st.divider()

        # --- BLOCO INTERMEDIÁRIO: GRÁFICO DE FAIXAS E ANIVERSARIANTES ---
        col_esq, col_dir = st.columns([1.2, 1])

        with col_esq:
            st.markdown("#### 📊 Distribuição de Faixas")
            dados_f = db.executar_query(
                "SELECT faixa, COUNT(*) as qtd FROM usuarios WHERE id_filial=%s AND status_conta='Ativo' AND perfil='aluno' AND COALESCE(anonimizado, FALSE)=FALSE GROUP BY faixa",
                (id_filial,),
                fetch=True
            )
            
            if dados_f:
                df_f = pd.DataFrame(dados_f, columns=['Faixa', 'Qtd'])
                c_map = {
                    'Branca': '#F0F0F0', 'Cinza/Branca': '#D3D3D3', 'Cinza': '#A9A9A9', 'Cinza/Preta': '#696969',
                    'Amarela/Branca': '#FFF7A1', 'Amarela': '#FFD700', 'Amarela/Preta': '#DAA520',
                    'Laranja/Branca': '#FFCBA4', 'Laranja': '#FF8C00', 'Laranja/Preta': '#CC7000',
                    'Verde/Branca': '#98FB98', 'Verde': '#228B22', 'Verde/Preta': '#006400',
                    'Azul': '#4169E1', 'Roxa': '#3B0A59', 'Marrom': '#8B4513', 'Preta': '#111111'
                }
                fig = px.pie(df_f, values='Qtd', names='Faixa', hole=0.5, color='Faixa', color_discrete_map=c_map)
                fig.update_layout(
                    margin=dict(t=20, b=20, l=0, r=0), 
                    height=320, 
                    paper_bgcolor='rgba(0,0,0,0)', 
                    plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='#A0A0A0')
                )
                st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
            else:
                st.caption("Sem dados de faixas cadastrados.")

        with col_dir:
            st.markdown("#### 🎂 Aniversariantes")
            sql_n = """
                SELECT nome_completo, data_nascimento, telefone, EXTRACT(DAY FROM data_nascimento) as dia
                FROM usuarios WHERE id_filial=%s AND status_conta='Ativo' AND COALESCE(anonimizado, FALSE)=FALSE
                AND EXTRACT(MONTH FROM data_nascimento) = EXTRACT(MONTH FROM CURRENT_DATE) ORDER BY dia
            """
            aniversariantes = db.executar_query(sql_n, (id_filial,), fetch=True)
            
            if aniversariantes:
                hoje_d = date.today().day
                for n in aniversariantes:
                    eh_h = int(n['dia']) == hoje_d
                    destaque = "background-color: #3b0704; border-color: #E50914;" if eh_h else ""
                    icone = "🎉 HOJE" if eh_h else f"Dia {int(n['dia']):02d}"
                    
                    with st.container(border=True):
                        if eh_h: st.markdown(f"<div style='{destaque} padding: 10px; border-radius: 8px;'>", unsafe_allow_html=True)
                        
                        st.markdown(f"**{icone}** - {n['nome_completo'].strip()}")
                        if eh_h:
                            t_n = ''.join(filter(str.isdigit, str(n['telefone'] or "")))
                            st.link_button("🥳 Enviar Parabéns", f"https://wa.me/55{t_n}?text=Parabéns!", type="primary", width='stretch')
                        
                        if eh_h: st.markdown("</div>", unsafe_allow_html=True)
            else:
                st.caption("Sem aniversários este mês.")

        st.divider()

        # --- BLOCO INFERIOR: ALERTA DE EVASÃO ---
        st.markdown("#### ⚠️ Alerta de Evasão")
        sql_evasao = """
            SELECT u.id, u.nome_completo, u.telefone, u.faixa, MAX(c.data_aula) as ultimo_treino
            FROM usuarios u 
            LEFT JOIN checkins c ON u.id = c.id_aluno
            WHERE u.id_filial=%s AND u.status_conta='Ativo' AND u.perfil='aluno' AND COALESCE(u.anonimizado, FALSE)=FALSE
            GROUP BY u.id, u.nome_completo, u.telefone, u.faixa
            HAVING MAX(c.data_aula) < CURRENT_DATE - INTERVAL '21 days' OR MAX(c.data_aula) IS NULL
            ORDER BY ultimo_treino ASC NULLS FIRST LIMIT 8
        """
        sumidos = db.executar_query(sql_evasao, (id_filial,), fetch=True)
        
        if sumidos:
            cols_evasao = st.columns(2)
            for idx, s in enumerate(sumidos):
                with cols_evasao[idx % 2]:
                    dias_s = (date.today() - s['ultimo_treino']).days if s['ultimo_treino'] else "∞"
                    cor_alerta = "red" if type(dias_s) == str or dias_s > 60 else "orange"
                    
                    with st.container(border=True):
                        c_n, c_z, c_i = st.columns([2.5, 1.2, 1.2], vertical_alignment="center")
                        c_n.markdown(f"**{s['nome_completo'].strip()}**<br><span style='color:{cor_alerta}; font-size:12px;'>Ausente há {dias_s} dias</span>", unsafe_allow_html=True)
                        
                        tel_s = ''.join(filter(str.isdigit, str(s['telefone'] or "")))
                        msg_s = f"Fala {s['nome_completo'].strip()}! Sentimos sua falta nos treinos da SER Jiu-Jitsu. Quando você volta pro tatame?"
                        c_z.link_button("💬 Cobrar", f"https://wa.me/55{tel_s}?text={msg_s}", width='stretch')
                        
                        if c_i.button("🚫 Inativar", key=f"ina_dash_{s['id']}", type="secondary", width='stretch'):
                            db.executar_query("UPDATE usuarios SET status_conta='Inativo' WHERE id=%s", (s['id'],))
                            st.toast(f"{s['nome_completo'].strip()} foi inativado.")
                            time.sleep(0.5)
                            st.rerun()
        else:
            st.success("Equipe engajada! Nenhum aluno com risco de evasão alto.")

    # =======================================================
    # 2. CHAMADA
    # =======================================================
    elif menu_selecionado == "Chamada":
        st.title("✅ Controle de Presença")

        sql_checkins = """
            SELECT c.id, u.id as id_aluno, u.nome_completo, u.faixa, t.nome as nome_turma
            FROM checkins c 
            JOIN usuarios u ON c.id_aluno = u.id 
            JOIN turmas t ON c.id_turma = t.id 
            WHERE c.id_filial=%s AND c.data_aula=CURRENT_DATE AND c.validado = FALSE 
        """
        pendencias = db.executar_query(sql_checkins, (id_filial,), fetch=True)
        
        if pendencias:
            with st.container(border=True):
                st.subheader(f"🔔 Check-ins Aguardando Validação ({len(pendencias)})")
                
                if st.button("⚡ Aprovar Todos", type="primary"):
                    for p in pendencias:
                        db.executar_query("UPDATE checkins SET validado=TRUE WHERE id=%s", (p['id'],))
                        db.executar_query("INSERT INTO presencas (id_aluno, data_presenca, metodo) VALUES (%s, CURRENT_DATE, 'Check-in')", (p['id_aluno'],))
                    st.success("Todos aprovados!"); time.sleep(0.5); st.rerun()

                cols_p = st.columns(4)
                for idx, p in enumerate(pendencias):
                    with cols_p[idx % 4]:
                        with st.container(border=True):
                            st.write(p['nome_completo'].strip())
                            st.caption(f"{p['faixa']} | {p['nome_turma']}")
                            
                            b_c1, b_c2 = st.columns(2)
                            if b_c1.button("✅", key=f"v_ok_{p['id']}", help="Confirmar"):
                                db.executar_query("UPDATE checkins SET validado=TRUE WHERE id=%s", (p['id'],))
                                db.executar_query("INSERT INTO presencas (id_aluno, data_presenca, metodo) VALUES (%s, CURRENT_DATE, 'Check-in')", (p['id_aluno'],))
                                st.rerun()
                            if b_c2.button("❌", key=f"v_no_{p['id']}", help="Recusar"):
                                db.executar_query("DELETE FROM checkins WHERE id=%s", (p['id'],))
                                st.rerun()
            st.divider()

        col_filtros, col_manual = st.columns([1, 2.5])
        
        with col_filtros:
            with st.container(border=True):
                st.markdown("#### ⚙️ Filtros")
                data_aula = st.date_input("📅 Data", value=date.today(), format="DD/MM/YYYY")
                data_br = data_aula.strftime('%d/%m/%Y')
                
                turmas_raw = db.executar_query("SELECT id, nome, horario FROM turmas WHERE id_filial=%s ORDER BY horario", (id_filial,), fetch=True)
                d_t = {f"{t['nome']} ({t['horario']})": t['id'] for t in turmas_raw} if turmas_raw else {}
                
                sel_turma_txt = st.selectbox("Selecione a Turma", ["Escolha uma Turma"] + list(d_t.keys()))
                id_t_filtro = d_t.get(sel_turma_txt)

        with col_manual:
            if id_t_filtro:
                st.subheader(f"📋 Chamada Manual ({data_br})")
                st.caption("👆 Toque no card do aluno para confirmar ou remover a presença instantaneamente.")

                alunos_turma = db.executar_query("SELECT id, nome_completo FROM usuarios WHERE id_turma=%s AND status_conta='Ativo' ORDER BY nome_completo", (id_t_filtro,), fetch=True)
                ids_presentes = [x[0] for x in db.executar_query("""
                    SELECT id_aluno FROM presencas 
                    WHERE data_presenca=%s AND id_aluno IN (SELECT id FROM usuarios WHERE id_turma=%s)
                """, (data_aula, id_t_filtro), fetch=True)]

                if alunos_turma:
                    cols_al = st.columns(2)
                    for idx, al in enumerate(alunos_turma):
                        is_p = al['id'] in ids_presentes
                        cor_icone = "✅" if is_p else "⬜"
                        tipo_botao = "primary" if is_p else "secondary"

                        with cols_al[idx % 2]:
                            if st.button(f"{cor_icone} {al['nome_completo'].strip()}", key=f"tap_man_{al['id']}", type=tipo_botao, width='stretch'):
                                if is_p:
                                    db.executar_query("DELETE FROM presencas WHERE data_presenca=%s AND id_aluno=%s", (data_aula, al['id']))
                                    db.executar_query("DELETE FROM checkins WHERE data_aula=%s AND id_aluno=%s AND id_turma=%s", (data_aula, al['id'], id_t_filtro))
                                else:
                                    db.executar_query("INSERT INTO presencas (id_aluno, data_presenca, metodo) VALUES (%s, %s, 'Manual')", (al['id'], data_aula))
                                    db.executar_query("INSERT INTO checkins (id_aluno, id_turma, id_filial, data_aula, validado) VALUES (%s, %s, %s, %s, TRUE)", (al['id'], id_t_filtro, id_filial, data_aula))
                                st.rerun()
                else:
                    st.caption("Nenhum aluno matriculado nesta turma.")
            else:
                st.info("👈 Selecione uma turma para realizar a chamada manual.")
                                
        if id_t_filtro:
            st.write("")
            st.divider()
            
            presentes_detalhes = db.executar_query("""
                SELECT u.nome_completo, u.faixa 
                FROM usuarios u 
                JOIN presencas p ON u.id = p.id_aluno 
                WHERE p.data_presenca = %s AND u.id_turma = %s
            """, (data_aula, id_t_filtro), fetch=True)
            
            total_p = len(presentes_detalhes) if presentes_detalhes else 0
            
            st.markdown(f"#### 🥋 Alunos no Tatame - {data_br} (Total: {total_p})")
            
            if presentes_detalhes:
                cores_map = {
                    'Branca': ('#FFFFFF', '#000000'), 'Cinza': ('#808080', '#FFFFFF'),
                    'Amarela': ('#FFFF00', '#000000'), 'Laranja': ('#FFA500', '#000000'),
                    'Verde': ('#008000', '#FFFFFF'), 'Azul': ('#0000FF', '#FFFFFF'),
                    'Roxa': ('#3B0A59', '#FFFFFF'), 'Marrom': ('#8B4513', '#FFFFFF'),
                    'Preta': ('#000000', '#FFFFFF')
                }
                html_badges = '<div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-start;align-items:center;width:100%;">'
                for p in presentes_detalhes:
                    bg, txt = cores_map.get(p['faixa'], ('#333333', '#FFFFFF'))
                    html_badges += f'<div style="background-color:{bg};color:{txt};padding:5px 14px;border-radius:18px;border:1px solid #555;font-size:13px;font-weight:500;white-space:nowrap;margin-bottom:4px;">{p["nome_completo"].strip()}</div>'
                html_badges += '</div>'
                st.markdown(html_badges, unsafe_allow_html=True)
            else:
                st.caption("Nenhum aluno confirmado nesta turma.")

    # =======================================================
    # 4. GRADUAÇÕES (LAYOUT LIMPO, COR POR GRAU E DATA RETROATIVA)
    # =======================================================
    elif menu_selecionado == "Graduações":
        st.title("🎓 Gestão de Graduações")

        ALUNOS_TREINO_ADULTO = {
            "emmanuel lucas feitosa gonçalves",
            "davi cavalcante rolim"
        }

        CORES_FAIXA_BADGE = {
            'Branca': ('#F5F5F5', '#111111'),
            'Cinza/Branca': ('#D3D3D3', '#111111'), 'Cinza': ('#8E8E93', '#FFFFFF'), 'Cinza/Preta': ('#48484A', '#FFFFFF'),
            'Amarela/Branca': ('#FFF3A1', '#111111'), 'Amarela': ('#FFD60A', '#111111'), 'Amarela/Preta': ('#B59410', '#FFFFFF'),
            'Laranja/Branca': ('#FFC896', '#111111'), 'Laranja': ('#FF9500', '#111111'), 'Laranja/Preta': ('#B36200', '#FFFFFF'),
            'Verde/Branca': ('#A3E4A1', '#111111'), 'Verde': ('#28A745', '#FFFFFF'), 'Verde/Preta': ('#155724', '#FFFFFF'),
            'Azul': ('#0056D2', '#FFFFFF'),
            'Roxa': ('#3B0A59', '#FFFFFF'),
            'Marrom': ('#6E3B1E', '#FFFFFF'),
            'Preta': ('#141414', '#FFFFFF'),
        }

        def render_badge_faixa(faixa, graus):
            bg, txt = CORES_FAIXA_BADGE.get(faixa, ('#333333', '#FFFFFF'))
            qtd_graus = max(0, int(graus or 0))
            ponteira_bg = '#E50914' if faixa == 'Preta' else '#111111'

            if qtd_graus == 0:
                marcas_html = "<span style='font-size:10px; opacity:0.85;'>0º</span>"
            else:
                tracinhos = []
                for g_idx in range(1, qtd_graus + 1):
                    cor_grau = '#E50914' if g_idx >= 5 else '#FFFFFF'
                    borda_grau = '1px solid rgba(255,255,255,0.55)' if g_idx >= 5 else '1px solid rgba(0,0,0,0.35)'
                    tracinhos.append(
                        f"<span style='display:inline-block; width:4px; height:12px; border-radius:2px; "
                        f"background:{cor_grau}; border:{borda_grau}; margin:0 1px;'></span>"
                    )
                marcas_html = "".join(tracinhos)

            ponteira_html = (
                f"<span style='display:inline-flex; align-items:center; background:{ponteira_bg}; color:#FFF; "
                f"padding:2px 6px; border-radius:4px; margin-left:7px; border:1px solid rgba(255,255,255,0.22);'>"
                f"{marcas_html}</span>"
            )
            return (
                f"<span style='display:inline-flex; align-items:center; background:{bg}; color:{txt}; "
                f"padding:3px 9px; border-radius:8px; font-size:12px; font-weight:700; "
                f"border:1px solid rgba(255,255,255,0.2);'>{faixa} {ponteira_html}</span>"
            )

        todas_solic = db.executar_query("""
            SELECT s.id, u.id as id_aluno, u.nome_completo, u.data_nascimento, s.faixa_atual, s.nova_faixa, s.status 
            FROM solicitacoes_graduacao s 
            JOIN usuarios u ON s.id_aluno=u.id 
            WHERE s.id_filial=%s AND s.status IN ('Pendente', 'Aceito', 'Realizado')
            AND s.id IN (
                SELECT MAX(id) FROM solicitacoes_graduacao 
                WHERE status IN ('Pendente', 'Aceito', 'Realizado') 
                GROUP BY id_aluno
            )
        """, (id_filial,), fetch=True) or []

        mapa_status_solic = {s['id_aluno']: s['status'] for s in todas_solic}
        pendentes = [s for s in todas_solic if s['status'] == 'Pendente']
        aceitos = [s for s in todas_solic if s['status'] == 'Aceito']

        c_filtro1, c_filtro2 = st.columns([1.2, 1.8])
        cat_radar = c_filtro1.radio("Público:", ["🥋 Adultos (16+)", "🧒 Kids (<16)"], horizontal=True)
        busca_grad = c_filtro2.text_input("🔍 Filtrar atleta por nome...", placeholder="Digite o nome do aluno...")

        todos_alunos_filial = db.executar_query("""
            SELECT id, nome_completo, faixa, graus, data_nascimento, data_ultimo_grau, data_inicio 
            FROM usuarios 
            WHERE id_filial=%s 
            AND status_conta='Ativo' 
            AND perfil='aluno'
            AND COALESCE(anonimizado, FALSE)=FALSE
            ORDER BY nome_completo
        """, (id_filial,), fetch=True) or []

        eh_visao_adulto = "Adultos" in cat_radar
        alunos_radar = []
        for a in todos_alunos_filial:
            nome_normalizado = " ".join((a['nome_completo'] or "").strip().lower().split())
            idade_atual = utils.calcular_idade_ano(a.get('data_nascimento'))
            no_grupo_adulto = (idade_atual >= 16) or (nome_normalizado in ALUNOS_TREINO_ADULTO)

            if eh_visao_adulto and no_grupo_adulto:
                alunos_radar.append(a)
            elif (not eh_visao_adulto) and (idade_atual < 16):
                alunos_radar.append(a)

        res_lote = db.executar_query("""
            SELECT p.id_aluno, COUNT(p.id) as total 
            FROM presencas p
            JOIN usuarios u ON p.id_aluno = u.id
            WHERE p.data_presenca > COALESCE(u.data_ultimo_grau, u.data_inicio)
            GROUP BY p.id_aluno
        """, fetch=True) or []
        mapa_presencas = {r['id_aluno']: r['total'] for r in res_lote}

        lista_aptos = []
        lista_todos_filtrados = []

        for a in alunos_radar:
            nome_limpo = a['nome_completo'].strip().title()
            if busca_grad and busca_grad.lower() not in nome_limpo.lower():
                continue

            total_p = mapa_presencas.get(a['id'], 0)
            apto, msg, troca = utils.calcular_status_graduacao(a, total_p)
            item = {**dict(a), 'nome_fmt': nome_limpo, 'total_p': total_p, 'apto': apto, 'msg': msg, 'troca': troca}
            lista_todos_filtrados.append(item)

            if apto and a['id'] not in mapa_status_solic:
                lista_aptos.append(item)

        st.markdown(f"""
        <div style="display: flex; gap: 15px; flex-wrap: wrap; margin: 10px 0 20px 0;">
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 16px 20px; border-radius: 12px; border-left: 4px solid #00C851;">
                <p style="margin: 0; color: #888; font-size: 12px; font-weight: bold; text-transform: uppercase;">🎯 Aptos Agora</p>
                <h2 style="margin: 4px 0 0 0; color: white;">{len(lista_aptos)}</h2>
            </div>
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 16px 20px; border-radius: 12px; border-left: 4px solid #ffbb33;">
                <p style="margin: 0; color: #888; font-size: 12px; font-weight: bold; text-transform: uppercase;">🟡 Indicações Pendentes</p>
                <h2 style="margin: 4px 0 0 0; color: white;">{len(pendentes)}</h2>
            </div>
            <div style="flex: 1; min-width: 150px; background-color: #151921; padding: 16px 20px; border-radius: 12px; border-left: 4px solid #33b5e5;">
                <p style="margin: 0; color: #888; font-size: 12px; font-weight: bold; text-transform: uppercase;">🔵 Exames Agendados</p>
                <h2 style="margin: 4px 0 0 0; color: white;">{len(aceitos)}</h2>
            </div>
        </div>
        """, unsafe_allow_html=True)

        tab_aptos, tab_exames, tab_radar = st.tabs([
            f"🎯 Aptos ({len(lista_aptos)})",
            f"📋 Exames & Indicações ({len(pendentes) + len(aceitos)})",
            f"📡 Radar Completo ({len(lista_todos_filtrados)})"
        ])

        with tab_aptos:
            if lista_aptos:
                cols_aptos = st.columns(3)
                for idx, a in enumerate(lista_aptos):
                    with cols_aptos[idx % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{a['nome_fmt']}**")
                            st.markdown(render_badge_faixa(a['faixa'], a['graus']), unsafe_allow_html=True)
                            st.markdown(f"<p style='color:#00C851; font-size:13px; font-weight:600; margin:10px 0;'>✅ {a['msg']}</p>", unsafe_allow_html=True)

                            if a['troca']:
                                if st.button("📝 Indicar p/ Exame", key=f"sol_{a['id']}", width='stretch', type="primary"):
                                    db.executar_query("""
                                        INSERT INTO solicitacoes_graduacao (id_aluno, id_filial, faixa_atual, nova_faixa, status)
                                        VALUES (%s, %s, %s, 'A Definir', 'Pendente')
                                    """, (a['id'], id_filial, a['faixa']))
                                    st.success("Indicação enviada!")
                                    time.sleep(0.6)
                                    st.rerun()
                            else:
                                data_grau_sel = st.date_input(
                                    "📅 Data do grau (hoje ou retroativa):",
                                    value=date.today(),
                                    max_value=date.today(),
                                    format="DD/MM/YYYY",
                                    key=f"dt_grau_{a['id']}"
                                )
                                if st.button("⚡ Conceder Grau", key=f"g_adm_{a['id']}", width='stretch', type="primary"):
                                    db.registrar_grau_direto(a['id'], user['id'], data_grau=data_grau_sel)
                                    st.balloons()
                                    st.success(f"Grau registrado em {data_grau_sel.strftime('%d/%m/%Y')}!")
                                    time.sleep(0.6)
                                    st.rerun()
            else:
                st.info("Nenhum aluno aguardando concessão de grau ou indicação nesta categoria.")

        with tab_exames:
            if eh_admin and pendentes:
                st.markdown("#### 🟡 Novas Indicações Aguardando Aceite")
                cols_pend = st.columns(3)
                for idx, p in enumerate(pendentes):
                    with cols_pend[idx % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{p['nome_completo'].strip().title()}**")
                            st.caption(f"Faixa Atual: **{p.get('faixa_atual') or 'Indefinida'}**")
                            b1, b2 = st.columns(2)
                            if b1.button("✅ Aceitar", key=f"aceit_{p['id']}", type="primary", width='stretch'):
                                db.executar_query("UPDATE solicitacoes_graduacao SET status='Aceito' WHERE id=%s", (p['id'],))
                                st.rerun()
                            if b2.button("❌ Recusar", key=f"recusa_{p['id']}", width='stretch'):
                                db.executar_query("DELETE FROM solicitacoes_graduacao WHERE id=%s", (p['id'],))
                                st.rerun()
                st.divider()

            st.markdown("#### 🔵 Exames Agendados (Lançar Resultado)")
            if aceitos:
                lista_cores = [
                    "Cinza/Branca", "Cinza", "Cinza/Preta",
                    "Amarela/Branca", "Amarela", "Amarela/Preta",
                    "Laranja/Branca", "Laranja", "Laranja/Preta",
                    "Verde/Branca", "Verde", "Verde/Preta",
                    "Azul", "Roxa", "Marrom", "Preta"
                ]
                cols_ex = st.columns(2)
                for idx, a in enumerate(aceitos):
                    faixa_at_a = a.get('faixa_atual') or 'Branca'
                    idade_ex = utils.calcular_idade_ano(a.get('data_nascimento'))
                    sugestao_faixa = utils.get_proxima_faixa_cor(faixa_at_a, idade_ex)
                    idx_padrao = lista_cores.index(sugestao_faixa) if sugestao_faixa in lista_cores else 0

                    with cols_ex[idx % 2]:
                        with st.container(border=True):
                            st.markdown(f"**{a['nome_completo'].strip().title()}**")
                            st.caption(f"Faixa Atual: **{faixa_at_a}** ➔ Sugestão: **{sugestao_faixa}**")
                            nova_cor = st.selectbox("Faixa Conquistada:", lista_cores, index=idx_padrao, key=f"sel_faixa_{a['id']}")

                            col_b1, col_b2 = st.columns(2)
                            if col_b1.button("✅ Aprovar no Exame", key=f"ok_ex_{a['id']}", type="primary", width='stretch'):
                                db.executar_query("UPDATE solicitacoes_graduacao SET nova_faixa=%s, status='Realizado' WHERE id=%s", (nova_cor, a['id']))
                                st.success("Enviado para homologação final!")
                                time.sleep(0.6)
                                st.rerun()
                            if col_b2.button("❌ Cancelar Exame", key=f"can_ex_{a['id']}", width='stretch'):
                                db.executar_query("DELETE FROM solicitacoes_graduacao WHERE id=%s", (a['id'],))
                                st.rerun()
            else:
                st.caption("Nenhum exame agendado no momento.")

        with tab_radar:
            if lista_todos_filtrados:
                cols_rad = st.columns(3)
                for i, a in enumerate(lista_todos_filtrados):
                    with cols_rad[i % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{a['nome_fmt']}**")
                            st.markdown(render_badge_faixa(a['faixa'], a['graus']), unsafe_allow_html=True)

                            if a['id'] in mapa_status_solic:
                                status_atual = mapa_status_solic[a['id']]
                                labels_fluxo = {
                                    'Pendente': ('#ffbb33', '⏳ Indicação enviada à gestão'),
                                    'Aceito': ('#33b5e5', '📋 Confirmado no exame'),
                                    'Realizado': ('#00C851', '🎓 Aprovado (aguardando diploma)')
                                }
                                cor_st, txt_st = labels_fluxo.get(status_atual, ('#A0A0A0', status_atual))
                                st.markdown(f"<p style='color:{cor_st}; font-size:13px; margin:8px 0 0 0;'>{txt_st}</p>", unsafe_allow_html=True)
                            else:
                                cor_st = '#00C851' if a['apto'] else '#ffbb33'
                                icone_st = '🔥' if (a['apto'] and a['troca']) else ('🎓' if a['apto'] else '⏳')
                                st.markdown(f"<p style='color:{cor_st}; font-size:13px; margin:8px 0 0 0;'>{icone_st} {a['msg']}</p>", unsafe_allow_html=True)
            else:
                st.info("Nenhum aluno encontrado com os filtros atuais.")

    # =======================================================
    # 5. TURMAS (VISUAL REFINADO + ELENCO ORGANIZADO)
    # =======================================================
    elif menu_selecionado == "Turmas":
        st.title("📅 Gestão de Turmas")
        
        tab_config, tab_elenco = st.tabs(["⚙️ Criar/Editar Turmas", "👥 Alunos na Turma"])
        
        with tab_config:
            if 'edit_turma_id' not in st.session_state: 
                st.session_state.edit_turma_id = None

            v_n, v_d, v_h, v_p, v_m = "", "", "", None, None
            lbl_b = "➕ Criar Nova Turma"
            expandido = False
            
            if st.session_state.edit_turma_id:
                d_t = db.executar_query("SELECT * FROM turmas WHERE id=%s", (st.session_state.edit_turma_id,), fetch=True)[0]
                v_n, v_d, v_h, v_p, v_m = d_t['nome'], d_t['dias'], d_t['horario'], d_t['id_professor'], d_t['id_monitor']
                lbl_b = "💾 Salvar Alterações"
                expandido = True
            
            with st.expander(f"{'✏️ Editando Turma' if st.session_state.edit_turma_id else '➕ Adicionar Nova Turma'}", expanded=expandido):
                with st.form("form_turma"):
                    c1, c2, c3 = st.columns(3)
                    nome_t = c1.text_input("Nome da Turma", value=v_n, placeholder="Ex: Kids, Adulto...")
                    dias_t = c2.text_input("Dias", value=v_d, placeholder="Ex: Seg/Qua/Sex")
                    hora_t = c3.text_input("Horário", value=v_h, placeholder="Ex: 19:30")
                    
                    cp, cm = st.columns(2)
                    profs = db.executar_query("SELECT id, nome_completo FROM usuarios WHERE id_filial=%s AND perfil IN ('professor', 'lider', 'adm_filial') AND status_conta='Ativo'", (id_filial,), fetch=True)
                    opt_p = {p['nome_completo'].strip(): p['id'] for p in profs} if profs else {}
                    idx_p = list(opt_p.values()).index(v_p) if v_p in opt_p.values() else 0
                    sel_p = cp.selectbox("Professor Responsável", list(opt_p.keys()), index=idx_p) if opt_p else None
                    
                    mons = db.executar_query("SELECT id, nome_completo FROM usuarios WHERE id_filial=%s AND perfil='monitor' AND status_conta='Ativo'", (id_filial,), fetch=True)
                    opt_m = {"--- Sem Monitor ---": None}
                    if mons: opt_m.update({m['nome_completo'].strip(): m['id'] for m in mons})
                    idx_m = list(opt_m.values()).index(v_m) if v_m in opt_m.values() else 0
                    sel_m = cm.selectbox("Monitor Auxiliar", list(opt_m.keys()), index=idx_m)
                    
                    btn_col1, btn_col2 = st.columns([1, 4])
                    if btn_col1.form_submit_button(lbl_b, type="primary"):
                        if nome_t and dias_t and hora_t and sel_p:
                            id_p_db = opt_p[sel_p]
                            id_m_db = opt_m[sel_m]
                            if st.session_state.edit_turma_id:
                                db.executar_query("UPDATE turmas SET nome=%s, dias=%s, horario=%s, id_professor=%s, id_monitor=%s WHERE id=%s", 
                                                 (nome_t, dias_t, hora_t, id_p_db, id_m_db, st.session_state.edit_turma_id))
                                st.session_state.edit_turma_id = None
                                st.success("Turma atualizada!")
                            else:
                                db.executar_query("INSERT INTO turmas (nome, dias, horario, id_professor, id_monitor, id_filial) VALUES (%s, %s, %s, %s, %s, %s)", 
                                                 (nome_t, dias_t, hora_t, id_p_db, id_m_db, id_filial))
                                st.success("Turma criada!")
                            time.sleep(1); st.rerun()
                        else: st.error("Preencha todos os campos obrigatórios.")
                    
                    if st.session_state.edit_turma_id:
                        if btn_col2.form_submit_button("❌ Cancelar"):
                            st.session_state.edit_turma_id = None; st.rerun()

            st.write("")
            st.markdown("#### 📍 Turmas Ativas")
            
            q_ts = """
                SELECT t.id, t.nome, t.dias, t.horario, u1.nome_completo as prof, u2.nome_completo as mon,
                (SELECT COUNT(*) FROM usuarios WHERE id_turma = t.id AND status_conta = 'Ativo') as total
                FROM turmas t
                LEFT JOIN usuarios u1 ON t.id_professor = u1.id
                LEFT JOIN usuarios u2 ON t.id_monitor = u2.id
                WHERE t.id_filial=%s ORDER BY t.horario
            """
            ts_list = db.executar_query(q_ts, (id_filial,), fetch=True)
            
            if ts_list:
                c_list = st.columns(2)
                for idx, t in enumerate(ts_list):
                    nome_prof = t['prof'].strip() if t['prof'] else 'Não definido'
                    monitor_html = (
                        f"<div style='margin-top:6px; font-size:13px; color:#A0A0A0;'>🧢 <strong>Monitor:</strong> {t['mon'].strip()}</div>"
                        if t['mon'] else ""
                    )

                    with c_list[idx % 2]:
                        with st.container(border=True):
                            st.markdown(f"""
                            <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:10px;">
                                <div style="font-size:18px; font-weight:700; color:#FFFFFF;">🥋 {t['nome']}</div>
                                <span style="background:#1E2430; color:#33b5e5; border:1px solid #2d3748; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700;">
                                    👥 {t['total']} alunos
                                </span>
                            </div>
                            <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
                                <span style="background:#191D26; color:#E2E8F0; border:1px solid #2a2d35; padding:4px 10px; border-radius:8px; font-size:12px;">
                                    🕒 {t['horario']}
                                </span>
                                <span style="background:#191D26; color:#CBD5E1; border:1px solid #2a2d35; padding:4px 10px; border-radius:8px; font-size:12px;">
                                    📅 {t['dias']}
                                </span>
                            </div>
                            <div style="background:#191D26; padding:10px 12px; border-radius:10px; border-left:3px solid #E50914; margin-bottom:12px;">
                                <div style="font-size:13px; color:#F8FAFC;">🛡️ <strong>Professor:</strong> {nome_prof}</div>
                                {monitor_html}
                            </div>
                            """, unsafe_allow_html=True)

                            c_btn1, c_btn2 = st.columns(2)
                            if c_btn1.button("✏️ Editar", key=f"edit_t_{t['id']}", width='stretch'):
                                st.session_state.edit_turma_id = t['id']; st.rerun()
                            if c_btn2.button("🗑️ Excluir", key=f"del_t_{t['id']}", width='stretch'):
                                db.executar_query("DELETE FROM turmas WHERE id=%s", (t['id'],)); st.rerun()
            else: st.info("Nenhuma turma cadastrada.")

        with tab_elenco:
            st.markdown("#### 👥 Organizar Alunos")
            t_gestao = db.executar_query("SELECT id, nome, horario FROM turmas WHERE id_filial=%s ORDER BY horario", (id_filial,), fetch=True)
            d_t_gestao = {f"{t['nome']} ({t['horario']})": t['id'] for t in t_gestao} if t_gestao else {}
            
            with st.container(border=True):
                cf1, cf2 = st.columns([1.4, 1.6])
                sel_t = cf1.selectbox("Selecione a Turma alvo:", list(d_t_gestao.keys()), key="gestao_elenco_sel") if d_t_gestao else None
                busca_elenco = cf2.text_input("🔍 Filtrar atleta...", placeholder="Buscar por nome...", key="busca_elenco_turma")
            
            if sel_t:
                id_t_alvo = d_t_gestao[sel_t]
                al_dentro_raw = db.executar_query("SELECT id, nome_completo, faixa FROM usuarios WHERE id_turma=%s AND status_conta='Ativo' ORDER BY nome_completo", (id_t_alvo,), fetch=True) or []
                al_fora_raw = db.executar_query("SELECT id, nome_completo, faixa FROM usuarios WHERE id_turma IS NULL AND id_filial=%s AND status_conta='Ativo' AND perfil IN ('aluno', 'monitor') ORDER BY nome_completo", (id_filial,), fetch=True) or []

                termo = (busca_elenco or "").strip().lower()
                al_dentro = [a for a in al_dentro_raw if not termo or termo in a['nome_completo'].lower()]
                al_fora = [a for a in al_fora_raw if not termo or termo in a['nome_completo'].lower()]

                col_dentro, col_fora = st.columns(2, gap="medium")
                
                with col_dentro:
                    with st.container(border=True):
                        st.markdown(f"""
                        <div style="display:flex; justify-content:space-between; align-items:center; background:#0f291a; border:1px solid #1e5636; padding:10px 14px; border-radius:10px; margin-bottom:12px;">
                            <span style="color:#4ade80; font-weight:700; font-size:14px;">✅ Alunos em {sel_t}</span>
                            <span style="background:#163d27; color:#86efac; padding:2px 9px; border-radius:999px; font-size:12px; font-weight:700;">{len(al_dentro)}</span>
                        </div>
                        """, unsafe_allow_html=True)

                        if al_dentro:
                            for a in al_dentro:
                                nome_fmt = " ".join(a['nome_completo'].strip().split()).title()
                                r_col1, r_col2 = st.columns([3.2, 1.1], vertical_alignment="center")
                                r_col1.markdown(f"<div style='padding:6px 4px; font-size:14px; color:#F1F5F9;'><strong>{nome_fmt}</strong> <span style='color:#94A3B8; font-size:12px;'>• {a['faixa']}</span></div>", unsafe_allow_html=True)
                                if r_col2.button("Remover", key=f"rem_al_{a['id']}", width='stretch', help="Remover da turma"):
                                    db.executar_query("UPDATE usuarios SET id_turma=NULL WHERE id=%s", (a['id'],)); st.rerun()
                        else:
                            st.caption("Nenhum aluno encontrado nesta turma.")

                with col_fora:
                    with st.container(border=True):
                        st.markdown(f"""
                        <div style="display:flex; justify-content:space-between; align-items:center; background:#2b230a; border:1px solid #665214; padding:10px 14px; border-radius:10px; margin-bottom:12px;">
                            <span style="color:#facc15; font-weight:700; font-size:14px;">⏳ Alunos aguardando turma</span>
                            <span style="background:#42350e; color:#fde047; padding:2px 9px; border-radius:999px; font-size:12px; font-weight:700;">{len(al_fora)}</span>
                        </div>
                        """, unsafe_allow_html=True)

                        if al_fora:
                            for a in al_fora:
                                nome_fmt = " ".join(a['nome_completo'].strip().split()).title()
                                r_col1, r_col2 = st.columns([3.2, 1.1], vertical_alignment="center")
                                r_col1.markdown(f"<div style='padding:6px 4px; font-size:14px; color:#F1F5F9;'><strong>{nome_fmt}</strong> <span style='color:#94A3B8; font-size:12px;'>• {a['faixa']}</span></div>", unsafe_allow_html=True)
                                if r_col2.button("➕ Add", key=f"add_al_{a['id']}", type="primary", width='stretch', help="Adicionar à turma"):
                                    db.executar_query("UPDATE usuarios SET id_turma=%s WHERE id=%s", (id_t_alvo, a['id'])); st.rerun()
                        else:
                            st.caption("Não há alunos sem turma.")

    # =======================================================
    # 6. GESTÃO DE ALUNOS (3 COLUNAS + TIMELINE + LGPD)
    # =======================================================
    elif menu_selecionado == "Alunos":
        st.title("👥 Gestão de Alunos")

        MESES_PT = {
            1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
            5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
            9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
        }

        CORES_FAIXA_ALUNO = {
            'Branca': ('#F5F5F5', '#111111'),
            'Cinza/Branca': ('#D3D3D3', '#111111'), 'Cinza': ('#8E8E93', '#FFFFFF'), 'Cinza/Preta': ('#48484A', '#FFFFFF'),
            'Amarela/Branca': ('#FFF3A1', '#111111'), 'Amarela': ('#FFD60A', '#111111'), 'Amarela/Preta': ('#B59410', '#FFFFFF'),
            'Laranja/Branca': ('#FFC896', '#111111'), 'Laranja': ('#FF9500', '#111111'), 'Laranja/Preta': ('#B36200', '#FFFFFF'),
            'Verde/Branca': ('#A3E4A1', '#111111'), 'Verde': ('#28A745', '#FFFFFF'), 'Verde/Preta': ('#155724', '#FFFFFF'),
            'Azul': ('#0056D2', '#FFFFFF'),
            'Roxa': ('#3B0A59', '#FFFFFF'),
            'Marrom': ('#6E3B1E', '#FFFFFF'),
            'Preta': ('#141414', '#FFFFFF'),
        }

        def render_faixa_aluno(faixa, graus):
            bg, txt = CORES_FAIXA_ALUNO.get(faixa, ('#333333', '#FFFFFF'))
            qtd_graus = max(0, int(graus or 0))
            ponteira_bg = '#E50914' if faixa == 'Preta' else '#111111'

            if qtd_graus == 0:
                marcas_html = "<span style='font-size:10px; opacity:0.85;'>0º</span>"
            else:
                tracinhos = []
                for g_idx in range(1, qtd_graus + 1):
                    cor_grau = '#E50914' if g_idx >= 5 else '#FFFFFF'
                    borda_grau = '1px solid rgba(255,255,255,0.55)' if g_idx >= 5 else '1px solid rgba(0,0,0,0.35)'
                    tracinhos.append(
                        f"<span style='display:inline-block; width:4px; height:11px; border-radius:2px; "
                        f"background:{cor_grau}; border:{borda_grau}; margin:0 1px;'></span>"
                    )
                marcas_html = "".join(tracinhos)

            ponteira_html = (
                f"<span style='display:inline-flex; align-items:center; background:{ponteira_bg}; color:#FFF; "
                f"padding:2px 6px; border-radius:4px; margin-left:6px; border:1px solid rgba(255,255,255,0.22);'>"
                f"{marcas_html}</span>"
            )
            return (
                f"<span style='display:inline-flex; align-items:center; background:{bg}; color:{txt}; "
                f"padding:2px 8px; border-radius:7px; font-size:12px; font-weight:700; "
                f"border:1px solid rgba(255,255,255,0.2);'>{faixa} {ponteira_html}</span>"
            )

        # --- SOLICITAÇÕES LGPD PENDENTES ---
        solicitacoes_lgpd = db.executar_query("""
            SELECT id, nome_completo, email, data_solicitacao_exclusao, anonimizado
            FROM usuarios
            WHERE id_filial=%s AND solicitacao_exclusao=TRUE AND COALESCE(anonimizado, FALSE)=FALSE
            ORDER BY data_solicitacao_exclusao ASC
        """, (id_filial,), fetch=True) or []

        if solicitacoes_lgpd:
            with st.container(border=True):
                st.warning(f"🔒 {len(solicitacoes_lgpd)} solicitação(ões) de exclusão/anonimização LGPD pendente(s)")
                for sl in solicitacoes_lgpd:
                    c_sl1, c_sl2, c_sl3 = st.columns([2.5, 1.2, 1.3], vertical_alignment="center")
                    dt_sl = sl['data_solicitacao_exclusao'].strftime('%d/%m/%Y %H:%M') if sl.get('data_solicitacao_exclusao') else "-"
                    c_sl1.markdown(f"**{sl['nome_completo'].strip().title()}** ({sl.get('email') or '-'}) — pedido em `{dt_sl}`")
                    if c_sl2.button("♻️ Anonimizar", key=f"anon_lgpd_{sl['id']}", type="primary", width='stretch'):
                        if db.anonimizar_usuario_lgpd(sl['id'], id_ator=user['id']):
                            st.success("Titular anonimizado conforme LGPD!")
                            time.sleep(0.6)
                            st.rerun()
                    if c_sl3.button("↩️ Manter Conta", key=f"keep_lgpd_{sl['id']}", width='stretch'):
                        db.executar_query("UPDATE usuarios SET solicitacao_exclusao=FALSE WHERE id=%s", (sl['id'],))
                        db.registrar_log_lgpd(sl['id'], "SOLICITACAO_EXCLUSAO_CANCELADA", "Solicitação encerrada sem anonimização.", id_ator=user['id'])
                        st.rerun()
            st.divider()

        with st.container(border=True):
            c_busca, c_turma, c_status = st.columns([2, 1, 1])
            busca_nome = c_busca.text_input("🔍 Buscar por nome...", placeholder="Digite o nome do aluno")
            
            turmas_f = db.executar_query("SELECT id, nome, horario FROM turmas WHERE id_filial=%s ORDER BY horario", (id_filial,), fetch=True)
            d_tf = {f"{t['nome']} ({t['horario']})": t['id'] for t in turmas_f} if turmas_f else {}
            
            sel_tf = c_turma.selectbox("📍 Filtrar Turma", ["Todas"] + list(d_tf.keys()))
            filtro_status = c_status.selectbox("📌 Status", ["Ativo", "Inativo", "Anonimizado", "Todos"], index=0)

        if st.session_state.get('aluno_edit_id'):
            id_ed = st.session_state['aluno_edit_id']
            dados_al = db.executar_query("SELECT * FROM usuarios WHERE id=%s", (id_ed,), fetch=True)
            
            if dados_al:
                al_dados = dados_al[0]
                with st.container(border=True):
                    st.subheader(f"📝 Editando Perfil: {' '.join(al_dados['nome_completo'].strip().split()).title()}")
                    with st.form("form_edicao_aluno_completo"):
                        c1, c2, c3 = st.columns([2, 1, 1])
                        novo_nome = c1.text_input("Nome Completo", value=al_dados['nome_completo'].strip())
                        novo_email = c2.text_input("E-mail (Login)", value=al_dados['email'] or "")
                        novo_tel = c3.text_input("Telefone", value=al_dados['telefone'] or "")
                        
                        c4, c5, c6, c7, c8 = st.columns([1.2, 0.8, 1.1, 1.1, 1.2])
                        lista_faixas = utils.ORDEM_FAIXAS
                        idx_f = lista_faixas.index(al_dados['faixa']) if al_dados['faixa'] in lista_faixas else 0
                        nova_faixa = c4.selectbox("Faixa Atual", lista_faixas, index=idx_f)
                        
                        novo_grau = c5.number_input("Graus", min_value=0, max_value=11, value=int(al_dados['graus'] or 0))
                        dt_ult_atual = al_dados.get('data_ultimo_grau') or al_dados.get('data_inicio') or date.today()
                        nova_data_grau = c6.date_input("Data Último Grau", value=dt_ult_atual, max_value=date.today(), format="DD/MM/YYYY")
                        nasc_padrao = al_dados['data_nascimento'] or date(2000, 1, 1)
                        nova_nasc = c7.date_input("Data Nascimento", value=nasc_padrao, format="DD/MM/YYYY")
                        
                        turmas_list = list(d_tf.keys())
                        nome_t_atual = [nome for nome, id_t in d_tf.items() if id_t == al_dados['id_turma']]
                        idx_t = turmas_list.index(nome_t_atual[0]) if nome_t_atual else 0
                        nova_turma = c8.selectbox("Turma Fixa", turmas_list, index=idx_t) if turmas_list else None
                        
                        st.write("")
                        cb1, cb2 = st.columns(2)
                        if cb1.form_submit_button("💾 Salvar Todas as Alterações", type="primary", width='stretch'):
                            faixa_antiga = al_dados['faixa']
                            grau_antigo = int(al_dados['graus'] or 0)
                            novo_grau_int = int(novo_grau)

                            db.executar_query("""
                                UPDATE usuarios 
                                SET nome_completo=%s, email=%s, telefone=%s, faixa=%s, graus=%s, data_ultimo_grau=%s, data_nascimento=%s, id_turma=%s 
                                WHERE id=%s
                            """, (novo_nome, novo_email, novo_tel, nova_faixa, novo_grau_int, nova_data_grau, nova_nasc, d_tf.get(nova_turma), id_ed))
                            
                            if nova_faixa != faixa_antiga or novo_grau_int != grau_antigo:
                                db.executar_query("""
                                    INSERT INTO historico_graduacoes (id_aluno, faixa, grau, data_graduacao, id_professor)
                                    VALUES (%s, %s, %s, %s, %s)
                                """, (id_ed, nova_faixa, novo_grau_int, nova_data_grau, user['id']))
                            elif nova_data_grau != al_dados.get('data_ultimo_grau'):
                                reg_existente = db.executar_query("""
                                    SELECT id FROM historico_graduacoes
                                    WHERE id_aluno=%s AND faixa=%s AND COALESCE(grau, 0)=%s
                                    ORDER BY data_graduacao DESC, id DESC LIMIT 1
                                """, (id_ed, nova_faixa, novo_grau_int), fetch=True)
                                if reg_existente:
                                    db.executar_query("""
                                        UPDATE historico_graduacoes
                                        SET data_graduacao=%s, id_professor=%s
                                        WHERE id=%s
                                    """, (nova_data_grau, user['id'], reg_existente[0]['id']))
                                else:
                                    db.executar_query("""
                                        INSERT INTO historico_graduacoes (id_aluno, faixa, grau, data_graduacao, id_professor)
                                        VALUES (%s, %s, %s, %s, %s)
                                    """, (id_ed, nova_faixa, novo_grau_int, nova_data_grau, user['id']))

                            db.registrar_log_lgpd(id_ed, "ATUALIZACAO_CADASTRO", "Dados cadastrais/técnicos atualizados pela gestão.", id_ator=user['id'])
                            st.session_state['aluno_edit_id'] = None
                            st.success("Cadastro atualizado!")
                            time.sleep(0.5)
                            st.rerun()
                            
                        if cb2.form_submit_button("❌ Cancelar", width='stretch'):
                            st.session_state['aluno_edit_id'] = None
                            st.rerun()
                st.divider()

        if st.session_state.get('promover_cargo_id'):
            id_p = st.session_state['promover_cargo_id']
            al_p = db.executar_query("SELECT nome_completo, perfil FROM usuarios WHERE id=%s", (id_p,), fetch=True)[0]
            with st.container(border=True):
                st.warning(f"Alterar cargo de {' '.join(al_p['nome_completo'].strip().split()).title()}?")
                n_perfil = st.selectbox("Novo Perfil:", ["aluno", "monitor", "professor"], index=0)
                cp1, cp2 = st.columns(2)
                if cp1.button("Confirmar Promoção", type="primary", width='stretch'):
                    db.executar_query("UPDATE usuarios SET perfil=%s WHERE id=%s", (n_perfil, id_p))
                    st.session_state['promover_cargo_id'] = None
                    st.success("Cargo atualizado!")
                    time.sleep(0.5); st.rerun()
                if cp2.button("Desistir", width='stretch'):
                    st.session_state['promover_cargo_id'] = None
                    st.rerun()
            st.divider()

        sql_alunos = """
            SELECT u.*, t.nome as nome_turma, t.horario as horario_turma
            FROM usuarios u
            LEFT JOIN turmas t ON u.id_turma = t.id
            WHERE u.id_filial = %s AND u.perfil IN ('aluno', 'monitor', 'professor')
        """
        params = [id_filial]

        if busca_nome:
            sql_alunos += " AND u.nome_completo ILIKE %s"
            params.append(f"%{busca_nome}%")
        if sel_tf != "Todas":
            sql_alunos += " AND u.id_turma = %s"
            params.append(d_tf[sel_tf])
        if filtro_status != "Todos":
            sql_alunos += " AND u.status_conta = %s"
            params.append(filtro_status)

        sql_alunos += " ORDER BY u.nome_completo ASC"
        alunos = db.executar_query(sql_alunos, tuple(params), fetch=True)

        if alunos:
            st.markdown(f"""
            <div style="display:flex; justify-content:space-between; align-items:center; margin:8px 0 14px 0;">
                <span style="color:#CBD5E1; font-size:13px; font-weight:600;">📋 Exibindo <strong>{len(alunos)}</strong> membros</span>
                <span style="color:#64748B; font-size:12px;">Filtro: <strong>{filtro_status}</strong> • Turma: <strong>{sel_tf}</strong></span>
            </div>
            """, unsafe_allow_html=True)

            cols_lista = st.columns(3)
            
            for idx, al in enumerate(alunos):
                nome_fmt = " ".join((al['nome_completo'] or "").strip().split()).title()
                dt_nasc = al['data_nascimento'].strftime('%d/%m/%Y') if al['data_nascimento'] else "--/--/----"
                turma_txt = al['nome_turma'] or "Sem turma"
                ativo_bool = al['status_conta'] == 'Ativo'
                cor_st_txt = "#4ade80" if ativo_bool else "#f87171"
                cargo_txt = f" • {al['perfil'].upper()}" if al['perfil'] != 'aluno' else ""
                lgpd_badge = "✅ LGPD" if al.get('lgpd_aceito') else "⚠️ Sem LGPD"

                with cols_lista[idx % 3]:
                    with st.container(border=True):
                        st.markdown(f"""
                        <div style="font-size:15px; font-weight:700; color:#F8FAFC; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" title="{nome_fmt}">
                            {nome_fmt}
                        </div>
                        <div style="font-size:11px; font-weight:700; color:{cor_st_txt}; margin-bottom:8px;">
                            ● {al['status_conta']}{cargo_txt} • <span style="color:#94A3B8;">{lgpd_badge}</span>
                        </div>
                        """, unsafe_allow_html=True)

                        bz, be, bu, bs = st.columns(4)
                        tel_l = ''.join(filter(str.isdigit, str(al['telefone'] or "")))
                        if tel_l and not al.get('anonimizado'):
                            bz.link_button("💬", f"https://wa.me/55{tel_l}", help="Chamar no WhatsApp", width='stretch')
                        else:
                            bz.button("—", key=f"no_zap_{al['id']}", disabled=True, help="Sem telefone ou anonimizado", width='stretch')
                        
                        if be.button("📝", key=f"btn_ed_{al['id']}", disabled=bool(al.get('anonimizado')), help="Editar cadastro", width='stretch'):
                            st.session_state['aluno_edit_id'] = al['id']
                            st.rerun()
                        
                        if bu.button("🆙", key=f"btn_up_{al['id']}", disabled=bool(al.get('anonimizado')), help="Alterar cargo", width='stretch'):
                            st.session_state['promover_cargo_id'] = al['id']
                            st.rerun()

                        if bs.button("🔄", key=f"btn_st_{al['id']}", disabled=bool(al.get('anonimizado')), help="Alternar Ativo/Inativo", width='stretch'):
                            n_st = "Inativo" if al['status_conta'] == "Ativo" else "Ativo"
                            db.executar_query("UPDATE usuarios SET status_conta=%s WHERE id=%s", (n_st, al['id']))
                            st.rerun()

                        st.markdown(f"""
                        <div style="display:flex; align-items:center; flex-wrap:wrap; gap:6px; margin:10px 0 6px 0;">
                            {render_faixa_aluno(al['faixa'], al['graus'])}
                            <span style="background:#191D26; color:#CBD5E1; border:1px solid #2a2d35; padding:2px 7px; border-radius:7px; font-size:11px;">
                                📍 {turma_txt}
                            </span>
                            <span style="background:#191D26; color:#94A3B8; border:1px solid #2a2d35; padding:2px 7px; border-radius:7px; font-size:11px;">
                                🎂 {dt_nasc}
                            </span>
                        </div>
                        """, unsafe_allow_html=True)

                        with st.expander("📊 Histórico e Presenças"):
                            pres_rows = db.executar_query("""
                                SELECT DISTINCT data_presenca 
                                FROM presencas 
                                WHERE id_aluno=%s 
                                ORDER BY data_presenca DESC
                            """, (al['id'],), fetch=True) or []

                            grad_rows = db.executar_query("""
                                SELECT id, faixa, grau, data_graduacao 
                                FROM historico_graduacoes 
                                WHERE id_aluno=%s 
                                ORDER BY id DESC
                            """, (al['id'],), fetch=True) or []

                            total_aulas = len(pres_rows)

                            grad_unicas = []
                            vistos_conquista = set()
                            for g in grad_rows:
                                dt_g = g.get('data_graduacao')
                                if not dt_g:
                                    continue
                                grau_num = int(g['grau'] or 0)
                                chave_conquista = (g['faixa'], grau_num)
                                if chave_conquista in vistos_conquista:
                                    continue
                                vistos_conquista.add(chave_conquista)
                                grad_unicas.append(g)

                            grad_unicas.sort(key=lambda x: (x['data_graduacao'], x['id']), reverse=True)

                            marcos_por_data = {}
                            if al.get('data_inicio'):
                                marcos_por_data.setdefault(al['data_inicio'], []).append("🚀 Início")

                            for g in reversed(grad_unicas):
                                dt_g = g.get('data_graduacao')
                                grau_num = int(g['grau'] or 0)
                                if grau_num > 0:
                                    desc_marco = f"🥋 {grau_num}º grau ({g['faixa']})"
                                else:
                                    desc_marco = f"🥋 Faixa {g['faixa']}"
                                if desc_marco not in marcos_por_data.get(dt_g, []):
                                    marcos_por_data.setdefault(dt_g, []).append(desc_marco)

                            datas_presenca = {r['data_presenca'] for r in pres_rows if r.get('data_presenca')}
                            todas_datas = sorted(datas_presenca.union(marcos_por_data.keys()), reverse=True)

                            st.markdown(f"""
                            <div style="display:flex; justify-content:space-between; align-items:center; background:#191D26; border:1px solid #2a2d35; border-radius:8px; padding:6px 10px; margin-bottom:8px;">
                                <span style="font-size:11px; color:#94A3B8; font-weight:600;">Total de Aulas</span>
                                <span style="font-size:14px; font-weight:700; color:#4ade80;">{total_aulas}</span>
                            </div>
                            """, unsafe_allow_html=True)

                            if todas_datas:
                                grupos_mes = {}
                                for dt_item in todas_datas:
                                    chave = (dt_item.year, dt_item.month)
                                    grupos_mes.setdefault(chave, []).append(dt_item)

                                for idx_mes, ((ano_m, mes_m), lista_dt) in enumerate(grupos_mes.items()):
                                    aulas_no_mes = sum(1 for d in lista_dt if d in datas_presenca)
                                    titulo_mes = f"🗓️ {MESES_PT[mes_m]}/{ano_m} ({aulas_no_mes} {'aula' if aulas_no_mes == 1 else 'aulas'})"

                                    with st.expander(titulo_mes, expanded=(idx_mes == 0)):
                                        linhas_html = []
                                        for d in lista_dt:
                                            dt_fmt = d.strftime('%d/%m/%Y')
                                            tags = marcos_por_data.get(d, [])
                                            teve_treino = d in datas_presenca

                                            if tags:
                                                txt_marco = " • ".join(tags)
                                                linhas_html.append(
                                                    f"<div style='padding:4px 6px; margin-bottom:4px; background:#231b15; "
                                                    f"border-left:3px solid #f59e0b; border-radius:5px; font-size:11px; color:#FDE68A;'>"
                                                    f"<strong>{dt_fmt}</strong> - {txt_marco}</div>"
                                                )
                                            elif teve_treino:
                                                linhas_html.append(
                                                    f"<div style='padding:3px 6px; margin-bottom:3px; font-size:11px; color:#CBD5E1; "
                                                    f"border-bottom:1px solid rgba(255,255,255,0.05);'>"
                                                    f"<strong>{dt_fmt}</strong> - ✅ Treino</div>"
                                                )
                                        st.markdown("".join(linhas_html), unsafe_allow_html=True)
                            else:
                                st.caption("Sem histórico de treinos ou graduações.")

                        if eh_admin and not al.get('anonimizado'):
                            with st.expander("🔒 Ações LGPD"):
                                if st.button("📥 Exportar JSON", key=f"exp_adm_{al['id']}", width='stretch'):
                                    dados_exp = db.exportar_dados_titular_lgpd(al['id'], id_ator=user['id'])
                                    if dados_exp:
                                        st.session_state[f"adm_json_{al['id']}"] = json.dumps(dados_exp, ensure_ascii=False, indent=2)
                                if st.session_state.get(f"adm_json_{al['id']}"):
                                    st.download_button(
                                        "⬇️ Baixar JSON",
                                        data=st.session_state[f"adm_json_{al['id']}"],
                                        file_name=f"lgpd_titular_{al['id']}.json",
                                        mime="application/json",
                                        key=f"dl_adm_{al['id']}",
                                        width='stretch'
                                    )
                                if st.button("♻️ Anonimizar Titular", key=f"anon_card_{al['id']}", width='stretch'):
                                    if db.anonimizar_usuario_lgpd(al['id'], id_ator=user['id']):
                                        st.success("Dados anonimizados!")
                                        time.sleep(0.5)
                                        st.rerun()
        else:
            st.warning("Nenhum membro encontrado.")

        if eh_admin:
            st.divider()
            with st.expander("📜 Registro de Auditoria LGPD (logs_lgpd)"):
                logs_rows = db.executar_query("""
                    SELECT l.criado_em, l.acao, l.detalhes, u.nome_completo as titular, l.id_ator
                    FROM logs_lgpd l
                    LEFT JOIN usuarios u ON l.id_usuario = u.id
                    WHERE u.id_filial = %s OR u.id_filial IS NULL
                    ORDER BY l.criado_em DESC, l.id DESC
                    LIMIT 50
                """, (id_filial,), fetch=True) or []
                if logs_rows:
                    df_logs = pd.DataFrame([dict(r) for r in logs_rows])
                    st.dataframe(df_logs, width='stretch')
                else:
                    st.caption("Nenhum evento LGPD registrado até o momento.")

    # =======================================================
    # 7. RANKING "CASCA GROSSA"
    # =======================================================
    elif menu_selecionado == "Rankings":
        st.title("🏆 Rankings e Conquistas")

        with st.container(border=True):
            c_cat, _ = st.columns([2, 1])
            categoria_ranking = c_cat.radio("Selecione a Categoria:", ["🥋 Adultos (16+)", "🧒 Kids (até 15)"], horizontal=True)
            
            if "Adultos" in categoria_ranking:
                filtro_idade_sql = "AND EXTRACT(YEAR FROM age(CURRENT_DATE, u.data_nascimento)) >= 16"
            else:
                filtro_idade_sql = "AND EXTRACT(YEAR FROM age(CURRENT_DATE, u.data_nascimento)) < 16"

        st.markdown(f"### 🦍 Ranking Casca Grossa (Mês) - {categoria_ranking.split(' ')[1]}")
        
        sql_mes = f"""
            SELECT u.nome_completo, u.faixa, COUNT(p.id) as treinos
            FROM presencas p 
            INNER JOIN usuarios u ON p.id_aluno = u.id
            WHERE u.id_filial = %s 
              AND EXTRACT(MONTH FROM p.data_presenca) = %s 
              AND EXTRACT(YEAR FROM p.data_presenca) = %s
              {filtro_idade_sql}
            GROUP BY u.nome_completo, u.faixa 
            ORDER BY treinos DESC, u.nome_completo ASC
        """
        rank_mes = db.executar_query(sql_mes, (id_filial, date.today().month, date.today().year), fetch=True)

        if rank_mes:
            cols_p = st.columns(3)
            medalhas_p = [("🥇 1º", "#FFD700"), ("🥈 2º", "#C0C0C0"), ("🥉 3º", "#CD7F32")]
            for i in range(min(3, len(rank_mes))):
                with cols_p[i]:
                    with st.container(border=True):
                        label, cor = medalhas_p[i]
                        st.markdown(f"<h4 style='text-align:center; color:{cor}; margin:0;'>{label}</h4>", unsafe_allow_html=True)
                        st.markdown(f"<p style='text-align:center; font-weight:bold; margin:0;'>{rank_mes[i]['nome_completo'].strip()}</p>", unsafe_allow_html=True)
                        st.markdown(f"**{rank_mes[i]['treinos']} treinos**", help="Total do mês")
            
            if len(rank_mes) > 3:
                with st.expander("Ver classificação completa"):
                    st.dataframe(pd.DataFrame(rank_mes[3:], columns=['nome_completo', 'faixa', 'treinos']), width='stretch')
        else:
            st.info("Nenhum treino registrado nesta categoria este mês.")

        st.divider()

        st.markdown(f"### 🏅 Quadro de Medalhas - {categoria_ranking.split(' ')[1]}")
        col_medalhas, col_lancar = st.columns([1.5, 1])

        with col_medalhas:
            sql_comp = f"""
                SELECT u.nome_completo, SUM(hc.pontos) as total
                FROM historico_competicoes hc 
                INNER JOIN usuarios u ON hc.id_aluno = u.id
                WHERE u.id_filial = %s AND hc.status = 'Aprovado' 
                  AND EXTRACT(YEAR FROM hc.data_competicao) = %s
                  {filtro_idade_sql}
                GROUP BY u.nome_completo ORDER BY total DESC
            """
            rank_comp = db.executar_query(sql_comp, (id_filial, date.today().year), fetch=True)
            
            if rank_comp:
                for rc in rank_comp:
                    with st.container(border=True):
                        c_n, c_p = st.columns([3, 1])
                        c_n.write(f"🏆 {rc['nome_completo'].strip()}")
                        c_p.markdown(f"**{rc['total']} pts**")
            else:
                st.info("Sem medalhas aprovadas este ano.")

            med_pend = db.executar_query(f"""
                SELECT h.id, u.nome_completo, h.nome_campeonato, h.medalha
                FROM historico_competicoes h 
                INNER JOIN usuarios u ON h.id_aluno = u.id
                WHERE u.id_filial = %s AND h.status = 'Pendente' {filtro_idade_sql}
            """, (id_filial,), fetch=True)
            
            if med_pend:
                st.warning(f"🔔 {len(med_pend)} Medalhas para Aprovar")
                for mp in med_pend:
                    with st.container(border=True):
                        st.write(f"{mp['nome_completo'].strip()} - {mp['medalha']}")
                        st.caption(f"Torneio: {mp['nome_campeonato']}")
                        b1, b2 = st.columns(2)
                        if b1.button("✅ Sim", key=f"acc_{mp['id']}"):
                            db.executar_query("UPDATE historico_competicoes SET status='Aprovado' WHERE id=%s", (mp['id'],))
                            st.rerun()
                        if b2.button("❌ Não", key=f"rec_{mp['id']}"):
                            db.executar_query("UPDATE historico_competicoes SET status='Recusado' WHERE id=%s", (mp['id'],))
                            st.rerun()

        with col_lancar:
            with st.container(border=True):
                st.markdown("##### 🏅 Lançar Medalha")
                sql_lista_alunos = f"""
                    SELECT u.id, u.nome_completo 
                    FROM usuarios u 
                    WHERE u.id_filial = %s AND u.status_conta = 'Ativo' {filtro_idade_sql} 
                    ORDER BY u.nome_completo
                """
                alunos_f = db.executar_query(sql_lista_alunos, (id_filial,), fetch=True)
                opts_al = {al['nome_completo'].strip(): al['id'] for al in alunos_f} if alunos_f else {}
                
                with st.form("form_medalha_adm", clear_on_submit=True):
                    al_sel = st.selectbox("Atleta", list(opts_al.keys())) if opts_al else None
                    med_tipo = st.selectbox("Medalha", ["Ouro", "Prata", "Bronze", "Participação"])
                    torneio = st.text_input("Campeonato")
                    if st.form_submit_button("Registrar Conquista", width='stretch', type="primary"):
                        if al_sel and torneio:
                            pts = {"Ouro": 9, "Prata": 3, "Bronze": 1, "Participação": 0.5}[med_tipo]
                            db.executar_query("""
                                INSERT INTO historico_competicoes (id_aluno, id_filial, nome_campeonato, medalha, pontos, status, data_competicao) 
                                VALUES (%s, %s, %s, %s, %s, 'Aprovado', CURRENT_DATE)
                            """, (opts_al[al_sel], id_filial, torneio, med_tipo, pts))
                            st.success("🏅 Medalha registrada!")
                            time.sleep(1); st.rerun()