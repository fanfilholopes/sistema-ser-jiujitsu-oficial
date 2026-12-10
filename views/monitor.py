import streamlit as st
from streamlit_option_menu import option_menu
import database as db
import utils
import pandas as pd
from datetime import date
import time
import views.aluno as aluno_view

def painel_monitor(renderizar_sidebar=True):
    user = st.session_state.usuario
    id_monitor = user['id']
    id_filial = user['id_filial']
    perfil = user.get('perfil', 'monitor')

    # Busca a turma que ele monitora
    minha_turma_monitoria = db.executar_query("SELECT id, nome, horario, dias FROM turmas WHERE id_monitor=%s", (id_monitor,), fetch=True)

    # =======================================================
    # --- SIDEBAR PADRONIZADA ---
    # =======================================================
    if renderizar_sidebar:
        try: 
            st.sidebar.image("logoser.jpg", width=150)
        except: 
            pass

        st.sidebar.markdown("## Painel Monitor")
        st.sidebar.caption(f"Olá, {user['nome_completo']}")
        
        if minha_turma_monitoria:
            mt_badge = minha_turma_monitoria[0]
            st.sidebar.success(f"🧢 Monitor da: **{mt_badge['nome']}**")

        st.sidebar.markdown("---")
        
        # --- MODO DE VISÃO ---
        st.sidebar.markdown("### 🔭 Navegação")
        with st.sidebar:
            modo = option_menu(
                menu_title=None, 
                options=["Área da Monitoria", "Minha Área de Aluno"],
                icons=["person-badge", "person-fill"],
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
        c_top1, c_top2, c_top3 = st.columns([1.2, 2.2, 1], vertical_alignment="center")
        with c_top1:
            if st.button("☰ Mostrar Menu", key="mostrar_menu_monitor", width='stretch'):
                st.session_state.sidebar_state = "expanded"
                st.rerun()
        with c_top2:
            turma_lbl = f" • 🧢 {minha_turma_monitoria[0]['nome']}" if minha_turma_monitoria else ""
            st.caption(f"👤 **{user['nome_completo'].strip()}**{turma_lbl}")
        with c_top3:
            if st.button("Sair", key="sair_monitor_topo", width='stretch'):
                st.session_state.logado = False
                st.rerun()

        modo = option_menu(
            menu_title=None, 
            options=["Área da Monitoria", "Minha Área de Aluno"],
            icons=["person-badge", "person-fill"],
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
    # MODO 1: ÁREA DA MONITORIA (Gestão)
    # =======================================================
    if modo == "Área da Monitoria":
        if not minha_turma_monitoria:
            st.warning("⚠️ Você ainda não foi vinculado a nenhuma turma como Monitor.")
            st.info("Peça para o Professor ou Admin editar a turma e selecionar seu nome no campo 'Monitor'.")
            return

        mt = minha_turma_monitoria[0]
        st.title(f"Gestão: {mt['nome']}")
        st.caption(f"Horário: {mt['horario']} | Dias: {mt['dias']}")
        
        # --- MENU HORIZONTAL ---
        menu_monitoria = option_menu(
            menu_title=None, 
            options=["Chamada", "Matrícula", "Aniversariantes"],
            icons=["check2-square", "person-plus", "gift"],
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

        # --- CHAMADA DA TURMA ---
        if menu_monitoria == "Chamada":
            st.markdown("### 📋 Realizar Chamada")
            st.caption("👆 Toque no card do aluno para confirmar ou remover a presença instantaneamente.")
            data_aula = st.date_input("Data da Aula", value=date.today())
            
            alunos = db.executar_query("""
                SELECT id, nome_completo, faixa, graus FROM usuarios 
                WHERE id_turma=%s AND status_conta='Ativo' 
                ORDER BY nome_completo
            """, (mt['id'],), fetch=True)
            
            # Otimização: Verifica presenças em lote para o dia selecionado
            res_presencas = db.executar_query("SELECT id_aluno FROM checkins WHERE id_turma=%s AND data_aula=%s AND validado=TRUE", (mt['id'], data_aula), fetch=True)
            presencas_hoje = [x[0] for x in res_presencas] if res_presencas else []
            
            if alunos:
                cols_al = st.columns(2)
                for idx, a in enumerate(alunos):
                    ja_marcado = a['id'] in presencas_hoje
                    cor_icone = "✅" if ja_marcado else "⬜"
                    tipo_botao = "primary" if ja_marcado else "secondary"

                    with cols_al[idx % 2]:
                        if st.button(f"{cor_icone} {a['nome_completo'].strip()}", key=f"tap_mon_{a['id']}", type=tipo_botao, width='stretch'):
                            if ja_marcado:
                                # Desmarcar (Remove do checkin e da tabela de presenças finais)
                                db.executar_query("DELETE FROM checkins WHERE data_aula=%s AND id_aluno=%s AND id_turma=%s", (data_aula, a['id'], mt['id']))
                                db.executar_query("DELETE FROM presencas WHERE data_presenca=%s AND id_aluno=%s", (data_aula, a['id']))
                            else:
                                # Marcar (Insere no checkin já validado e projeta para os rankings)
                                db.executar_query("INSERT INTO checkins (id_aluno, id_turma, id_filial, data_aula, validado) VALUES (%s, %s, %s, %s, TRUE)", (a['id'], mt['id'], id_filial, data_aula))
                                db.executar_query("INSERT INTO presencas (id_aluno, data_presenca, metodo) VALUES (%s, %s, 'Manual')", (a['id'], data_aula))
                            st.rerun()
            else:
                st.caption("Nenhum aluno matriculado nesta turma.")

        # --- MATRÍCULA PELO MONITOR ---
        elif menu_monitoria == "Matrícula":
            st.markdown("### 📝 Nova Matrícula")
            st.info("ℹ️ O cadastro ficará **Pendente** para aprovação do Admin da Filial.")
            
            nasc = st.date_input("Data de Nascimento", value=date(2015, 1, 1))
            idade = utils.calcular_idade_ano(nasc)
            is_kid = idade < 16

            with st.form("form_matricula_monitor"):
                c1, c2 = st.columns([2, 1])
                nome = c1.text_input("Nome Completo")
                email = c2.text_input("E-mail (Login)").strip().lower()
                
                st.markdown("##### 🥋 Dados Técnicos")
                c5, c6 = st.columns(2)
                faixa = c5.selectbox("Faixa", utils.ORDEM_FAIXAS)
                graus = c6.selectbox("Graus Atuais", [0, 1, 2, 3, 4])
                
                nm_resp = None
                if is_kid:
                    st.warning(f"👶 Aluno Kids ({idade} anos)")
                    nm_resp = st.text_input("Nome do Responsável")
                
                if st.form_submit_button("🚀 Enviar Matrícula", type="primary", width='stretch'):
                    if not nome or not email:
                        st.error("Preencha o Nome e E-mail.")
                    elif is_kid and not nm_resp:
                        st.error("Nome do responsável é obrigatório.")
                    else:
                        res = db.executar_query("""
                            INSERT INTO usuarios 
                            (nome_completo, email, senha, data_nascimento, faixa, graus, 
                            id_filial, id_turma, perfil, status_conta, data_inicio, 
                            data_ultimo_grau, nome_responsavel) 
                            VALUES (%s, %s, '123', %s, %s, %s, %s, %s, 'aluno', 'Pendente', CURRENT_DATE, CURRENT_DATE, %s)
                            RETURNING id
                        """, (nome, email, nasc, faixa, graus, id_filial, mt['id'], nm_resp), fetch=True)
                        
                        if res == "ERRO_DUPLICADO":
                            st.error("E-mail já cadastrado.")
                        elif res:
                            # Registra histórico inicial para evitar ficha vazia
                            novo_id = res[0]['id']
                            db.executar_query("""
                                INSERT INTO historico_graduacoes (id_aluno, faixa, grau, data_graduacao) 
                                VALUES (%s, %s, %s, CURRENT_DATE)
                            """, (novo_id, faixa, graus))
                            
                            st.success("Matrícula enviada para aprovação do Admin!")
                            time.sleep(1.5)
                            st.rerun()

        # --- ANIVERSARIANTES ---
        elif menu_monitoria == "Aniversariantes":
            st.markdown("### 🎉 Aniversariantes do Mês")
            niver = db.executar_query("""
                SELECT nome_completo, TO_CHAR(data_nascimento, 'DD/MM') as dia 
                FROM usuarios 
                WHERE id_turma=%s AND status_conta='Ativo'
                AND EXTRACT(MONTH FROM data_nascimento) = EXTRACT(MONTH FROM CURRENT_DATE)
                ORDER BY EXTRACT(DAY FROM data_nascimento)
            """, (mt['id'],), fetch=True)
            
            if niver:
                for n in niver:
                    st.success(f"🎈 **{n['dia']}** - {n['nome_completo']}")
            else: 
                st.info("Sem aniversariantes na turma este mês.")

    # =======================================================
    # MODO 2: VISÃO DE ALUNO
    # =======================================================
    elif modo == "Minha Área de Aluno":
        # Chamamos a função do aluno_view passando False para não duplicar a sidebar
        aluno_view.painel_aluno(renderizar_sidebar=False)