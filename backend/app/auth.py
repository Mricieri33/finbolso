"""Contas, convites e sessões.

- Senha: scrypt (biblioteca padrão), salt aleatório, comparação em tempo constante.
- Sessão e convite: só o HASH (sha256) vai ao banco; o valor em claro existe só no cookie / no papel.
- Nunca registrar e-mail, senha, token ou código em log.
"""
import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from .config import get_settings
from .db import get_conn

COOKIE = "finbolso_sessao"
CABECALHO_CSRF = "x-finbolso"
SENHA_MIN = 10
SENHA_MAX = 128

_N, _R, _P = 2**15, 8, 1
_MAXMEM = 128 * 1024 * 1024


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def em(dias: float = 0, segundos: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=dias, seconds=segundos)).isoformat(timespec="seconds")


def _sha(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


# ---------- senha ----------

def hash_senha(senha: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=32, maxmem=_MAXMEM)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_N}${_R}${_P}${b64(sal)}${b64(h)}"


def verificar_senha(senha: str, armazenado: str) -> bool:
    try:
        alg, n, r, p, sal, esperado = armazenado.split("$")
        if alg != "scrypt":
            return False
        h = hashlib.scrypt(senha.encode(), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p),
                           dklen=32, maxmem=_MAXMEM)
        return hmac.compare_digest(h, base64.b64decode(esperado))
    except (ValueError, TypeError):
        return False


_HASH_FALSO = hash_senha("senha-falsa-para-igualar-o-tempo")  # login com e-mail inexistente custa o mesmo


def validar_senha(senha: str, email: str = "") -> str | None:
    """Devolve a mensagem de erro, ou None se a senha serve."""
    if len(senha) < SENHA_MIN:
        return f"A senha precisa ter pelo menos {SENHA_MIN} caracteres"
    if len(senha) > SENHA_MAX:
        return f"A senha pode ter no máximo {SENHA_MAX} caracteres"
    if email and senha.lower() == email.lower():
        return "A senha não pode ser igual ao e-mail"
    if len(set(senha)) < 4:
        return "A senha é simples demais"
    return None


# ---------- usuários ----------

class EmailJaCadastrado(Exception):
    pass


def criar_usuario(conn: sqlite3.Connection, email: str, senha: str) -> int:
    """Cria a conta. A primeira conta herda os dados antigos (sem dono)."""
    primeiro = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
    try:
        cur = conn.execute(
            "INSERT INTO usuarios (email, senha_hash, criado_em) VALUES (?, ?, ?)",
            (email, hash_senha(senha), agora()),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        raise EmailJaCadastrado(email) from None
    uid = cur.lastrowid
    if primeiro:  # meses antes pai dos lançamentos, depois os filhos
        conn.execute("UPDATE meses SET usuario_id = ? WHERE usuario_id IS NULL", (uid,))
        conn.execute("UPDATE lancamentos SET usuario_id = ? WHERE usuario_id IS NULL", (uid,))
    conn.commit()
    return uid


def definir_senha(conn: sqlite3.Connection, uid: int, senha: str) -> None:
    conn.execute("UPDATE usuarios SET senha_hash = ? WHERE id = ?", (hash_senha(senha), uid))
    conn.execute("DELETE FROM sessoes WHERE usuario_id = ?", (uid,))  # derruba todos os logins
    conn.commit()


def autenticar(conn: sqlite3.Connection, email: str, senha: str) -> int | None:
    row = conn.execute("SELECT id, senha_hash, ativo FROM usuarios WHERE email = ?", (email,)).fetchone()
    ok = verificar_senha(senha, row["senha_hash"] if row else _HASH_FALSO)
    return row["id"] if (row and ok and row["ativo"]) else None


# ---------- convites ----------

def criar_convite(conn: sqlite3.Connection, dias: float = 7) -> str:
    """Gera um código de uso único. O código em claro só é devolvido aqui; o banco guarda o hash."""
    codigo = secrets.token_urlsafe(12)
    conn.execute(
        "INSERT INTO convites (codigo_hash, criado_em, expira_em) VALUES (?, ?, ?)",
        (_sha(codigo), agora(), em(dias=dias)),
    )
    conn.commit()
    return codigo


def cadastrar_com_convite(conn: sqlite3.Connection, codigo: str, email: str, senha: str) -> int | None:
    """Consome o convite e cria a conta de forma atômica. None se o convite não vale."""
    cur = conn.execute(
        "UPDATE convites SET usado_em = ? WHERE codigo_hash = ? AND usado_em IS NULL AND expira_em > ?",
        (agora(), _sha(codigo.strip()), agora()),
    )
    if cur.rowcount != 1:
        conn.rollback()
        return None
    try:
        uid = criar_usuario(conn, email, senha)  # em caso de e-mail repetido faz rollback (convite volta)
    except EmailJaCadastrado:
        conn.rollback()
        raise
    conn.execute("UPDATE convites SET usado_por = ? WHERE codigo_hash = ?", (uid, _sha(codigo.strip())))
    conn.commit()
    return uid


# ---------- sessões ----------

def criar_sessao(conn: sqlite3.Connection, uid: int) -> str:
    token = secrets.token_urlsafe(32)
    dias = get_settings().sessao_dias
    conn.execute("DELETE FROM sessoes WHERE expira_em < ?", (agora(),))
    conn.execute(
        "INSERT INTO sessoes (token_hash, usuario_id, criado_em, expira_em, ultimo_uso) VALUES (?, ?, ?, ?, ?)",
        (_sha(token), uid, agora(), em(dias=dias), agora()),
    )
    conn.commit()
    return token


def encerrar_sessao(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessoes WHERE token_hash = ?", (_sha(token),))
    conn.commit()


def sessao_valida(conn: sqlite3.Connection, token: str) -> dict | None:
    row = conn.execute(
        """SELECT u.id, u.email, s.ultimo_uso FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id
           WHERE s.token_hash = ? AND s.expira_em > ? AND u.ativo = 1""",
        (_sha(token), agora()),
    ).fetchone()
    if not row:
        return None
    if row["ultimo_uso"][:10] != agora()[:10]:  # renova a validade uma vez por dia de uso
        conn.execute(
            "UPDATE sessoes SET ultimo_uso = ?, expira_em = ? WHERE token_hash = ?",
            (agora(), em(dias=get_settings().sessao_dias), _sha(token)),
        )
        conn.commit()
    return {"id": row["id"], "email": row["email"]}


# ---------- limite de tentativas (memória do processo) ----------

class Limitador:
    def __init__(self, maximo: int, janela_s: int) -> None:
        self.maximo, self.janela = maximo, janela_s
        self._d: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _limpar(self, chave: str) -> deque[float]:
        """Descarta tentativas vencidas. Consultar uma chave nova não cria entrada."""
        q = self._d.get(chave, deque())
        while q and q[0] < time.monotonic() - self.janela:
            q.popleft()
        if not q:
            self._d.pop(chave, None)
        return q

    def _espera(self, q: deque[float]) -> int:
        if len(q) < self.maximo:
            return 0
        return max(1, int(q[0] + self.janela - time.monotonic()))

    def _anotar(self, chave: str) -> None:
        self._limpar(chave)
        self._d.setdefault(chave, deque()).append(time.monotonic())

    def restante(self, chave: str) -> int:
        """Segundos até poder tentar de novo; 0 se liberado."""
        with self._lock:
            return self._espera(self._limpar(chave))

    def reservar(self, chave: str) -> int:
        """Confere e conta a tentativa num passo só, para pedidos simultâneos não passarem juntos.
        Devolve 0 se reservou, ou os segundos de espera."""
        with self._lock:
            if espera := self._espera(self._limpar(chave)):
                return espera
            self._anotar(chave)
            return 0

    def devolver(self, chave: str) -> None:
        """Desfaz uma reserva (a tentativa não foi uma falha)."""
        with self._lock:
            if q := self._d.get(chave):
                q.pop()
                if not q:
                    del self._d[chave]

    def zerar(self, chave: str) -> None:
        with self._lock:
            self._d.pop(chave, None)


# Nenhum limite de login é só por e-mail ou global: um estranho não consegue travar a conta de outro.
limite_login = Limitador(maximo=5, janela_s=15 * 60)  # por visitante + e-mail
limite_login_visitante = Limitador(maximo=50, janela_s=15 * 60)  # por visitante, somando todos os e-mails
limite_cadastro = Limitador(maximo=10, janela_s=15 * 60)  # por visitante


def zerar_limites() -> None:
    for lim in (limite_login, limite_login_visitante, limite_cadastro):
        lim._d.clear()


# ---------- dependências FastAPI ----------

def exigir_cabecalho(request: Request) -> None:
    """CSRF: escritas precisam do cabeçalho X-Finbolso. Ele força preflight de CORS, e o CORS só
    libera o Vite em dev; junto de SameSite=Strict, outro site não consegue escrever."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(CABECALHO_CSRF) != "1":
        raise HTTPException(403, "Cabeçalho de segurança ausente")


def usuario_atual(request: Request, conn: Annotated[sqlite3.Connection, Depends(get_conn)]) -> dict:
    token = request.cookies.get(COOKIE)
    usuario = sessao_valida(conn, token) if token else None
    if not usuario:
        raise HTTPException(401, "Sessão ausente ou expirada")
    return usuario


UsuarioAtual = Annotated[dict, Depends(usuario_atual)]


def endereco_visitante(request: Request) -> str:
    """Atrás do tailscale serve todo pedido chega do mesmo IP; o proxy informa o real em X-Forwarded-For.
    Vale o último item, que é o acrescentado pelo proxy (os anteriores o visitante pode inventar)."""
    ultimo = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return ultimo or (request.client.host if request.client else "")


def cookie_seguro(request: Request) -> bool:
    """Atrás do tailscale serve o Uvicorn vê http; o proxy informa o esquema original."""
    return (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"
