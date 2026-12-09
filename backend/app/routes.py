"""Endpoints REST sob /api."""
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from . import chat, events, repo
from .backup import gerente
from .db import get_conn
from .models import (
    ANO_MES_RE, AnaliseIn, ChatIn, ChatOut, ComparacaoMes, Lancamento, LancamentoCriar, LancamentoIn,
    Mes, MesDetalhe, MesIn, Resumo,
)

router = APIRouter(prefix="/api")

Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
AnoMesPath = Annotated[str, Path(pattern=ANO_MES_RE, description="AAAA-MM")]


def _mes_ou_404(conn: sqlite3.Connection, ano_mes: str) -> dict:
    mes = repo.obter_mes(conn, ano_mes)
    if not mes:
        raise HTTPException(404, f"Mês {ano_mes} não existe")
    return mes


@router.get("/meses", response_model=list[Mes])
def listar_meses(conn: Conn):
    return repo.listar_meses(conn)


@router.post("/meses", response_model=Mes, status_code=201)
def criar_mes(corpo: MesIn, conn: Conn):
    try:
        mes = repo.criar_mes(conn, corpo.ano_mes)
    except repo.MesJaExiste:
        raise HTTPException(409, f"Mês {corpo.ano_mes} já existe")
    events.alterado()
    return mes


@router.get("/meses/{ano_mes}", response_model=MesDetalhe)
def obter_mes(ano_mes: AnoMesPath, conn: Conn):
    mes = _mes_ou_404(conn, ano_mes)
    return {**mes, "lancamentos": repo.listar_lancamentos(conn, ano_mes),
            "resumo": repo.resumo(conn, ano_mes)}


@router.get("/meses/{ano_mes}/lancamentos", response_model=list[Lancamento])
def listar_lancamentos(ano_mes: AnoMesPath, conn: Conn):
    _mes_ou_404(conn, ano_mes)
    return repo.listar_lancamentos(conn, ano_mes)


@router.post("/meses/{ano_mes}/lancamentos", response_model=Lancamento, status_code=201)
def criar_lancamento(ano_mes: AnoMesPath, corpo: LancamentoCriar, conn: Conn):
    _mes_ou_404(conn, ano_mes)
    dados = corpo.model_dump(exclude={"chave_cliente"})
    novo = repo.criar_lancamento(conn, ano_mes, dados, corpo.chave_cliente)
    events.alterado()
    return novo


@router.put("/meses/{ano_mes}/lancamentos/{lid}", response_model=Lancamento)
def atualizar_lancamento(ano_mes: AnoMesPath, lid: int, corpo: LancamentoIn, conn: Conn):
    _mes_ou_404(conn, ano_mes)
    atual = repo.atualizar_lancamento(conn, ano_mes, lid, corpo.model_dump())
    if not atual:
        raise HTTPException(404, "Lançamento não encontrado")
    events.alterado()
    return atual


@router.delete("/meses/{ano_mes}/lancamentos/{lid}", status_code=204)
def excluir_lancamento(ano_mes: AnoMesPath, lid: int, conn: Conn):
    _mes_ou_404(conn, ano_mes)
    if not repo.excluir_lancamento(conn, ano_mes, lid):
        raise HTTPException(404, "Lançamento não encontrado")
    events.alterado()
    return Response(status_code=204)


@router.get("/meses/{ano_mes}/resumo", response_model=Resumo)
def resumo(ano_mes: AnoMesPath, conn: Conn):
    _mes_ou_404(conn, ano_mes)
    return repo.resumo(conn, ano_mes)


@router.get("/comparacao", response_model=list[ComparacaoMes])
def comparacao(conn: Conn):
    return repo.comparacao(conn)


def _responder(conn: sqlite3.Connection, ano_mes: str, mensagem: str, pct: float) -> dict:
    _mes_ou_404(conn, ano_mes)
    ant = repo.mes_anterior(conn, ano_mes)
    return chat.responder(
        mensagem,
        repo.listar_lancamentos(conn, ano_mes),
        repo.listar_lancamentos(conn, ant) if ant else None,
        ant,
        pct,
    )


@router.post("/meses/{ano_mes}/chat", response_model=ChatOut)
def conversar(ano_mes: AnoMesPath, corpo: ChatIn, conn: Conn):
    return _responder(conn, ano_mes, corpo.mensagem, corpo.sobra_pct)


@router.post("/meses/{ano_mes}/analise", response_model=ChatOut)
def analisar(ano_mes: AnoMesPath, conn: Conn, corpo: AnaliseIn | None = None):
    pct = corpo.sobra_pct if corpo else 10
    return _responder(conn, ano_mes, "analisar", pct)


@router.get("/backup/status")
def backup_status():
    """Último backup, quantidade e estado da pasta (sem expor caminhos)."""
    return gerente.status()


@router.post("/backup")
def backup_agora():
    nome = gerente.fazer_backup()
    if nome is None:
        raise HTTPException(503, "Backup indisponível: pasta não configurada ou inacessível")
    return {"arquivo": nome, **gerente.status()}
