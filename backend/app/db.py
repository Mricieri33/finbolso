"""SQLite: conexão por requisição, esquema (v2, com contas) e migração do esquema antigo."""
import sqlite3
from collections.abc import Iterator

from .config import get_settings

VERSAO_ESQUEMA = 2

SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS usuarios (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    senha_hash TEXT NOT NULL,
    criado_em  TEXT NOT NULL,
    ativo      INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);
CREATE TABLE IF NOT EXISTS convites (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_hash TEXT NOT NULL UNIQUE,
    criado_em   TEXT NOT NULL,
    expira_em   TEXT NOT NULL,
    usado_em    TEXT,
    usado_por   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS sessoes (
    token_hash TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    criado_em  TEXT NOT NULL,
    expira_em  TEXT NOT NULL,
    ultimo_uso TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessoes_usuario ON sessoes(usuario_id);
CREATE TABLE IF NOT EXISTS meses (
    usuario_id INTEGER REFERENCES usuarios(id) ON DELETE CASCADE,
    ano_mes    TEXT NOT NULL CHECK (ano_mes GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    criado_em  TEXT NOT NULL DEFAULT (datetime('now')),
    copiado_de TEXT,
    UNIQUE (usuario_id, ano_mes)
);
CREATE TABLE IF NOT EXISTS lancamentos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id       INTEGER,
    ano_mes          TEXT NOT NULL,
    categoria        TEXT NOT NULL CHECK (length(trim(categoria)) > 0),
    saida_centavos   INTEGER NOT NULL DEFAULT 0 CHECK (saida_centavos >= 0),
    entrada_centavos INTEGER NOT NULL DEFAULT 0 CHECK (entrada_centavos >= 0),
    ordem            INTEGER NOT NULL DEFAULT 0,
    chave_cliente    TEXT,
    parcela          INTEGER NOT NULL DEFAULT 0 CHECK (parcela >= 0),
    parcelas_total   INTEGER NOT NULL DEFAULT 0 CHECK (parcelas_total >= 0),
    valor_total_centavos INTEGER NOT NULL DEFAULT 0 CHECK (valor_total_centavos >= 0),
    saida_itens      TEXT NOT NULL DEFAULT '[]',
    entrada_itens    TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (usuario_id, ano_mes) REFERENCES meses(usuario_id, ano_mes) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_lanc_mes ON lancamentos(usuario_id, ano_mes, ordem);
-- lixeira: cada linha excluída fica aqui (em JSON) até ser restaurada
CREATE TABLE IF NOT EXISTS excluidos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    ano_mes     TEXT NOT NULL,
    dados       TEXT NOT NULL,
    excluido_em TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_excluidos_mes ON excluidos(usuario_id, ano_mes);
CREATE UNIQUE INDEX IF NOT EXISTS idx_lanc_chave ON lancamentos(usuario_id, chave_cliente)
    WHERE chave_cliente IS NOT NULL;
"""


def connect() -> sqlite3.Connection:
    caminho = get_settings().db_path
    caminho.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: o FastAPI abre e fecha a conexão em threads diferentes do pool;
    # cada conexão serve uma única requisição por vez, então é seguro.
    conn = sqlite3.connect(caminho, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _migrar_v1_para_v2(conn: sqlite3.Connection) -> None:
    """Esquema antigo (sem contas) -> v2. Dados antigos ficam sem dono (usuario_id NULL) e passam
    à primeira conta criada. Faz uma cópia de segurança do arquivo antes de mexer."""
    caminho = get_settings().db_path
    copia = caminho.with_name(caminho.name + ".pre-v2.bak")
    if not copia.exists():
        dst = sqlite3.connect(copia)
        try:
            conn.backup(dst)
        finally:
            dst.close()
    colunas = {r["name"] for r in conn.execute("PRAGMA table_info(lancamentos)")}
    chave = "chave_cliente" if "chave_cliente" in colunas else "NULL"
    script = f"""
    BEGIN;
    ALTER TABLE meses RENAME TO meses_v1;
    ALTER TABLE lancamentos RENAME TO lancamentos_v1;
    DROP INDEX IF EXISTS idx_lanc_mes;
    DROP INDEX IF EXISTS idx_lanc_chave;
    {SCHEMA_V2}
    INSERT INTO meses (usuario_id, ano_mes, criado_em, copiado_de)
        SELECT NULL, ano_mes, criado_em, copiado_de FROM meses_v1;
    INSERT INTO lancamentos (id, usuario_id, ano_mes, categoria, saida_centavos, entrada_centavos, ordem, chave_cliente)
        SELECT id, NULL, ano_mes, categoria, saida_centavos, entrada_centavos, ordem, {chave} FROM lancamentos_v1;
    DROP TABLE lancamentos_v1;
    DROP TABLE meses_v1;
    PRAGMA user_version = {VERSAO_ESQUEMA};
    COMMIT;
    """
    try:
        conn.executescript(script)
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def init_db() -> None:
    conn = connect()
    try:
        conn.execute("PRAGMA foreign_keys = OFF")  # necessário para reconstruir tabelas
        versao = conn.execute("PRAGMA user_version").fetchone()[0]
        existe = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'meses'").fetchone()
        if versao < VERSAO_ESQUEMA and existe:
            _migrar_v1_para_v2(conn)
        else:
            conn.executescript(SCHEMA_V2)
            conn.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA}")
        # colunas novas em bancos que já existiam (0 = linha sem parcela)
        existentes = {r["name"] for r in conn.execute("PRAGMA table_info(lancamentos)")}
        for coluna in ("parcela", "parcelas_total", "valor_total_centavos"):
            if coluna not in existentes:
                conn.execute(f"ALTER TABLE lancamentos ADD COLUMN {coluna} INTEGER NOT NULL DEFAULT 0 CHECK ({coluna} >= 0)")
        for coluna in ("saida_itens", "entrada_itens"):  # listas em JSON
            if coluna not in existentes:
                conn.execute(f"ALTER TABLE lancamentos ADD COLUMN {coluna} TEXT NOT NULL DEFAULT '[]'")
        conn.commit()
        conn.execute("PRAGMA foreign_keys = ON")
    finally:
        conn.close()


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
