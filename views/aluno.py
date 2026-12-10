import streamlit as st
import database as db
import utils
import pandas as pd
from datetime import date
import time
import locale
import json
from core.motores_graduacao import calcular_status_graduacao

def painel_aluno(renderizar_sidebar=True):
    sess_user = st.session_state.usuario
    user_db = db.executar_query("SELECT * FROM usuarios WHERE id=%s", (sess_user['id'],), fetch=True)
    user = dict(user_db[0]) if user_db else dict(sess_user)

    MESES_PT = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
    }

    CORES_FAIXAS = {
        'Branca': '#F0F0F0', 'Cinza': '#A0A0A0', 'Amarela': '#FFD700',
        'Laranja': '#FF8C00', 'Verde': '#228B22', 'Azul': '#0056D2',
        'Roxa': '#3B0A59', 'Marrom': '#6E3B1E', 'Preta': '#141414',
        'Cinza/Branca': '#D3D3D3', 'Cinza/Preta': '#48484A',
        'Amarela/Branca': '#FFF3A1', 'Amarela/Preta': '#B59410',
        'Laranja/Branca': '#FFC896', 'Laranja/Preta': '#B36200',
        'Verde/Branca': '#A3E4A1', 'Verde/Preta': '#155724'
    }

    def render_faixa_com_graus(faixa, graus):
        cor_faixa = CORES_FAIXAS.get(faixa, '#CCCCCC')
        cor_texto = '#111111' if any(k in (faixa or '') for k in ['Branca', 'Amarela', 'Laranja']) else '#FFFFFF'
        qtd_graus = max(0, int(graus or 0))
        ponteira_bg = '#E50914' if faixa == 'Preta' else '#111111'

        if qtd_graus == 0:
            miolo = "<span style='font-size:11px; opacity:0.85;'>0º</span>"
        else:
            tracinhos = []
            for idx_g in range(1, qtd_graus + 1):
                cor_g = '#E50914' if idx_g >= 5 else '#FFFFFF'
                borda_g = '1px solid rgba(255,255,255,0.55)' if idx_g >= 5 else '1px solid rgba(0,0,0,0.35)'
                tracinhos.append(
                    f"<span style='display:inline-block; width:4px; height:13px; border-radius:2px; "
                    f"background:{cor_g}; border:{borda_g}; margin:0 1.5px;'></span>"
                )
            miolo = "".join(tracinhos)

        ponteira_html = (
            f"<span style='display:inline-flex; align-items:center; background:{ponteira_bg}; color:#FFF; "
            f"padding:2px 7px; border-radius:5px; margin-left:8px; border:1px solid rgba(255,255,255,0.22);'>"
            f"{miolo}</span>"
        )

        return (
            f"<span style='display:inline-flex; align-items:center; background-color:{cor_faixa}; color:{cor_texto}; "
            f"padding:4px 10px 4px 12px; border-radius:8px; font-weight:700; font-size:0.92em; "
            f"border:1px solid rgba(255,255,255,0.2);'>{faixa} {ponteira_html}</span>"
        )

    nome_aluno_fmt = " ".join((user.get('nome_completo') or "").strip().split()).title()

    # --- BUSCAR DADOS EXTRAS ---
    filial_data = db.executar_query("SELECT nome FROM filiais WHERE id=%s", (user['id_filial'],), fetch=True)
    nome_filial = filial_data[0]['nome'] if filial_data else "Matriz / Sede"

    nome_turma = "Não enturmado"
    detalhes_turma = ""
    if user.get('id_turma'):
        turma_data = db.executar_query("SELECT nome, dias, horario FROM turmas WHERE id=%s", (user['id_turma'],), fetch=True)
        if turma_data:
            t = turma_data[0]
            nome_turma = t['nome']
            detalhes_turma = f"{t['dias']} às {t['horario']}"

    opcoes_menu = ["🏠 Meu Tatame", "🏅 Competições", "🔒 Privacidade (LGPD)"]

    # =======================================================
    # --- SIDEBAR E NAVEGAÇÃO ---
    # =======================================================
    if renderizar_sidebar:
        try: 
            st.sidebar.image("logoser.jpg", width=150)
        except: 
            pass

        st.sidebar.markdown("## Área do Aluno")
        st.sidebar.caption(f"Olá, {nome_aluno_fmt}")
        st.sidebar.markdown(f"📍 **{nome_filial}**")
        st.sidebar.markdown(f"🥋 **{user['faixa']}** ({user['graus'] or 0}º Grau)")
        st.sidebar.markdown("---")
        
        st.sidebar.markdown("### 📌 Menu")
        menu_selecionado = st.sidebar.radio(
            "Navegação", 
            opcoes_menu, 
            label_visibility="collapsed"
        )

        st.sidebar.markdown("---")
        if st.sidebar.button("Sair", key="sair_aluno", width='stretch'):
            st.session_state.logado = False
            st.rerun()
    else:
        c_menu_btn, c_menu_info = st.columns([1.2, 2.8], vertical_alignment="center")
        with c_menu_btn:
            if st.button("☰ Mostrar Menu", key="mostrar_menu_aluno", width='stretch'):
                st.session_state.sidebar_state = "expanded"
                st.rerun()
        with c_menu_info:
            st.caption("Use a barra abaixo para alternar as telas ou clique em Mostrar Menu.")

        menu_selecionado = st.radio(
            "Navegação do Aluno", 
            opcoes_menu, 
            horizontal=True,
            label_visibility="collapsed"
        )
        st.divider()

    # =======================================================
    # CONTEÚDO PRINCIPAL: MEU TATAME
    # =======================================================
    if menu_selecionado == "🏠 Meu Tatame":
        
        # 1. TOPO: CHECK-IN E AVISOS
        c_topo_check, c_topo_aviso = st.columns([1, 2])
        
        with c_topo_check:
            st.markdown("##### 📍 Presença Hoje")
            dados_checkin = db.executar_query(
                "SELECT validado FROM checkins WHERE id_aluno=%s AND data_aula=CURRENT_DATE ORDER BY id DESC LIMIT 1",
                (user['id'],),
                fetch=True
            )
            if dados_checkin:
                if dados_checkin[0][0]:
                    st.success("✅ Confirmada!")
                else:
                    st.warning("⏳ Aguardando Prof.")
            else:
                if st.button("📲 Fazer Check-in", type="primary", width='stretch'):
                    if user.get('id_turma'):
                        db.executar_query(
                            "INSERT INTO checkins (id_aluno, id_turma, id_filial, data_aula, validado) VALUES (%s, %s, %s, CURRENT_DATE, FALSE)",
                            (user['id'], user['id_turma'], user['id_filial'])
                        )
                        st.toast("Check-in enviado!")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("Você não possui turma vinculada.")

        with c_topo_aviso:
            avisos = db.executar_query(
                "SELECT titulo, mensagem FROM avisos WHERE ativo=TRUE AND publico_alvo IN ('Todos', 'Alunos') ORDER BY id DESC LIMIT 1",
                fetch=True
            )
            if avisos:
                with st.container(border=True):
                    st.markdown(f"📢 **{avisos[0]['titulo']}**")
                    st.caption(avisos[0]['mensagem'])
            else:
                st.info("Treine com constância para subir no ranking da equipe!")

        st.divider()

        # 2. MEIO: CARTEIRINHA E RANKING (POR TURMA)
        c_card, c_ranking = st.columns([1.2, 1.8])
        
        with c_card:
            cor_faixa = CORES_FAIXAS.get(user['faixa'], '#CCCCCC')
            faixa_completa_html = render_faixa_com_graus(user['faixa'], user.get('graus'))

            html_card = f"""
            <div style="background-color: #151921; padding: 20px; border-radius: 14px; border: 1px solid #2a2d35; border-left: 6px solid {cor_faixa}; box-shadow: 0 4px 12px rgba(0,0,0,0.4);">
                <small style="color:#94A3B8; text-transform:uppercase; letter-spacing:1px; font-weight:700;">Aluno Oficial • {nome_filial}</small>
                <h3 style="margin:6px 0 10px 0; color:white;">{nome_aluno_fmt}</h3>
                <div style="margin: 10px 0 14px 0;">
                    {faixa_completa_html}
                </div>
                <div style="background-color:#191D26; border: 1px solid #2a2d35; padding:12px; border-radius:10px;">
                    <p style="margin:0; color:#94A3B8; font-size:0.75em; text-transform:uppercase; font-weight:700;">TURMA</p>
                    <p style="margin:3px 0 0 0; color:white; font-weight:600;">{nome_turma}</p>
                    <p style="margin:2px 0 0 0; color:#CBD5E1; font-size:0.82em;">{detalhes_turma}</p>
                </div>
            </div>
            """
            st.markdown(html_card, unsafe_allow_html=True)

        with c_ranking:
            st.markdown(f"##### 🏆 Ranking Casca Grossa ({nome_turma})")
            r1, r2, r3 = st.columns(3)
            
            def obter_posicao(query, params, user_id):
                rank = db.executar_query(query, params, fetch=True)
                for idx, row in enumerate(rank or []):
                    if row['id_aluno'] == user_id:
                        return f"{idx + 1}º"
                return "-"

            t_mes = db.executar_query(
                """
                SELECT COUNT(*) FROM checkins
                WHERE id_aluno=%s AND validado=TRUE
                AND EXTRACT(MONTH FROM data_aula) = EXTRACT(MONTH FROM CURRENT_DATE)
                AND EXTRACT(YEAR FROM data_aula) = EXTRACT(YEAR FROM CURRENT_DATE)
                """,
                (user['id'],),
                fetch=True
            )[0][0]

            if user.get('id_turma'):
                sql_mes = """
                    SELECT id_aluno, COUNT(*) as qtd FROM checkins 
                    WHERE id_filial=%s AND id_turma=%s AND validado=TRUE 
                    AND EXTRACT(MONTH FROM data_aula) = EXTRACT(MONTH FROM CURRENT_DATE) 
                    AND EXTRACT(YEAR FROM data_aula) = EXTRACT(YEAR FROM CURRENT_DATE)
                    GROUP BY id_aluno ORDER BY qtd DESC
                """
                pos_mes = obter_posicao(sql_mes, (user['id_filial'], user['id_turma']), user['id'])
            else:
                pos_mes = "-"

            with r1:
                st.metric("Treinos (Mês)", pos_mes)
                st.markdown(f"<p style='font-size: 0.8em; color: #888; margin-top: -15px;'>{t_mes} treinos</p>", unsafe_allow_html=True)
            
            t_ano = db.executar_query(
                "SELECT COUNT(*) FROM checkins WHERE id_aluno=%s AND validado=TRUE AND EXTRACT(YEAR FROM data_aula) = %s",
                (user['id'], date.today().year),
                fetch=True
            )[0][0]

            if user.get('id_turma'):
                sql_ano = """
                    SELECT id_aluno, COUNT(*) as qtd FROM checkins 
                    WHERE id_filial=%s AND id_turma=%s AND validado=TRUE AND EXTRACT(YEAR FROM data_aula) = %s
                    GROUP BY id_aluno ORDER BY qtd DESC
                """
                pos_ano = obter_posicao(sql_ano, (user['id_filial'], user['id_turma'], date.today().year), user['id'])
            else:
                pos_ano = "-"

            with r2:
                st.metric("Treinos (Ano)", pos_ano)
                st.markdown(f"<p style='font-size: 0.8em; color: #888; margin-top: -15px;'>{t_ano} treinos</p>", unsafe_allow_html=True)
            
            sql_pts = "SELECT id_aluno, SUM(pontos) as total FROM historico_competicoes WHERE id_filial=%s AND status='Aprovado' GROUP BY id_aluno ORDER BY total DESC"
            pts_comp = db.executar_query(
                "SELECT SUM(pontos) FROM historico_competicoes WHERE id_aluno=%s AND status='Aprovado'",
                (user['id'],),
                fetch=True
            )[0][0] or 0
            pos_pts = obter_posicao(sql_pts, (user['id_filial'],), user['id'])
            with r3:
                st.metric("Pontos Comp.", pos_pts)
                st.markdown(f"<p style='font-size: 0.8em; color: #888; margin-top: -15px;'>{pts_comp} pts</p>", unsafe_allow_html=True)

            # Jornada Técnica (conta aulas após a última graduação/início)
            data_ref_grad = user.get('data_ultimo_grau') or user.get('data_inicio') or date(2020, 1, 1)
            presencas_p = db.executar_query(
                "SELECT COUNT(DISTINCT data_aula) FROM checkins WHERE id_aluno=%s AND validado=TRUE AND data_aula > %s",
                (user['id'], data_ref_grad),
                fetch=True
            )[0][0]
            apto, msg_meta, _ = calcular_status_graduacao(user, presencas_p)
            with st.container(border=True):
                st.markdown(f"🥋 **Sua Jornada:** {msg_meta}")
                st.caption(f"Aulas no ciclo atual: **{presencas_p}** (desde {data_ref_grad.strftime('%d/%m/%Y')})")

        st.divider()

        # 3. HISTÓRICO INTEGRADO (PRESENÇAS + MARCOS DE GRADUAÇÃO ÚNICOS)
        c_hist_pres, c_hist_grad = st.columns([1.5, 1])

        grad_hist_raw = db.executar_query(
            "SELECT id, faixa, grau, data_graduacao FROM historico_graduacoes WHERE id_aluno=%s ORDER BY id DESC",
            (user['id'],),
            fetch=True
        ) or []

        # Mantém apenas a ocorrência mais recente (id DESC) de cada conquista (faixa, grau)
        grad_hist_unico = []
        conquistas_vistas = set()
        for g in grad_hist_raw:
            dt_g = g.get('data_graduacao')
            if not dt_g:
                continue
            grau_n = int(g.get('grau') or 0)
            chave_conquista = (g['faixa'], grau_n)
            if chave_conquista not in conquistas_vistas:
                conquistas_vistas.add(chave_conquista)
                grad_hist_unico.append(g)

        grad_hist_unico.sort(key=lambda x: (x['data_graduacao'], x['id']), reverse=True)

        with c_hist_pres:
            st.markdown("##### 📅 Presenças e Marcos por Mês")
            hist_raw = db.executar_query(
                "SELECT DISTINCT data_aula FROM checkins WHERE id_aluno=%s AND validado=TRUE ORDER BY data_aula DESC",
                (user['id'],),
                fetch=True
            ) or []

            marcos_data = {}
            if user.get('data_inicio'):
                marcos_data.setdefault(user['data_inicio'], []).append("🚀 Início")
            for g in reversed(grad_hist_unico):
                dt_g = g.get('data_graduacao')
                grau_n = int(g.get('grau') or 0)
                rotulo_g = f"🥋 {grau_n}º grau ({g['faixa']})" if grau_n > 0 else f"🥋 Faixa {g['faixa']}"
                if rotulo_g not in marcos_data.get(dt_g, []):
                    marcos_data.setdefault(dt_g, []).append(rotulo_g)

            datas_aulas = {r['data_aula'] for r in hist_raw if r.get('data_aula')}
            todas_datas = sorted(datas_aulas.union(marcos_data.keys()), reverse=True)

            if todas_datas:
                grupos_mes = {}
                for d_item in todas_datas:
                    grupos_mes.setdefault((d_item.year, d_item.month), []).append(d_item)

                for idx_m, ((ano_m, mes_m), lista_d) in enumerate(grupos_mes.items()):
                    qtd_aulas_mes = sum(1 for dt_x in lista_d if dt_x in datas_aulas)
                    titulo_expander = f"🗓️ {MESES_PT[mes_m]}/{ano_m} ({qtd_aulas_mes} {'treino' if qtd_aulas_mes == 1 else 'treinos'})"
                    with st.expander(titulo_expander, expanded=(idx_m == 0)):
                        for dt_x in lista_d:
                            dt_str = dt_x.strftime('%d/%m/%Y')
                            tags_dia = marcos_data.get(dt_x, [])
                            teve_aula = dt_x in datas_aulas
                            if tags_dia and teve_aula:
                                st.markdown(f"✅ **{dt_str}** — {' • '.join(tags_dia)}")
                            elif tags_dia:
                                st.markdown(f"🏅 **{dt_str}** — {' • '.join(tags_dia)}")
                            else:
                                st.markdown(f"✅ **{dt_str}** — Treino")
            else:
                st.info("Sem treinos registrados ainda.")

        with c_hist_grad:
            st.markdown("##### 🥋 Evolução Técnica")
            if grad_hist_unico:
                for g in grad_hist_unico:
                    with st.container(border=True):
                        grau_txt = f" - {g['grau']}º Grau" if (g.get('grau') or 0) > 0 else ""
                        st.markdown(f"**{g['faixa']}{grau_txt}**")
                        dt_g_fmt = g['data_graduacao'].strftime('%d/%m/%Y') if g.get('data_graduacao') else "--/--/----"
                        st.caption(f"🗓️ {dt_g_fmt}")
            else:
                with st.container(border=True):
                    st.markdown(f"**{user['faixa']} - {user['graus'] or 0}º Grau**")
                    dt_ini_fmt = user['data_inicio'].strftime('%d/%m/%Y') if user.get('data_inicio') else "--/--/----"
                    st.caption(f"🗓️ Início: {dt_ini_fmt}")

    # =======================================================
    # ABA: COMPETIÇÕES
    # =======================================================
    elif menu_selecionado == "🏅 Competições":
        st.markdown("### 🥇 Minhas Conquistas")
        with st.expander("➕ Adicionar Nova Medalha"):
            with st.form("nova_conquista_aluno"):
                c1, c2 = st.columns([2, 1])
                nome_camp = c1.text_input("Campeonato")
                medalha = c2.selectbox("Resultado", ["Ouro", "Prata", "Bronze", "Participação"])
                data_comp = st.date_input("Data do Evento", date.today())
                if st.form_submit_button("Enviar para Aprovação", type="primary"):
                    if not nome_camp.strip():
                        st.error("Informe o nome do campeonato.")
                    else:
                        pts = {"Ouro": 9, "Prata": 3, "Bronze": 1, "Participação": 0.5}[medalha]
                        db.executar_query(
                            "INSERT INTO historico_competicoes (id_aluno, id_filial, nome_campeonato, medalha, data_competicao, pontos, status) VALUES (%s, %s, %s, %s, %s, %s, 'Pendente')",
                            (user['id'], user['id_filial'], nome_camp.strip(), medalha, data_comp, pts)
                        )
                        st.success("Enviado para análise!")
                        time.sleep(1)
                        st.rerun()

        st.divider()
        medalhas = db.executar_query(
            "SELECT nome_campeonato, medalha, data_competicao, status FROM historico_competicoes WHERE id_aluno=%s ORDER BY data_competicao DESC",
            (user['id'],),
            fetch=True
        ) or []
        if medalhas:
            for m in medalhas:
                cor = "orange" if m['status'] == 'Pendente' else ("green" if m['status'] == 'Aprovado' else "red")
                dt_m = m['data_competicao'].strftime('%d/%m/%Y') if m.get('data_competicao') else ""
                st.write(f"**{m['nome_campeonato']}** - 🏅 {m['medalha']} ({dt_m}) (:{cor}[{m['status']}])")
        else:
            st.caption("Nenhuma conquista registrada ainda.")

    # =======================================================
    # ABA: PRIVACIDADE (LGPD)
    # =======================================================
    elif menu_selecionado == "🔒 Privacidade (LGPD)":
        st.markdown("### 🔒 Privacidade e Direitos do Titular (LGPD)")
        st.caption("Gerencie seu consentimento, exporte seus dados ou solicite a exclusão/anonimização da conta conforme a Lei nº 13.709/2018.")

        with st.container(border=True):
            st.markdown("#### 📋 Consentimento e Responsável Legal")
            aceito = bool(user.get('lgpd_aceito'))
            versao = user.get('lgpd_versao_termo') or "v1.0"
            dt_aceite = user.get('lgpd_data_aceite')
            dt_aceite_str = dt_aceite.strftime('%d/%m/%Y %H:%M') if hasattr(dt_aceite, 'strftime') else str(dt_aceite or "Não registada")

            if aceito:
                st.success(f"✅ Consentimento ativo — Termo **{versao}** ({dt_aceite_str}).")
            else:
                st.warning("⚠️ Consentimento ainda não registado nesta conta.")
                if st.button("✅ Aceitar Política de Privacidade / LGPD agora", type="primary"):
                    if db.registrar_consentimento_lgpd(user['id'], versao_termo=versao):
                        st.success("Consentimento registado com sucesso!")
                        time.sleep(1)
                        st.rerun()

            if user.get('nome_responsavel') or user.get('telefone_responsavel') or user.get('responsavel_cpf'):
                st.markdown("---")
                st.markdown("**Responsável Legal Vinculado:**")
                st.write(f"- **Nome:** {user.get('nome_responsavel') or '-'}")
                st.write(f"- **WhatsApp:** {user.get('telefone_responsavel') or '-'}")
                st.write(f"- **CPF:** {user.get('responsavel_cpf') or '-'}")

        st.divider()

        c_exp, c_exc = st.columns(2)

        with c_exp:
            with st.container(border=True):
                st.markdown("#### 📥 Exportar Meus Dados (Art. 18)")
                st.caption("Baixe um ficheiro JSON com seus dados cadastrais, check-ins, graduações e competições.")
                if st.button("🔄 Gerar Pacote de Dados", width='stretch'):
                    pacote = db.exportar_dados_titular_lgpd(user['id'])
                    if pacote:
                        st.session_state[f"pacote_lgpd_{user['id']}"] = json.dumps(pacote, ensure_ascii=False, indent=2)
                        st.success("Pacote preparado para download!")

                json_pronto = st.session_state.get(f"pacote_lgpd_{user['id']}")
                if json_pronto:
                    st.download_button(
                        label="⬇️ Baixar JSON dos Meus Dados",
                        data=json_pronto,
                        file_name=f"dados_lgpd_usuario_{user['id']}_{date.today().isoformat()}.json",
                        mime="application/json",
                        width='stretch'
                    )

        with c_exc:
            with st.container(border=True):
                st.markdown("#### 🗑️ Solicitar Exclusão / Anonimização")
                st.caption("Solicite a revogação de consentimento e anonimização dos seus dados pessoais junto à administração.")
                if user.get('solicitacao_exclusao'):
                    dt_sol = user.get('data_solicitacao_exclusao')
                    dt_sol_str = dt_sol.strftime('%d/%m/%Y %H:%M') if hasattr(dt_sol, 'strftime') else str(dt_sol or "")
                    st.info(f"📩 Solicitação já registada em **{dt_sol_str}**. A administração da filial irá processar seu pedido.")
                else:
                    with st.form("form_solicitacao_exclusao_lgpd"):
                        motivo_exc = st.text_area("Motivo (opcional)", placeholder="Ex.: Encerramento dos treinos ou revogação de consentimento.")
                        if st.form_submit_button("Registrar Solicitação", type="secondary", width='stretch'):
                            if db.solicitar_exclusao_lgpd(user['id'], motivo=motivo_exc):
                                st.success("Solicitação registada! A equipe administrativa será notificada.")
                                time.sleep(1)
                                st.rerun()