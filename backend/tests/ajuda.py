"""Ajudantes de teste: cria conta e entra (a API exige login e o cabeçalho anti-CSRF)."""
from app import auth
from app.db import connect

H = {"X-Finbolso": "1"}
SENHA = "senha-bem-segura-123"


def criar_conta(email: str = "a@exemplo.com", senha: str = SENHA) -> int:
    conn = connect()
    try:
        try:
            return auth.criar_usuario(conn, email, senha)
        except auth.EmailJaCadastrado:
            return conn.execute("SELECT id FROM usuarios WHERE email = ?", (email,)).fetchone()["id"]
    finally:
        conn.close()


def entrar(c, email: str = "a@exemplo.com", senha: str = SENHA):
    c.headers.update(H)
    criar_conta(email, senha)
    r = c.post("/api/auth/login", json={"email": email, "senha": senha})
    assert r.status_code == 200, r.text
    return r.json()
