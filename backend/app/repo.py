"""Acesso ao banco: funções simples sobre sqlite3."""
import sqlite3


class MesJaExiste(Exception):
    pass


def _lanc(row: sqlite3.Row) -> dict:
    return dict(row)


def listar_meses(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM meses ORDER BY ano_mes").fetchall()
    return [dict(r) for r in rows]


def obter_mes(conn: sqlite3.Connection, ano_mes: str) -> dict | None:
    row = conn.execute("SELECT * FROM meses WHERE ano_mes = ?", (ano_mes,)).fetchone()
    return dict(row) if row else None


def mes_anterior(conn: sqlite3.Connection, ano_mes: str) -> str | None:
    """Mês mais recente existente e anterior a ano_mes."""
    row = conn.execute(
        "SELECT ano_mes FROM meses WHERE ano_mes < ? ORDER BY ano_mes DESC LIMIT 1",
        (ano_mes,),
    ).fetchone()
    return row["ano_mes"] if row else None


def criar_mes(conn: sqlite3.Connection, ano_mes: str) -> dict:
    """Cria o mês copiando categorias e valores do anterior (uma única vez)."""
    if obter_mes(conn, ano_mes):
        raise MesJaExiste(ano_mes)
    anterior = mes_anterior(conn, ano_mes)
    try:
        conn.execute("INSERT INTO meses (ano_mes, copiado_de) VALUES (?, ?)", (ano_mes, anterior))
        if anterior:
            conn.execute(
                """INSERT INTO lancamentos (ano_mes, categoria, saida_centavos, entrada_centavos, ordem)
                   SELECT ?, categoria, saida_centavos, entrada_centavos, ordem
                   FROM lancamentos WHERE ano_mes = ? ORDER BY ordem, id""",
                (ano_mes, anterior),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return obter_mes(conn, ano_mes)  # type: ignore[return-value]


def listar_lancamentos(conn: sqlite3.Connection, ano_mes: str) -> list[dict]:
    rows = conn.execute(
        "SELECT id, categoria, saida_centavos, entrada_centavos, ordem "
        "FROM lancamentos WHERE ano_mes = ? ORDER BY ordem, id",
        (ano_mes,),
    ).fetchall()
    return [_lanc(r) for r in rows]


def _por_chave(conn: sqlite3.Connection, chave: str) -> dict | None:
    row = conn.execute(
        "SELECT id, categoria, saida_centavos, entrada_centavos, ordem "
        "FROM lancamentos WHERE chave_cliente = ?",
        (chave,),
    ).fetchone()
    return _lanc(row) if row else None


def criar_lancamento(conn: sqlite3.Connection, ano_mes: str, dados: dict, chave: str | None = None) -> dict:
    """Com `chave`, a criação é idempotente: a mesma chave devolve a linha já criada."""
    if chave and (existente := _por_chave(conn, chave)):
        return existente
    ordem = conn.execute(
        "SELECT COALESCE(MAX(ordem), 0) + 1 FROM lancamentos WHERE ano_mes = ?", (ano_mes,)
    ).fetchone()[0]
    try:
        cur = conn.execute(
            "INSERT INTO lancamentos (ano_mes, categoria, saida_centavos, entrada_centavos, ordem, chave_cliente) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (ano_mes, dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], ordem, chave),
        )
    except sqlite3.IntegrityError:  # corrida: duas requisições com a mesma chave
        conn.rollback()
        if chave and (existente := _por_chave(conn, chave)):
            return existente
        raise
    conn.commit()
    return obter_lancamento(conn, ano_mes, cur.lastrowid)  # type: ignore[return-value]


def obter_lancamento(conn: sqlite3.Connection, ano_mes: str, lid: int) -> dict | None:
    row = conn.execute(
        "SELECT id, categoria, saida_centavos, entrada_centavos, ordem "
        "FROM lancamentos WHERE id = ? AND ano_mes = ?",
        (lid, ano_mes),
    ).fetchone()
    return _lanc(row) if row else None


def atualizar_lancamento(conn: sqlite3.Connection, ano_mes: str, lid: int, dados: dict) -> dict | None:
    cur = conn.execute(
        "UPDATE lancamentos SET categoria = ?, saida_centavos = ?, entrada_centavos = ? "
        "WHERE id = ? AND ano_mes = ?",
        (dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], lid, ano_mes),
    )
    conn.commit()
    return obter_lancamento(conn, ano_mes, lid) if cur.rowcount else None


def excluir_lancamento(conn: sqlite3.Connection, ano_mes: str, lid: int) -> bool:
    cur = conn.execute("DELETE FROM lancamentos WHERE id = ? AND ano_mes = ?", (lid, ano_mes))
    conn.commit()
    return cur.rowcount > 0


def resumo(conn: sqlite3.Connection, ano_mes: str) -> dict:
    row = conn.execute(
        "SELECT COALESCE(SUM(saida_centavos), 0) AS s, COALESCE(SUM(entrada_centavos), 0) AS e "
        "FROM lancamentos WHERE ano_mes = ?",
        (ano_mes,),
    ).fetchone()
    return {"total_saidas": row["s"], "total_entradas": row["e"], "diferenca": row["e"] - row["s"]}


def comparacao(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT m.ano_mes,
                  COALESCE(SUM(l.entrada_centavos), 0) AS total_entradas,
                  COALESCE(SUM(l.saida_centavos), 0)   AS total_saidas
           FROM meses m LEFT JOIN lancamentos l ON l.ano_mes = m.ano_mes
           GROUP BY m.ano_mes ORDER BY m.ano_mes"""
    ).fetchall()
    return [
        {
            "ano_mes": r["ano_mes"],
            "total_entradas": r["total_entradas"],
            "total_saidas": r["total_saidas"],
            "saldo": r["total_entradas"] - r["total_saidas"],
        }
        for r in rows
    ]
