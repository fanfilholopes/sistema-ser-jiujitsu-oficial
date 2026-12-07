import streamlit as st
import psycopg2
import psycopg2.extras
from psycopg2 import pool
from datetime import date, datetime

# --- POOL DE CONEXÃO COM CACHE ---
@st.cache_resource
def get_pool():
    try:
        return psycopg2.pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=10,
            host=st.secrets["postgres"]["host"],
            database=st.secrets["postgres"]["database"],
            user=st.secrets["postgres"]["user"],
            password=st.secrets["postgres"]["password"],
            port=st.secrets["postgres"]["port"],
            sslmode="require"
        )
    except Exception as e:
        st.error(f"Erro grave ao criar o pool de conexão: {e}")
        return None

# --- EXECUTOR DE QUERIES ---
def executar_query(query, params=None, fetch=False):
    db_pool = get_pool()
    if not db_pool:
        return None
    
    conn = db_pool.getconn()
    
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
            cur.execute(query, params)
            if fetch:
                resultados = cur.fetchall()
                return resultados
            else:
                conn.commit()
                return True
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return "ERRO_DUPLICADO"
    except Exception as e:
        conn.rollback()
        st.error(f"Erro SQL: {e}")
        return None
    finally:
        db_pool.putconn(conn)

# =======================================================
# --- FUNÇÕES ESPECIALIZADAS EM GRADUAÇÃO (RESETS) ---
# =======================================================

def registrar_grau_direto(id_aluno, id_professor=None, data_grau=None):
    """
    Executa o Reset Automático de Grau (com suporte a data retroativa):
    1. Sobe +1 na contagem de graus do aluno.
    2. Atualiza a data_ultimo_grau para a data informada (ou hoje, por padrão).
    3. Salva no histórico de graduações com a mesma data.
    """
    data_ref = data_grau or date.today()

    # Busca dados atuais para o histórico
    aluno = executar_query("SELECT faixa, graus FROM usuarios WHERE id=%s", (id_aluno,), fetch=True)
    if aluno:
        faixa_atual = aluno[0]['faixa']
        novo_grau = (aluno[0]['graus'] or 0) + 1
        
        # 1 e 2. Atualiza Usuário
        sql_user = "UPDATE usuarios SET graus = %s, data_ultimo_grau = %s WHERE id = %s"
        executar_query(sql_user, (novo_grau, data_ref, id_aluno))
        
        # 3. Salva Histórico
        sql_hist = """
            INSERT INTO historico_graduacoes (id_aluno, faixa, grau, data_graduacao, id_professor) 
            VALUES (%s, %s, %s, %s, %s)
        """
        executar_query(sql_hist, (id_aluno, faixa_atual, novo_grau, data_ref, id_professor))
        return True
    return False

def registrar_nova_faixa(id_aluno, nova_faixa, manter_graus=False, id_professor=None, data_faixa=None):
    """
    Executa a Troca de Cor (Reset de Faixa):
    1. Muda a cor da faixa.
    2. Zera os graus (salvo se manter_graus=True por mérito competitivo).
    3. Atualiza data_ultimo_grau para a data informada (ou hoje).
    4. Salva no histórico.
    """
    data_ref = data_faixa or date.today()

    graus_finais = 0
    if manter_graus:
        res = executar_query("SELECT graus FROM usuarios WHERE id=%s", (id_aluno,), fetch=True)
        graus_finais = res[0]['graus'] if res else 0

    # Atualiza Usuário
    sql_user = "UPDATE usuarios SET faixa = %s, graus = %s, data_ultimo_grau = %s WHERE id = %s"
    executar_query(sql_user, (nova_faixa, graus_finais, data_ref, id_aluno))
    
    # Salva Histórico
    sql_hist = """
        INSERT INTO historico_graduacoes (id_aluno, faixa, grau, data_graduacao, id_professor) 
        VALUES (%s, %s, %s, %s, %s)
    """
    executar_query(sql_hist, (id_aluno, nova_faixa, graus_finais, data_ref, id_professor))
    return True

# =======================================================
# --- FUNÇÕES DE CONFORMIDADE LGPD (LEI 13.709/2018) ---
# =======================================================

def registrar_log_lgpd(id_usuario, acao, detalhes=None, id_ator=None):
    """Registra evento de auditoria LGPD para o titular."""
    ator = id_ator if id_ator is not None else id_usuario
    return executar_query(
        """
        INSERT INTO logs_lgpd (id_usuario, id_ator, acao, detalhes, criado_em)
        VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
        """,
        (id_usuario, ator, acao, detalhes)
    )

def registrar_consentimento_lgpd(
    id_usuario,
    versao_termo="v1.0",
    nome_responsavel=None,
    telefone_responsavel=None,
    responsavel_cpf=None
):
    """Registra o aceite explícito do termo LGPD e dados do responsável (quando aplicável)."""
    sql = """
        UPDATE usuarios
        SET lgpd_aceito = TRUE,
            lgpd_data_aceite = CURRENT_TIMESTAMP,
            lgpd_versao_termo = %s,
            nome_responsavel = COALESCE(%s, nome_responsavel),
            telefone_responsavel = COALESCE(%s, telefone_responsavel),
            responsavel_cpf = COALESCE(%s, responsavel_cpf)
        WHERE id = %s
    """
    ok = executar_query(
        sql,
        (versao_termo, nome_responsavel, telefone_responsavel, responsavel_cpf, id_usuario)
    )
    if ok:
        registrar_log_lgpd(
            id_usuario=id_usuario,
            acao="CONSENTIMENTO_LGPD",
            detalhes=f"Termo {versao_termo} aceito."
        )
    return bool(ok)

def solicitar_exclusao_lgpd(id_usuario, motivo=None):
    """Registra solicitação de revogação de consentimento / exclusão ou anonimização."""
    sql = """
        UPDATE usuarios
        SET solicitacao_exclusao = TRUE,
            data_solicitacao_exclusao = CURRENT_TIMESTAMP
        WHERE id = %s
    """
    ok = executar_query(sql, (id_usuario,))
    if ok:
        det = f"Motivo: {motivo.strip()}" if motivo and motivo.strip() else "Solicitação registrada pelo titular."
        registrar_log_lgpd(
            id_usuario=id_usuario,
            acao="SOLICITACAO_EXCLUSAO_LGPD",
            detalhes=det
        )
    return bool(ok)

def exportar_dados_titular_lgpd(id_usuario, id_ator=None):
    """Retorna dicionário estruturado com os dados do titular e registra acesso/portabilidade."""
    usuario_rows = executar_query(
        """
        SELECT id, nome_completo, email, telefone, perfil, id_filial, id_turma,
               faixa, graus, data_inicio, data_graduacao, data_ultimo_grau,
               data_nascimento, nome_responsavel, telefone_responsavel, responsavel_cpf,
               status_conta, data_criacao, lgpd_aceito, lgpd_data_aceite, lgpd_versao_termo,
               solicitacao_exclusao, data_solicitacao_exclusao, anonimizado, data_anonimizacao
        FROM usuarios
        WHERE id = %s
        """,
        (id_usuario,),
        fetch=True
    ) or []

    if not usuario_rows:
        return None

    dados_usuario = dict(usuario_rows[0])
    for k, v in list(dados_usuario.items()):
        if isinstance(v, (date, datetime)):
            dados_usuario[k] = v.isoformat()

    checkins_rows = executar_query(
        """
        SELECT id, id_turma, id_filial, data_aula, validado, created_at
        FROM checkins
        WHERE id_aluno = %s
        ORDER BY data_aula DESC, id DESC
        """,
        (id_usuario,),
        fetch=True
    ) or []

    graduacoes_rows = executar_query(
        """
        SELECT id, faixa, grau, data_graduacao, id_professor
        FROM historico_graduacoes
        WHERE id_aluno = %s
        ORDER BY data_graduacao DESC, id DESC
        """,
        (id_usuario,),
        fetch=True
    ) or []

    competicoes_rows = executar_query(
        """
        SELECT id, id_filial, data_competicao, nome_campeonato, medalha, pontos, status
        FROM historico_competicoes
        WHERE id_aluno = %s
        ORDER BY data_competicao DESC, id DESC
        """,
        (id_usuario,),
        fetch=True
    ) or []

    def _serializar_lista(rows):
        lista = []
        for r in rows:
            item = dict(r)
            for ck, cv in list(item.items()):
                if isinstance(cv, (date, datetime)):
                    item[ck] = cv.isoformat()
            lista.append(item)
        return lista

    registrar_log_lgpd(
        id_usuario=id_usuario,
        acao="EXPORTACAO_DADOS_LGPD",
        detalhes="Exportação de dados pessoais do titular.",
        id_ator=id_ator or id_usuario
    )

    return {
        "gerado_em": datetime.now().isoformat(),
        "titular": dados_usuario,
        "checkins": _serializar_lista(checkins_rows),
        "historico_graduacoes": _serializar_lista(graduacoes_rows),
        "historico_competicoes": _serializar_lista(competicoes_rows)
    }

def anonimizar_usuario_lgpd(id_usuario, id_ator=None):
    """
    Anonimiza dados pessoais identificáveis do usuário mantendo histórico técnico
    (presenças, graduações e competições agregadas) para integridade do sistema.
    """
    nome_anonimo = f"Titular Anonimizado #{id_usuario}"
    email_anonimo = f"anonimizado_{id_usuario}@lgpd.local"

    sql = """
        UPDATE usuarios
        SET nome_completo = %s,
            email = %s,
            telefone = NULL,
            data_nascimento = NULL,
            nome_responsavel = NULL,
            telefone_responsavel = NULL,
            responsavel_cpf = NULL,
            foto_perfil = NULL,
            status_conta = 'Anonimizado',
            anonimizado = TRUE,
            data_anonimizacao = CURRENT_TIMESTAMP,
            solicitacao_exclusao = FALSE
        WHERE id = %s
    """
    ok = executar_query(sql, (nome_anonimo, email_anonimo, id_usuario))
    if ok:
        registrar_log_lgpd(
            id_usuario=id_usuario,
            acao="ANONIMIZACAO_LGPD",
            detalhes="Dados pessoais anonimizados conforme LGPD.",
            id_ator=id_ator or id_usuario
        )
    return bool(ok)

# --- SETUP INICIAL ---
def setup_database():
    queries = [
        # Tabela de Check-ins (Frequência)
        """CREATE TABLE IF NOT EXISTS checkins (
            id SERIAL PRIMARY KEY,
            id_aluno INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
            id_turma INTEGER,
            id_filial INTEGER,
            data_aula DATE DEFAULT CURRENT_DATE,
            validado BOOLEAN DEFAULT FALSE,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );""",
        
        # Tabela de Histórico de Graduações
        """CREATE TABLE IF NOT EXISTS historico_graduacoes (
            id SERIAL PRIMARY KEY,
            id_aluno INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
            faixa VARCHAR(50),
            grau INTEGER,
            data_graduacao DATE DEFAULT CURRENT_DATE,
            id_professor INTEGER
        );""",

        # Tabela de Solicitações (Fluxo de Faixa)
        """CREATE TABLE IF NOT EXISTS solicitacoes_graduacao (
            id SERIAL PRIMARY KEY,
            id_aluno INT,
            id_filial INT,
            faixa_atual TEXT,
            nova_faixa TEXT,
            data_solicitacao DATE DEFAULT CURRENT_DATE,
            status TEXT DEFAULT 'Pendente' 
        );""",
        
        # Tabela de Avisos
        """CREATE TABLE IF NOT EXISTS avisos (
            id SERIAL PRIMARY KEY,
            titulo TEXT,
            mensagem TEXT,
            data_postagem DATE DEFAULT CURRENT_DATE,
            publico_alvo TEXT DEFAULT 'Todos',
            ativo BOOLEAN DEFAULT TRUE
        );""",

        # Tabela de Logs de Auditoria LGPD
        """CREATE TABLE IF NOT EXISTS logs_lgpd (
            id SERIAL PRIMARY KEY,
            id_usuario INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
            id_ator INTEGER,
            acao VARCHAR(80) NOT NULL,
            detalhes TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );""",
        
        # Atualizações de Colunas Necessárias
        "ALTER TABLE turmas ADD COLUMN IF NOT EXISTS responsavel TEXT;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS data_inicio DATE DEFAULT CURRENT_DATE;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS data_ultimo_grau DATE;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS foto_perfil TEXT;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS lgpd_aceito BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS lgpd_data_aceite TIMESTAMP;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS lgpd_versao_termo VARCHAR(20);",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS responsavel_cpf VARCHAR(20);",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS solicitacao_exclusao BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS data_solicitacao_exclusao TIMESTAMP;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS anonimizado BOOLEAN DEFAULT FALSE;",
        "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS data_anonimizacao TIMESTAMP;"
    ]
    
    db_pool = get_pool()
    if db_pool:
        conn = db_pool.getconn()
        try:
            with conn.cursor() as cur:
                for q in queries:
                    try: 
                        cur.execute(q)
                    except: 
                        conn.rollback()
                conn.commit()
        except: 
            pass
        finally: 
            db_pool.putconn(conn)