"""Acesso ao banco: funções simples sobre sqlite3. Tudo é filtrado por usuario_id (uid)."""
import sqlite3


class MesJaExiste(Exception):
    pass


_COLS_LANC = "id, categoria, saida_centavos, entrada_centavos, ordem, parcela"


def listar_meses(conn: sqlite3.Connection, uid: int) -> list[dict]:
    rows = conn.execute(
        "SELECT ano_mes, copiado_de, criado_em FROM meses WHERE usuario_id = ? ORDER BY ano_mes", (uid,)
    ).fetchall()
    return [dict(r) for r in rows]


def obter_mes(conn: sqlite3.Connection, uid: int, ano_mes: str) -> dict | None:
    row = conn.execute(
        "SELECT ano_mes, copiado_de, criado_em FROM meses WHERE usuario_id = ? AND ano_mes = ?", (uid, ano_mes)
    ).fetchone()
    return dict(row) if row else None


def mes_anterior(conn: sqlite3.Connection, uid: int, ano_mes: str) -> str | None:
    """Mês mais recente existente e anterior a ano_mes."""
    row = conn.execute(
        "SELECT ano_mes FROM meses WHERE usuario_id = ? AND ano_mes < ? ORDER BY ano_mes DESC LIMIT 1",
        (uid, ano_mes),
    ).fetchone()
    return row["ano_mes"] if row else None


def criar_mes(conn: sqlite3.Connection, uid: int, ano_mes: str) -> dict:
    """Cria o mês copiando categorias e valores do anterior (uma única vez).
    Linhas parceladas avançam para a parcela seguinte."""
    if obter_mes(conn, uid, ano_mes):
        raise MesJaExiste(ano_mes)
    anterior = mes_anterior(conn, uid, ano_mes)
    try:
        conn.execute("INSERT INTO meses (usuario_id, ano_mes, copiado_de) VALUES (?, ?, ?)", (uid, ano_mes, anterior))
        if anterior:
            conn.execute(
                """INSERT INTO lancamentos (usuario_id, ano_mes, categoria, saida_centavos, entrada_centavos, ordem, parcela)
                   SELECT ?, ?, categoria, saida_centavos, entrada_centavos, ordem,
                          CASE WHEN parcela > 0 THEN MIN(parcela + 1, 999) ELSE 0 END
                   FROM lancamentos WHERE usuario_id = ? AND ano_mes = ? ORDER BY ordem, id""",
                (uid, ano_mes, uid, anterior),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return obter_mes(conn, uid, ano_mes)  # type: ignore[return-value]


def listar_lancamentos(conn: sqlite3.Connection, uid: int, ano_mes: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_COLS_LANC} FROM lancamentos WHERE usuario_id = ? AND ano_mes = ? ORDER BY ordem, id",
        (uid, ano_mes),
    ).fetchall()
    return [dict(r) for r in rows]


def _por_chave(conn: sqlite3.Connection, uid: int, chave: str) -> dict | None:
    row = conn.execute(
        f"SELECT {_COLS_LANC} FROM lancamentos WHERE usuario_id = ? AND chave_cliente = ?", (uid, chave)
    ).fetchone()
    return dict(row) if row else None


def criar_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, dados: dict, chave: str | None = None) -> dict:
    """Com `chave`, a criação é idempotente: a mesma chave devolve a linha já criada."""
    if chave and (existente := _por_chave(conn, uid, chave)):
        return existente
    ordem = conn.execute(
        "SELECT COALESCE(MAX(ordem), 0) + 1 FROM lancamentos WHERE usuario_id = ? AND ano_mes = ?", (uid, ano_mes)
    ).fetchone()[0]
    try:
        cur = conn.execute(
            "INSERT INTO lancamentos (usuario_id, ano_mes, categoria, saida_centavos, entrada_centavos, ordem, chave_cliente, parcela) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, ano_mes, dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], ordem, chave,
             dados.get("parcela") or 0),
        )
    except sqlite3.IntegrityError:  # corrida: duas requisições com a mesma chave
        conn.rollback()
        if chave and (existente := _por_chave(conn, uid, chave)):
            return existente
        raise
    conn.commit()
    return obter_lancamento(conn, uid, ano_mes, cur.lastrowid)  # type: ignore[arg-type,return-value]


def obter_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, lid: int) -> dict | None:
    row = conn.execute(
        f"SELECT {_COLS_LANC} FROM lancamentos WHERE id = ? AND usuario_id = ? AND ano_mes = ?", (lid, uid, ano_mes)
    ).fetchone()
    return dict(row) if row else None


def atualizar_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, lid: int, dados: dict) -> dict | None:
    cur = conn.execute(
        "UPDATE lancamentos SET categoria = ?, saida_centavos = ?, entrada_centavos = ?, parcela = COALESCE(?, parcela) "
        "WHERE id = ? AND usuario_id = ? AND ano_mes = ?",
        (dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], dados.get("parcela"), lid, uid, ano_mes),
    )
    conn.commit()
    return obter_lancamento(conn, uid, ano_mes, lid) if cur.rowcount else None


def reordenar_lancamentos(conn: sqlite3.Connection, uid: int, ano_mes: str, ids: list[int]) -> bool:
    """Grava a nova ordem. `ids` precisa conter exatamente as linhas do mês, sem repetição."""
    if sorted(ids) != sorted(l["id"] for l in listar_lancamentos(conn, uid, ano_mes)):
        return False
    conn.executemany(
        "UPDATE lancamentos SET ordem = ? WHERE id = ? AND usuario_id = ? AND ano_mes = ?",
        [(posicao, lid, uid, ano_mes) for posicao, lid in enumerate(ids, 1)],
    )
    conn.commit()
    return True


def excluir_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, lid: int) -> bool:
    cur = conn.execute(
        "DELETE FROM lancamentos WHERE id = ? AND usuario_id = ? AND ano_mes = ?", (lid, uid, ano_mes)
    )
    conn.commit()
    return cur.rowcount > 0


def resumo(conn: sqlite3.Connection, uid: int, ano_mes: str) -> dict:
    row = conn.execute(
        "SELECT COALESCE(SUM(saida_centavos), 0) AS s, COALESCE(SUM(entrada_centavos), 0) AS e "
        "FROM lancamentos WHERE usuario_id = ? AND ano_mes = ?",
        (uid, ano_mes),
    ).fetchone()
    return {"total_saidas": row["s"], "total_entradas": row["e"], "diferenca": row["e"] - row["s"]}


def comparacao(conn: sqlite3.Connection, uid: int) -> list[dict]:
    rows = conn.execute(
        """SELECT m.ano_mes,
                  COALESCE(SUM(l.entrada_centavos), 0) AS total_entradas,
                  COALESCE(SUM(l.saida_centavos), 0)   AS total_saidas
           FROM meses m LEFT JOIN lancamentos l ON l.usuario_id = m.usuario_id AND l.ano_mes = m.ano_mes
           WHERE m.usuario_id = ?
           GROUP BY m.ano_mes ORDER BY m.ano_mes""",
        (uid,),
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
