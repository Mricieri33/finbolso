"""Acesso ao banco: funções simples sobre sqlite3. Tudo é filtrado por usuario_id (uid)."""
import json
import sqlite3


class MesJaExiste(Exception):
    pass


_COLS_LANC = "id, categoria, saida_centavos, entrada_centavos, ordem, parcela, parcelas_total, valor_total_centavos, saida_itens, entrada_itens"


def _lancamento(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["saida_itens"] = json.loads(d["saida_itens"])
    d["entrada_itens"] = json.loads(d["entrada_itens"])
    return d


def _json_ou_nada(itens: list[int] | None) -> str | None:
    return None if itens is None else json.dumps(itens)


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
    Se o mês tinha sido excluído, as linhas dele voltam no lugar da cópia.
    Linhas parceladas avançam para a parcela seguinte; as já quitadas vêm sem valor e sem parcela."""
    if obter_mes(conn, uid, ano_mes):
        raise MesJaExiste(ano_mes)
    guardadas = _linhas_do_mes_excluido(conn, uid, ano_mes)
    anterior = None if guardadas else mes_anterior(conn, uid, ano_mes)
    try:
        conn.execute("INSERT INTO meses (usuario_id, ano_mes, copiado_de) VALUES (?, ?, ?)", (uid, ano_mes, anterior))
        if anterior:
            quitada = "(parcelas_total > 0 AND parcela >= parcelas_total)"
            conn.execute(
                f"""INSERT INTO lancamentos (usuario_id, ano_mes, categoria, saida_centavos, entrada_centavos, ordem,
                                             parcela, parcelas_total, valor_total_centavos, saida_itens, entrada_itens)
                   SELECT ?, ?, categoria,
                          CASE WHEN {quitada} THEN 0 ELSE saida_centavos END,
                          entrada_centavos, ordem,
                          CASE WHEN {quitada} OR parcela = 0 THEN 0 ELSE MIN(parcela + 1, 999) END,
                          CASE WHEN {quitada} THEN 0 ELSE parcelas_total END,
                          CASE WHEN {quitada} THEN 0 ELSE valor_total_centavos END,
                          CASE WHEN {quitada} THEN '[]' ELSE saida_itens END,
                          entrada_itens
                   FROM lancamentos WHERE usuario_id = ? AND ano_mes = ? ORDER BY ordem, id""",
                (uid, ano_mes, uid, anterior),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    for linha in guardadas:
        restaurar_excluido(conn, uid, ano_mes, linha["id"])
    return obter_mes(conn, uid, ano_mes)  # type: ignore[return-value]


def _linhas_do_mes_excluido(conn: sqlite3.Connection, uid: int, ano_mes: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id FROM excluidos WHERE usuario_id = ? AND ano_mes = ? AND json_extract(dados, '$.do_mes') "
        "ORDER BY id",
        (uid, ano_mes),
    ).fetchall()


def meses_excluidos(conn: sqlite3.Connection, uid: int) -> list[str]:
    """Meses excluídos que ainda têm linhas para voltar."""
    rows = conn.execute(
        "SELECT DISTINCT ano_mes FROM excluidos WHERE usuario_id = ? AND json_extract(dados, '$.do_mes') "
        "AND ano_mes NOT IN (SELECT ano_mes FROM meses WHERE usuario_id = ?) ORDER BY ano_mes",
        (uid, uid),
    ).fetchall()
    return [r["ano_mes"] for r in rows]


def excluir_mes(conn: sqlite3.Connection, uid: int, ano_mes: str) -> None:
    """Apaga o mês; as linhas vão para a lixeira, marcadas para voltar se ele for recriado."""
    try:
        conn.executemany(
            "INSERT INTO excluidos (usuario_id, ano_mes, dados) VALUES (?, ?, ?)",
            [(uid, ano_mes, json.dumps({**l, "do_mes": True})) for l in listar_lancamentos(conn, uid, ano_mes)],
        )
        conn.execute("DELETE FROM lancamentos WHERE usuario_id = ? AND ano_mes = ?", (uid, ano_mes))
        conn.execute("DELETE FROM meses WHERE usuario_id = ? AND ano_mes = ?", (uid, ano_mes))
        conn.execute("UPDATE meses SET copiado_de = NULL WHERE usuario_id = ? AND copiado_de = ?", (uid, ano_mes))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def renomear_mes(conn: sqlite3.Connection, uid: int, atual: str, novo: str) -> dict:
    """Troca o mês/ano, levando junto os lançamentos e as referências de "copiado de"."""
    if novo == atual:
        return obter_mes(conn, uid, atual)  # type: ignore[return-value]
    if obter_mes(conn, uid, novo):
        raise MesJaExiste(novo)
    try:
        conn.execute("BEGIN")
        conn.execute("PRAGMA defer_foreign_keys = ON")  # confere a chave só no commit
        conn.execute("UPDATE meses SET ano_mes = ? WHERE usuario_id = ? AND ano_mes = ?", (novo, uid, atual))
        conn.execute("UPDATE lancamentos SET ano_mes = ? WHERE usuario_id = ? AND ano_mes = ?", (novo, uid, atual))
        conn.execute("UPDATE excluidos SET ano_mes = ? WHERE usuario_id = ? AND ano_mes = ?", (novo, uid, atual))
        conn.execute("UPDATE meses SET copiado_de = ? WHERE usuario_id = ? AND copiado_de = ?", (novo, uid, atual))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return obter_mes(conn, uid, novo)  # type: ignore[return-value]


def listar_lancamentos(conn: sqlite3.Connection, uid: int, ano_mes: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_COLS_LANC} FROM lancamentos WHERE usuario_id = ? AND ano_mes = ? ORDER BY ordem, id",
        (uid, ano_mes),
    ).fetchall()
    return [_lancamento(r) for r in rows]


def _por_chave(conn: sqlite3.Connection, uid: int, chave: str) -> dict | None:
    row = conn.execute(
        f"SELECT {_COLS_LANC} FROM lancamentos WHERE usuario_id = ? AND chave_cliente = ?", (uid, chave)
    ).fetchone()
    return _lancamento(row) if row else None


def criar_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, dados: dict, chave: str | None = None) -> dict:
    """Com `chave`, a criação é idempotente: a mesma chave devolve a linha já criada."""
    if chave and (existente := _por_chave(conn, uid, chave)):
        return existente
    ordem = conn.execute(
        "SELECT COALESCE(MAX(ordem), 0) + 1 FROM lancamentos WHERE usuario_id = ? AND ano_mes = ?", (uid, ano_mes)
    ).fetchone()[0]
    try:
        cur = conn.execute(
            "INSERT INTO lancamentos (usuario_id, ano_mes, categoria, saida_centavos, entrada_centavos, ordem, chave_cliente, parcela, "
            "parcelas_total, valor_total_centavos, saida_itens, entrada_itens) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, ano_mes, dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], ordem, chave,
             dados.get("parcela") or 0, dados.get("parcelas_total") or 0, dados.get("valor_total_centavos") or 0,
             json.dumps(dados.get("saida_itens") or []), json.dumps(dados.get("entrada_itens") or [])),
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
    return _lancamento(row) if row else None


def atualizar_lancamento(conn: sqlite3.Connection, uid: int, ano_mes: str, lid: int, dados: dict) -> dict | None:
    cur = conn.execute(
        "UPDATE lancamentos SET categoria = ?, saida_centavos = ?, entrada_centavos = ?, parcela = COALESCE(?, parcela), "
        "parcelas_total = COALESCE(?, parcelas_total), valor_total_centavos = COALESCE(?, valor_total_centavos), "
        "saida_itens = COALESCE(?, saida_itens), entrada_itens = COALESCE(?, entrada_itens) "
        "WHERE id = ? AND usuario_id = ? AND ano_mes = ?",
        (dados["categoria"], dados["saida_centavos"], dados["entrada_centavos"], dados.get("parcela"),
         dados.get("parcelas_total"), dados.get("valor_total_centavos"),
         _json_ou_nada(dados.get("saida_itens")), _json_ou_nada(dados.get("entrada_itens")), lid, uid, ano_mes),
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
    """Tira a linha do mês e guarda uma cópia na lixeira."""
    linha = obter_lancamento(conn, uid, ano_mes, lid)
    if not linha:
        return False
    conn.execute(
        "INSERT INTO excluidos (usuario_id, ano_mes, dados) VALUES (?, ?, ?)", (uid, ano_mes, json.dumps(linha))
    )
    conn.execute("DELETE FROM lancamentos WHERE id = ? AND usuario_id = ? AND ano_mes = ?", (lid, uid, ano_mes))
    conn.commit()
    return True


def listar_excluidos(conn: sqlite3.Connection, uid: int, ano_mes: str) -> list[dict]:
    """Lixeira do mês, da exclusão mais recente para a mais antiga."""
    rows = conn.execute(
        "SELECT id, dados, excluido_em FROM excluidos WHERE usuario_id = ? AND ano_mes = ? ORDER BY id DESC",
        (uid, ano_mes),
    ).fetchall()
    return [{**json.loads(r["dados"]), "id": r["id"], "excluido_em": r["excluido_em"]} for r in rows]


def restaurar_excluido(conn: sqlite3.Connection, uid: int, ano_mes: str, eid: int) -> dict | None:
    """Devolve a linha ao mês, na posição em que estava."""
    row = conn.execute(
        "SELECT dados FROM excluidos WHERE id = ? AND usuario_id = ? AND ano_mes = ?", (eid, uid, ano_mes)
    ).fetchone()
    if not row:
        return None
    dados = json.loads(row["dados"])
    # remove primeiro: se outra requisição já restaurou, não duplica
    if not conn.execute("DELETE FROM excluidos WHERE id = ?", (eid,)).rowcount:
        return None
    nova = criar_lancamento(conn, uid, ano_mes, dados)
    conn.execute("UPDATE lancamentos SET ordem = ? WHERE id = ?", (dados["ordem"], nova["id"]))
    conn.commit()
    return obter_lancamento(conn, uid, ano_mes, nova["id"])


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
