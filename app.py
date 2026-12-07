# app.py
import streamlit as st
import database as db
import views.login as login
import views.lider as lider
import views.admin as admin
import views.monitor as monitor
import views.aluno as aluno
import views.professor as professor
from datetime import date

# --- 1. CONFIGURAÇÃO DA PÁGINA ---
if 'logado' not in st.session_state: 
    st.session_state.logado = False

st.set_page_config(
    page_title="SER Jiu-Jitsu Official", 
    page_icon="🥋", 
    layout="wide", 
    initial_sidebar_state="collapsed" if not st.session_state.logado else "expanded"
)

st.markdown(
    f"""
    <link rel="manifest" href="/static/manifest.json">
    <script>
        if ('serviceWorker' in navigator) {{
          window.addEventListener('load', function() {{
            navigator.serviceWorker.register('/static/sw.js').then(function(registration) {{
              console.log('ServiceWorker registrado com sucesso:', registration.scope);
            }}, function(err) {{
              console.log('Falha no ServiceWorker:', err);
            }});
          }});
        }}
    </script>
    """,
    unsafe_allow_html=True
)

# --- 2. CSS GLOBAL "APP-LIKE" (A MAQUIAGEM PESADA) ---
css_customizado = """
<style>
    /* 1. Esconder cabeçalho, opções nativas e rodapé do Streamlit */
    header {visibility: hidden;}
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* 2. Fundo geral mais imersivo e escuro */
    .stApp {
        background-color: #0E1117;
    }
"""

if not st.session_state.logado:
    css_customizado += """
    /* Ocultar sidebar no Login */
    [data-testid="stSidebar"] { display: none; }
    [data-testid="stSidebarNav"] { display: none; }
    """

css_customizado += """
    /* 3. Ajuste de paddings (Mobile-First - Remove espaços em branco gigantes) */
    .main .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
        max-width: 1000px;
        margin: 0 auto;
    }

    /* 4. Estilização de Containers (Efeito Card de Aplicativo) */
    div[data-testid="stVerticalBlock"] > div[style*="border"] {
        background-color: #151921 !important; 
        border-radius: 16px !important; 
        border: 1px solid #2a2d35 !important; 
        box-shadow: 0px 4px 12px rgba(0, 0, 0, 0.4) !important; 
        padding: 15px !important;
    }

    /* 5. Padronização e Arredondamento de Botões (Tap-Friendly) */
    .stButton > button {
        width: 100%;
        border-radius: 12px !important;
        font-weight: bold;
        height: 48px; /* Altura ideal para toque de dedo */
        transition: all 0.2s ease-in-out;
    }
    .stButton > button:hover {
        transform: scale(1.02);
    }
    
    /* 6. Estilização de Métricas (Cards de Resumo no Topo) */
    div[data-testid="stMetric"] { 
        background-color: #1A1C23; 
        border: 1px solid #2a2d35; 
        padding: 15px; 
        border-radius: 12px; 
        text-align: center; 
        box-shadow: 0px 4px 10px rgba(0,0,0,0.3);
    }
    
    /* 7. Caixas de Alerta Customizadas */
    .aviso-box { 
        background-color: #ffd700; 
        color: #000; 
        padding: 15px; 
        border-radius: 12px; 
        margin-bottom: 20px; 
        border-left: 8px solid #e50914; 
        font-weight: bold;
    }
</style>
"""
st.markdown(css_customizado, unsafe_allow_html=True)

# --- 3. INICIALIZAÇÃO DO SISTEMA ---
if 'usuario' not in st.session_state: 
    st.session_state.usuario = None

db.setup_database()

# --- 4. LÓGICA DE SINCRONIZAÇÃO DE DADOS ---
def atualizar_dados_sessao():
    if st.session_state.logado and st.session_state.usuario:
        user_id = st.session_state.usuario['id']
        dados_atualizados = db.executar_query("SELECT * FROM usuarios WHERE id=%s", (user_id,), fetch=True)
        if dados_atualizados:
            st.session_state.usuario = dict(dados_atualizados[0])

# --- 5. ROTEAMENTO DE TELAS ---
if not st.session_state.logado:
    login.mostrar_login()
else:
    atualizar_dados_sessao()
    perfil = st.session_state.usuario['perfil']
    
    if perfil == 'lider': lider.painel_lider()
    elif perfil == 'adm_filial': admin.painel_adm_filial()
    elif perfil == 'professor': professor.painel_professor()
    elif perfil == 'monitor': monitor.painel_monitor()
    elif perfil == 'aluno': aluno.painel_aluno()
    else:
        st.error("Erro: Perfil de acesso não reconhecido.")
        if st.button("Tentar Novamente / Sair"):
            st.session_state.logado = False
            st.rerun()

# --- 6. RODAPÉ DE VERSÃO ---
if st.session_state.logado:
    st.sidebar.divider()
    st.sidebar.caption(f"v3.1.0 - SER Jiu-Jitsu © {date.today().year}")