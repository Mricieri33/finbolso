import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from ajuda import H, SENHA, criar_conta, entrar
from fastapi.testclient import TestClient

from app import auth
from app.db import connect


@pytest.fixture()
def app_(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from app.main import app

    with TestClient(app) as c:
        c.headers.update(H)
        yield c


def _convite(dias: float = 7) -> str:
    conn = connect()
    try:
        return auth.criar_convite(conn, dias)
    finally:
        conn.close()


def _db() -> sqlite3.Connection:
    return connect()


# ---------- senha ----------

def test_senha_nao_fica_em_texto_puro_e_verifica():
    h = auth.hash_senha(SENHA)
    assert SENHA not in h and h.startswith("scrypt$")
    assert auth.verificar_senha(SENHA, h) and not auth.verificar_senha(SENHA + "x", h)
    assert auth.hash_senha(SENHA) != h  # sal aleatório


def test_politica_de_senha():
    assert auth.validar_senha("curta") is not None
    assert auth.validar_senha("aaaaaaaaaaaa") is not None  # simples demais
    assert auth.validar_senha("a@exemplo.com", "a@exemplo.com") is not None
    assert auth.validar_senha(SENHA) is None


# ---------- login / sessão ----------

def test_login_define_cookie_seguro_e_eu_funciona(app_):
    criar_conta()
    r = app_.post("/api/auth/login", json={"email": " A@Exemplo.com ", "senha": SENHA})
    assert r.status_code == 200 and r.json()["email"] == "a@exemplo.com"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert app_.get("/api/auth/eu").json()["email"] == "a@exemplo.com"


def test_erro_de_login_e_igual_para_email_inexistente_e_senha_errada(app_):
    criar_conta()
    a = app_.post("/api/auth/login", json={"email": "a@exemplo.com", "senha": "errada-errada"})
    b = app_.post("/api/auth/login", json={"email": "naoexiste@exemplo.com", "senha": "errada-errada"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_limite_de_tentativas_de_login(app_):
    criar_conta()
    codigos = [app_.post("/api/auth/login", json={"email": "a@exemplo.com", "senha": "errada-errada"}).status_code for _ in range(6)]
    assert codigos == [401] * 5 + [429]
    r = app_.post("/api/auth/login", json={"email": "a@exemplo.com", "senha": SENHA})  # até a senha certa espera
    assert r.status_code == 429 and "retry-after" in r.headers


def _tentar(app_, email, senha, ip):
    return app_.post("/api/auth/login", json={"email": email, "senha": senha},
                     headers={"X-Forwarded-For": ip}).status_code


def test_estranho_nao_trava_a_conta_de_outro(app_):
    criar_conta()
    for i in range(60):  # estouro do limite do atacante, em vários e-mails
        _tentar(app_, "a@exemplo.com" if i < 10 else f"x{i}@exemplo.com", "errada-errada", "100.64.0.9")
    assert _tentar(app_, "a@exemplo.com", SENHA, "100.64.0.9") == 429
    assert _tentar(app_, "a@exemplo.com", SENHA, "100.64.0.1") == 200


def test_ip_inventado_antes_do_proxy_nao_escapa_do_limite(app_):
    criar_conta()
    codigos = [_tentar(app_, "a@exemplo.com", "errada-errada", f"10.0.0.{i}, 100.64.0.9") for i in range(6)]
    assert codigos == [401] * 5 + [429]


def test_tentativas_simultaneas_respeitam_o_limite():
    lim = auth.Limitador(maximo=5, janela_s=60)
    with ThreadPoolExecutor(max_workers=20) as pool:
        esperas = list(pool.map(lim.reservar, ["k"] * 20))
    assert esperas.count(0) == 5


def test_consultar_nao_cria_entrada():
    lim = auth.Limitador(maximo=5, janela_s=60)
    assert lim.restante("nova") == 0
    assert lim._d == {}


def test_sondar_email_no_cadastro_tem_limite_por_visitante(app_):
    criar_conta()
    corpo = {"email": "a@exemplo.com", "senha": SENHA, "convite": _convite()}

    def cadastrar(ip, **extra):
        return app_.post("/api/auth/cadastro", json=corpo | extra, headers={"X-Forwarded-For": ip}).status_code

    assert [cadastrar("100.64.0.9") for _ in range(11)] == [409] * 10 + [429]
    assert cadastrar("100.64.0.1", email="novo@exemplo.com") == 201  # outro visitante não é afetado


def test_dados_exigem_sessao(app_):
    assert app_.get("/api/meses").status_code == 401
    assert app_.get("/api/comparacao").status_code == 401
    assert app_.get("/api/backup/status").status_code == 404  # sem endpoint de backup: só automático e por script
    assert app_.get("/api/auth/eu").status_code == 401


def test_escrita_sem_cabecalho_csrf_e_negada(app_):
    entrar(app_)
    sem = app_.post("/api/meses", json={"ano_mes": "2026-12"}, headers={"X-Finbolso": ""})
    assert sem.status_code == 403
    assert app_.post("/api/meses", json={"ano_mes": "2026-12"}).status_code == 201


def test_logout_invalida_a_sessao(app_):
    entrar(app_)
    token = app_.cookies.get(auth.COOKIE)
    assert app_.post("/api/auth/logout").status_code == 204
    app_.cookies.set(auth.COOKIE, token)  # reaproveitar o cookie antigo não funciona mais
    assert app_.get("/api/meses").status_code == 401


def test_sessao_expirada(app_):
    entrar(app_)
    conn = _db()
    conn.execute("UPDATE sessoes SET expira_em = '2000-01-01T00:00:00+00:00'")
    conn.commit()
    conn.close()
    assert app_.get("/api/meses").status_code == 401


def test_so_o_hash_da_sessao_vai_ao_banco(app_):
    entrar(app_)
    token = app_.cookies.get(auth.COOKIE)
    conn = _db()
    guardado = [r[0] for r in conn.execute("SELECT token_hash FROM sessoes")]
    conn.close()
    assert token not in guardado and len(guardado) == 1 and len(guardado[0]) == 64


def test_redefinir_senha_derruba_as_sessoes(app_):
    entrar(app_)
    conn = _db()
    uid = conn.execute("SELECT id FROM usuarios").fetchone()[0]
    auth.definir_senha(conn, uid, "outra-senha-forte-9")
    conn.close()
    assert app_.get("/api/meses").status_code == 401
    assert app_.post("/api/auth/login", json={"email": "a@exemplo.com", "senha": SENHA}).status_code == 401
    assert app_.post("/api/auth/login", json={"email": "a@exemplo.com", "senha": "outra-senha-forte-9"}).status_code == 200


# ---------- convites ----------

def test_cadastro_com_convite_de_uso_unico(app_):
    codigo = _convite()
    r = app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "nova@exemplo.com", "senha": SENHA})
    assert r.status_code == 201 and app_.get("/api/auth/eu").json()["email"] == "nova@exemplo.com"
    app_.cookies.clear()
    r2 = app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "outra@exemplo.com", "senha": SENHA})
    assert r2.status_code == 400 and r2.json()["detail"] == "Convite inválido ou expirado"


def test_convite_invalido_e_expirado(app_):
    assert app_.post("/api/auth/cadastro", json={"convite": "codigo-que-nao-existe", "email": "x@exemplo.com", "senha": SENHA}).status_code == 400
    expirado = _convite(dias=-1)
    assert app_.post("/api/auth/cadastro", json={"convite": expirado, "email": "x@exemplo.com", "senha": SENHA}).status_code == 400


def test_convite_so_guarda_hash(app_):
    codigo = _convite()
    conn = _db()
    guardado = conn.execute("SELECT codigo_hash FROM convites").fetchone()[0]
    conn.close()
    assert codigo not in guardado and len(guardado) == 64


def test_senha_fraca_nao_queima_o_convite(app_):
    codigo = _convite()
    assert app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "n@exemplo.com", "senha": "curta"}).status_code == 422
    assert app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "n@exemplo.com", "senha": SENHA}).status_code == 201


def test_email_repetido_nao_queima_o_convite(app_):
    criar_conta("a@exemplo.com")
    codigo = _convite()
    r = app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "A@exemplo.com", "senha": SENHA})
    assert r.status_code == 409
    r = app_.post("/api/auth/cadastro", json={"convite": codigo, "email": "b@exemplo.com", "senha": SENHA})
    assert r.status_code == 201  # o convite continuava válido


# ---------- isolamento entre contas ----------

def test_cada_conta_so_ve_os_proprios_dados(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from app.main import app

    with TestClient(app) as a, TestClient(app) as b:
        entrar(a, "a@exemplo.com")
        entrar(b, "b@exemplo.com")
        assert a.post("/api/meses", json={"ano_mes": "2026-12"}).status_code == 201
        lid = a.post("/api/meses/2026-12/lancamentos",
                     json={"categoria": "Segredo da A", "saida_centavos": 999, "chave_cliente": "chave-compartilhada-1"}).json()["id"]

        assert b.get("/api/meses").json() == []
        assert b.get("/api/meses/2026-12").status_code == 404
        assert b.get("/api/comparacao").json() == []
        assert b.put(f"/api/meses/2026-12/lancamentos/{lid}",
                     json={"categoria": "Invadido", "saida_centavos": 1}).status_code == 404
        assert b.delete(f"/api/meses/2026-12/lancamentos/{lid}").status_code == 404
        assert b.post("/api/meses/2026-12/chat", json={"mensagem": "sobra"}).status_code == 404

        # a B tem o mesmo mês e a mesma chave de idempotência: linhas independentes
        assert b.post("/api/meses", json={"ano_mes": "2026-12"}).status_code == 201
        rb = b.post("/api/meses/2026-12/lancamentos",
                    json={"categoria": "Da B", "saida_centavos": 5, "chave_cliente": "chave-compartilhada-1"})
        assert rb.status_code == 201 and rb.json()["id"] != lid and rb.json()["categoria"] == "Da B"

        assert a.get("/api/meses/2026-12/lancamentos").json()[0]["categoria"] == "Segredo da A"
        assert a.get("/api/meses/2026-12/resumo").json()["total_saidas"] == 999


def test_copia_do_mes_nao_mistura_contas(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from app.main import app

    with TestClient(app) as a, TestClient(app) as b:
        entrar(a, "a@exemplo.com")
        entrar(b, "b@exemplo.com")
        a.post("/api/meses", json={"ano_mes": "2026-11"})
        a.post("/api/meses/2026-11/lancamentos", json={"categoria": "So da A", "saida_centavos": 100})
        b.post("/api/meses", json={"ano_mes": "2026-10"})
        b.post("/api/meses/2026-10/lancamentos", json={"categoria": "So da B", "saida_centavos": 200})
        dez_b = b.post("/api/meses", json={"ano_mes": "2026-12"}).json()
        assert dez_b["copiado_de"] == "2026-10"  # copia do mês da própria B, não do novembro da A
        assert [l["categoria"] for l in b.get("/api/meses/2026-12/lancamentos").json()] == ["So da B"]


def test_primeira_conta_herda_dados_sem_dono(tmp_path, monkeypatch):
    caminho = tmp_path / "v1.db"
    con = sqlite3.connect(caminho)
    con.executescript(
        """CREATE TABLE meses (ano_mes TEXT PRIMARY KEY, criado_em TEXT NOT NULL DEFAULT (datetime('now')), copiado_de TEXT);
           CREATE TABLE lancamentos (id INTEGER PRIMARY KEY AUTOINCREMENT, ano_mes TEXT NOT NULL, categoria TEXT NOT NULL,
             saida_centavos INTEGER NOT NULL DEFAULT 0, entrada_centavos INTEGER NOT NULL DEFAULT 0,
             ordem INTEGER NOT NULL DEFAULT 0, chave_cliente TEXT);
           INSERT INTO meses (ano_mes) VALUES ('2026-10');
           INSERT INTO lancamentos (ano_mes, categoria, saida_centavos) VALUES ('2026-10', 'Antigo', 777);
           PRAGMA user_version = 1;"""
    )
    con.commit()
    con.close()
    monkeypatch.setenv("DB_PATH", str(caminho))
    from app.main import app

    with TestClient(app) as primeira, TestClient(app) as segunda:
        entrar(primeira, "dona@exemplo.com")
        entrar(segunda, "outra@exemplo.com")
        assert primeira.get("/api/meses/2026-10/lancamentos").json()[0]["saida_centavos"] == 777
        assert segunda.get("/api/meses").json() == []  # a segunda conta não herda nada
