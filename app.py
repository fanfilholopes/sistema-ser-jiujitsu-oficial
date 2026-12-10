# app.py
import streamlit as st
import streamlit.components.v1 as components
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

if 'usuario' not in st.session_state:
    st.session_state.usuario = None

if 'sidebar_state' not in st.session_state:
    st.session_state.sidebar_state = "collapsed" if not st.session_state.logado else "expanded"

st.set_page_config(
    page_title="SER Jiu-Jitsu Official",
    page_icon="🥋",
    layout="wide",
    initial_sidebar_state=st.session_state.sidebar_state
)

def aplicar_estado_sidebar(estado_desejado):
    """Força a expansão ou recolhimento da sidebar via DOM no navegador e salva na sessão."""
    st.session_state.sidebar_state = estado_desejado
    target_expanded = "true" if estado_desejado == "expanded" else "false"
    components.html(
        f"""
        <script>
            (function() {{
                const doc = window.parent.document;
                const desiredExpanded = "{target_expanded}";

                function tentarAjustarSidebar() {{
                    const sidebar = doc.querySelector('[data-testid="stSidebar"]');
                    const currentExpanded = sidebar ? sidebar.getAttribute("aria-expanded") : null;

                    if (currentExpanded !== desiredExpanded) {{
                        const btn =
                            doc.querySelector('[data-testid="stSidebarCollapsedControl"] button') ||
                            doc.querySelector('[data-testid="stSidebarCollapsedControl"]') ||
                            doc.querySelector('[data-testid="collapsedControl"] button') ||
                            doc.querySelector('[data-testid="collapsedControl"]') ||
                            doc.querySelector('[data-testid="stSidebarCollapseButton"] button') ||
                            doc.querySelector('[data-testid="stSidebarHeader"] button') ||
                            doc.querySelector('[data-testid="stSidebar"] button[aria-label*="Close"]') ||
                            doc.querySelector('[data-testid="stSidebar"] button[title*="Close"]');
                        if (btn) {{
                            btn.click();
                            return true;
                        }}
                    }}
                    return currentExpanded === desiredExpanded;
                }}

                if (!tentarAjustarSidebar()) {{
                    setTimeout(tentarAjustarSidebar, 120);
                    setTimeout(tentarAjustarSidebar, 350);
                }}
            }})();
        </script>
        """,
        height=0,
        width=0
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
    /* 1. Esconder opções nativas e rodapé do Streamlit sem travar o controle da sidebar */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stToolbar"] {visibility: hidden;}
    [data-testid="stDecoration"] {visibility: hidden;}
    [data-testid="stStatusWidget"] {visibility: hidden;}

    /* Mantém o cabeçalho transparente mas clicável para o controle da sidebar */
    header[data-testid="stHeader"] {
        background: transparent !important;
        visibility: visible !important;
    }

    /* Mantém o botão nativo de reabrir sidebar visível no topo */
    [data-testid="stSidebarCollapsedControl"],
    [data-testid="collapsedControl"],
    [data-testid="stSidebarCollapseButton"] button,
    [data-testid="stSidebarHeader"] button {
        visibility: visible !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        opacity: 1 !important;
        z-index: 999999 !important;
        background-color: #151921 !important;
        color: #FFFFFF !important;
        border: 1px solid #2a2d35 !important;
        border-radius: 10px !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.45) !important;
    }

    [data-testid="stSidebarCollapsedControl"] svg,
    [data-testid="collapsedControl"] svg,
    [data-testid="stSidebarCollapseButton"] svg,
    [data-testid="stSidebarHeader"] svg {
        fill: #FFFFFF !important;
        color: #FFFFFF !important;
        opacity: 1 !important;
    }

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
    [data-testid="stSidebarCollapsedControl"] { display: none !important; }
    [data-testid="collapsedControl"] { display: none !important; }
    #ser-btn-abrir-menu { display: none !important; }
    """

css_customizado += """
    /* 3. Ajuste de paddings (Mobile-First - Remove espaços em branco gigantes) */
    .main .block-container {
        padding-top: 2.6rem !important;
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

# --- BOTÃO FLUTUANTE PARA REABRIR SIDEBAR QUANDO RECOLHIDA ---
if st.session_state.logado:
    components.html(
        """
        <script>
            (function() {
                const doc = window.parent.document;
                const BTN_ID = "ser-btn-abrir-menu";

                function abrirSidebar() {
                    const controles = [
                        doc.querySelector('[data-testid="stSidebarCollapsedControl"] button'),
                        doc.querySelector('[data-testid="stSidebarCollapsedControl"]'),
                        doc.querySelector('[data-testid="collapsedControl"] button'),
                        doc.querySelector('[data-testid="collapsedControl"]'),
                        doc.querySelector('header[data-testid="stHeader"] button')
                    ];
                    for (const el of controles) {
                        if (el) {
                            el.click();
                            break;
                        }
                    }
                    const sidebar = doc.querySelector('[data-testid="stSidebar"]');
                    if (sidebar && sidebar.getAttribute("aria-expanded") === "false") {
                        sidebar.setAttribute("aria-expanded", "true");
                        sidebar.style.transform = "none";
                        sidebar.style.visibility = "visible";
                        sidebar.style.display = "flex";
                    }
                    atualizarVisibilidadeBotao();
                }

                function garantirBotao() {
                    let btn = doc.getElementById(BTN_ID);
                    if (!btn) {
                        btn = doc.createElement("button");
                        btn.id = BTN_ID;
                        btn.type = "button";
                        btn.innerHTML = "☰ Menu";
                        Object.assign(btn.style, {
                            position: "fixed",
                            top: "12px",
                            left: "12px",
                            zIndex: "1000000",
                            backgroundColor: "#E50914",
                            color: "#FFFFFF",
                            border: "1px solid rgba(255,255,255,0.25)",
                            borderRadius: "10px",
                            padding: "8px 14px",
                            fontSize: "14px",
                            fontWeight: "700",
                            cursor: "pointer",
                            boxShadow: "0 4px 14px rgba(0, 0, 0, 0.55)",
                            display: "none",
                            alignItems: "center",
                            gap: "6px"
                        });
                        btn.addEventListener("click", abrirSidebar);
                        doc.body.appendChild(btn);
                    }
                    return btn;
                }

                function atualizarVisibilidadeBotao() {
                    const btn = garantirBotao();
                    const sidebar = doc.querySelector('[data-testid="stSidebar"]');
                    if (!sidebar) {
                        btn.style.display = "none";
                        return;
                    }
                    const rect = sidebar.getBoundingClientRect();
                    const expandida = sidebar.getAttribute("aria-expanded") === "true" && rect.width > 40 && rect.right > 40;
                    btn.style.display = expandida ? "none" : "inline-flex";
                }

                garantirBotao();
                atualizarVisibilidadeBotao();

                if (!window.parent.__serSidebarObserver) {
                    const observer = new MutationObserver(atualizarVisibilidadeBotao);
                    observer.observe(doc.body, {
                        attributes: true,
                        childList: true,
                        subtree: true,
                        attributeFilter: ["aria-expanded", "style", "class"]
                    });
                    window.parent.addEventListener("resize", atualizarVisibilidadeBotao);
                    window.parent.__serSidebarObserver = observer;
                }
            })();
        </script>
        """,
        height=0,
        width=0
    )

# --- 3. INICIALIZAÇÃO DO SISTEMA ---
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
        if st.button("Tentar Novamente / Sair", width='stretch'):
            st.session_state.logado = False
            st.rerun()

# --- 6. RODAPÉ DE VERSÃO ---
if st.session_state.logado:
    st.sidebar.divider()
    st.sidebar.caption(f"v3.1.0 - SER Jiu-Jitsu © {date.today().year}")