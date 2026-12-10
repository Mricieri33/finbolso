"""Endpoints REST sob /api."""
import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response

from . import auth, chat, events, ia, repo
from .agente import Ferramentas
from .auth import UsuarioAtual, exigir_cabecalho, usuario_atual
from .config import get_settings
from .db import get_conn
from .models import (
    ANO_MES_RE, AnaliseIn, CadastroIn, ChatIn, ChatOut, ComparacaoMes, Lancamento, LancamentoCriar,
    LancamentoIn, LoginIn, Mes, MesDetalhe, MesIn, OrdemIn, Excluido, Resumo, UsuarioOut,
)

# Rotas de dados: exigem login e o cabeçalho anti-CSRF nas escritas.
router = APIRouter(prefix="/api", dependencies=[Depends(exigir_cabecalho), Depends(usuario_atual)])
# Rotas de conta (login, cadastro...): só o cabeçalho anti-CSRF.
log = logging.getLogger("finbolso")

router_auth = APIRouter(prefix="/api/auth", dependencies=[Depends(exigir_cabecalho)])

Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
AnoMesPath = Annotated[str, Path(pattern=ANO_MES_RE, description="AAAA-MM")]

ERRO_LOGIN = "E-mail ou senha incorretos"


# ===================== conta =====================

def _abrir_sessao(resp: Response, request: Request, conn: sqlite3.Connection, uid: int) -> None:
    token = auth.criar_sessao(conn, uid)
    resp.set_cookie(
        auth.COOKIE, token, max_age=get_settings().sessao_dias * 86400, path="/",
        httponly=True, samesite="strict", secure=auth.cookie_seguro(request),
    )


def _bloqueio(segundos: int) -> HTTPException:
    return HTTPException(429, f"Muitas tentativas. Tente de novo em {segundos} s", headers={"Retry-After": str(segundos)})


@router_auth.post("/login", response_model=UsuarioOut)
def login(corpo: LoginIn, request: Request, resp: Response, conn: Conn):
    visitante = auth.endereco_visitante(request)
    chave = f"{visitante}|{corpo.email}"
    # a tentativa é contada ANTES de conferir a senha
    if espera := auth.limite_login_visitante.reservar(visitante):
        raise _bloqueio(espera)
    if espera := auth.limite_login.reservar(chave):
        auth.limite_login_visitante.devolver(visitante)
        raise _bloqueio(espera)
    uid = auth.autenticar(conn, corpo.email, corpo.senha)
    if uid is None:
        raise HTTPException(401, ERRO_LOGIN)
    auth.limite_login.zerar(chave)
    auth.limite_login_visitante.devolver(visitante)
    _abrir_sessao(resp, request, conn, uid)
    return {"id": uid, "email": corpo.email}


@router_auth.post("/cadastro", response_model=UsuarioOut, status_code=201)
def cadastro(corpo: CadastroIn, request: Request, resp: Response, conn: Conn):
    if msg := auth.validar_senha(corpo.senha, corpo.email):
        raise HTTPException(422, msg)
    visitante = auth.endereco_visitante(request)
    # conta convite inválido E e-mail repetido, senão um convite válido serve para sondar e-mails
    if espera := auth.limite_cadastro.reservar(visitante):
        raise _bloqueio(espera)
    try:
        uid = auth.cadastrar_com_convite(conn, corpo.convite, corpo.email, corpo.senha)
    except auth.EmailJaCadastrado:
        raise HTTPException(409, "Não foi possível concluir o cadastro")
    if uid is None:
        raise HTTPException(400, "Convite inválido ou expirado")
    auth.limite_cadastro.devolver(visitante)
    _abrir_sessao(resp, request, conn, uid)
    return {"id": uid, "email": corpo.email}


@router_auth.post("/logout", status_code=204)
def logout(request: Request, conn: Conn):
    token = request.cookies.get(auth.COOKIE)
    if token:
        auth.encerrar_sessao(conn, token)
    resp = Response(status_code=204)
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@router_auth.get("/eu", response_model=UsuarioOut)
def eu(conn: Conn, usuario: Annotated[dict, Depends(usuario_atual)]):
    return usuario


# ===================== dados =====================

def _mes_ou_404(conn: sqlite3.Connection, uid: int, ano_mes: str) -> dict:
    mes = repo.obter_mes(conn, uid, ano_mes)
    if not mes:
        raise HTTPException(404, f"Mês {ano_mes} não existe")
    return mes


@router.get("/meses", response_model=list[Mes])
def listar_meses(conn: Conn, u: UsuarioAtual):
    return repo.listar_meses(conn, u["id"])


@router.post("/meses", response_model=Mes, status_code=201)
def criar_mes(corpo: MesIn, conn: Conn, u: UsuarioAtual):
    try:
        mes = repo.criar_mes(conn, u["id"], corpo.ano_mes)
    except repo.MesJaExiste:
        raise HTTPException(409, f"Mês {corpo.ano_mes} já existe")
    events.alterado()
    return mes


@router.get("/meses-excluidos", response_model=list[str])
def meses_excluidos(conn: Conn, u: UsuarioAtual):
    return repo.meses_excluidos(conn, u["id"])


@router.delete("/meses/{ano_mes}", status_code=204)
def excluir_mes(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    repo.excluir_mes(conn, u["id"], ano_mes)
    events.alterado()
    return Response(status_code=204)


@router.get("/meses/{ano_mes}", response_model=MesDetalhe)
def obter_mes(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual):
    mes = _mes_ou_404(conn, u["id"], ano_mes)
    return {**mes, "lancamentos": repo.listar_lancamentos(conn, u["id"], ano_mes),
            "resumo": repo.resumo(conn, u["id"], ano_mes)}


@router.put("/meses/{ano_mes}", response_model=Mes)
def renomear_mes(ano_mes: AnoMesPath, corpo: MesIn, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    try:
        mes = repo.renomear_mes(conn, u["id"], ano_mes, corpo.ano_mes)
    except repo.MesJaExiste:
        raise HTTPException(409, f"Mês {corpo.ano_mes} já existe")
    events.alterado()
    return mes


@router.get("/meses/{ano_mes}/lancamentos", response_model=list[Lancamento])
def listar_lancamentos(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    return repo.listar_lancamentos(conn, u["id"], ano_mes)


@router.post("/meses/{ano_mes}/lancamentos", response_model=Lancamento, status_code=201)
def criar_lancamento(ano_mes: AnoMesPath, corpo: LancamentoCriar, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    dados = corpo.model_dump(exclude={"chave_cliente"})
    novo = repo.criar_lancamento(conn, u["id"], ano_mes, dados, corpo.chave_cliente)
    events.alterado()
    return novo


@router.put("/meses/{ano_mes}/lancamentos/{lid}", response_model=Lancamento)
def atualizar_lancamento(ano_mes: AnoMesPath, lid: int, corpo: LancamentoIn, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    atual = repo.atualizar_lancamento(conn, u["id"], ano_mes, lid, corpo.model_dump())
    if not atual:
        raise HTTPException(404, "Lançamento não encontrado")
    events.alterado()
    return atual


@router.put("/meses/{ano_mes}/ordem", status_code=204)
def reordenar_lancamentos(ano_mes: AnoMesPath, corpo: OrdemIn, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    if not repo.reordenar_lancamentos(conn, u["id"], ano_mes, corpo.ids):
        raise HTTPException(409, "As linhas mudaram. Recarregue o mês e tente de novo.")
    events.alterado()
    return Response(status_code=204)


@router.delete("/meses/{ano_mes}/lancamentos/{lid}", status_code=204)
def excluir_lancamento(ano_mes: AnoMesPath, lid: int, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    if not repo.excluir_lancamento(conn, u["id"], ano_mes, lid):
        raise HTTPException(404, "Lançamento não encontrado")
    events.alterado()
    return Response(status_code=204)


@router.get("/meses/{ano_mes}/excluidos", response_model=list[Excluido])
def listar_excluidos(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    return repo.listar_excluidos(conn, u["id"], ano_mes)


@router.post("/meses/{ano_mes}/excluidos/{eid}/restaurar", response_model=Lancamento)
def restaurar_excluido(ano_mes: AnoMesPath, eid: int, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    linha = repo.restaurar_excluido(conn, u["id"], ano_mes, eid)
    if not linha:
        raise HTTPException(404, "Essa linha já foi restaurada")
    events.alterado()
    return linha


@router.get("/meses/{ano_mes}/resumo", response_model=Resumo)
def resumo(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual):
    _mes_ou_404(conn, u["id"], ano_mes)
    return repo.resumo(conn, u["id"], ano_mes)


@router.get("/comparacao", response_model=list[ComparacaoMes])
def comparacao(conn: Conn, u: UsuarioAtual):
    return repo.comparacao(conn, u["id"])


def _responder(conn: sqlite3.Connection, uid: int, ano_mes: str, mensagem: str, pct: float) -> dict:
    _mes_ou_404(conn, uid, ano_mes)
    ant = repo.mes_anterior(conn, uid, ano_mes)
    lancs = repo.listar_lancamentos(conn, uid, ano_mes)
    resp = chat.responder(mensagem, lancs, repo.listar_lancamentos(conn, uid, ant) if ant else None, ant, pct)
    resp["fonte"] = "regras"
    # Atalhos ficam nas regras; o que a pessoa digita vai para o agente (regras de reserva se falhar).
    if not chat.eh_atalho(mensagem) and lancs and ia.disponivel():
        try:
            contexto = {
                "mes": ano_mes,
                "categorias_saida_centavos": dict(chat.agrupar_saidas(lancs)),
                "analise": chat.analisar(lancs, None, None, pct),
            }
            if ant:
                contexto["mes_anterior"] = ant
                contexto["categorias_saida_mes_anterior_centavos"] = dict(
                    chat.agrupar_saidas(repo.listar_lancamentos(conn, uid, ant)))
            texto = ia.perguntar(uid, mensagem, contexto, Ferramentas(conn, uid))
            return {"resposta": texto, "intencao": "ia", "dados": {}, "fonte": "ia", "aviso": None}
        except ia.IaIndisponivel as e:
            log.warning("ia indisponivel: %s", e)
            if resp["intencao"] == "desconhecida":  # as regras não têm o que dizer
                resp["resposta"] = "Não consegui responder agora. Tente de novo em instantes ou use um dos atalhos."
                resp["aviso"] = "IA indisponível agora."
            else:
                resp["aviso"] = "IA indisponível agora; respondi pelas regras."
    return resp


@router.post("/meses/{ano_mes}/chat", response_model=ChatOut)
def conversar(ano_mes: AnoMesPath, corpo: ChatIn, conn: Conn, u: UsuarioAtual):
    return _responder(conn, u["id"], ano_mes, corpo.mensagem, corpo.sobra_pct)


@router.post("/meses/{ano_mes}/analise", response_model=ChatOut)
def analisar(ano_mes: AnoMesPath, conn: Conn, u: UsuarioAtual, corpo: AnaliseIn | None = None):
    pct = corpo.sobra_pct if corpo else 10
    return _responder(conn, u["id"], ano_mes, "analisar", pct)
