"""Ferramentas que a IA pode chamar para consultar o orçamento. Todas são SÓ LEITURA.

O usuário vem da sessão e fica preso aqui: a IA não escolhe nem enxerga o id de ninguém.
"""
import re
import sqlite3

from . import chat, repo
from .models import ANO_MES_RE

DECLARACOES = [
    {
        "name": "listar_meses",
        "description": "Lista os meses que existem no orçamento, no formato AAAA-MM.",
    },
    {
        "name": "ver_mes",
        "description": "Totais de um mês e quanto entrou e saiu em cada categoria, em centavos.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"ano_mes": {"type": "STRING", "description": "Mês no formato AAAA-MM"}},
            "required": ["ano_mes"],
        },
    },
    {
        "name": "comparar_meses",
        "description": "Total de entradas, saídas e saldo de cada mês, em centavos.",
    },
]


class Ferramentas:
    def __init__(self, conn: sqlite3.Connection, uid: int) -> None:
        self._conn, self._uid = conn, uid

    def executar(self, nome: str, args: dict) -> dict:
        """Os argumentos vêm da IA: são validados, e erro vira resposta para ela, não exceção."""
        if nome == "listar_meses":
            return {"meses": [m["ano_mes"] for m in repo.listar_meses(self._conn, self._uid)]}
        if nome == "comparar_meses":
            return {"meses": repo.comparacao(self._conn, self._uid)}
        if nome == "ver_mes":
            return self._ver_mes(str(args.get("ano_mes", "")))
        return {"erro": "ferramenta desconhecida"}

    def _ver_mes(self, ano_mes: str) -> dict:
        if not re.fullmatch(ANO_MES_RE, ano_mes) or not repo.obter_mes(self._conn, self._uid, ano_mes):
            return {"erro": "mês não encontrado"}
        lancs = repo.listar_lancamentos(self._conn, self._uid, ano_mes)
        entradas: dict[str, int] = {}
        for l in lancs:
            if l["entrada_centavos"]:
                entradas[l["categoria"]] = entradas.get(l["categoria"], 0) + l["entrada_centavos"]
        return {
            "mes": ano_mes,
            "resumo_centavos": repo.resumo(self._conn, self._uid, ano_mes),
            "categorias_entrada_centavos": entradas,
            "categorias_saida_centavos": dict(chat.agrupar_saidas(lancs)),
        }
