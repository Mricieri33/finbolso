import pytest
from ajuda import entrar
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        yield c


DEZ = [
    ("Moradia", 150000, 0),
    ("Mercado", 80000, 0),
    ("Transporte", 30000, 0),
    ("Lazer", 20000, 0),
    ("Salário", 0, 400000),
]


def _dezembro(c):
    assert c.post("/api/meses", json={"ano_mes": "2026-12"}).status_code == 201
    for cat, s, e in DEZ:
        r = c.post("/api/meses/2026-12/lancamentos",
                   json={"categoria": cat, "saida_centavos": s, "entrada_centavos": e})
        assert r.status_code == 201


def test_resumo_bate_com_soma_manual(client):
    _dezembro(client)
    r = client.get("/api/meses/2026-12/resumo").json()
    assert r == {"total_saidas": 280000, "total_entradas": 400000, "diferenca": 120000}


def test_novo_mes_copia_e_e_independente(client):
    _dezembro(client)
    jan = client.post("/api/meses", json={"ano_mes": "2027-01"}).json()
    assert jan["copiado_de"] == "2026-12"
    lj = client.get("/api/meses/2027-01/lancamentos").json()
    assert [(l["categoria"], l["saida_centavos"], l["entrada_centavos"]) for l in lj] == DEZ
    client.put(f"/api/meses/2027-01/lancamentos/{lj[0]['id']}",
               json={"categoria": "Moradia", "saida_centavos": 1, "entrada_centavos": 0})
    client.delete(f"/api/meses/2027-01/lancamentos/{lj[1]['id']}")
    dez = client.get("/api/meses/2026-12/lancamentos").json()
    assert len(dez) == 5 and dez[0]["saida_centavos"] == 150000


def test_primeiro_mes_vazio_e_duplicado_409(client):
    _dezembro(client)
    assert client.get("/api/meses/2026-12").json()["copiado_de"] is None
    assert client.post("/api/meses", json={"ano_mes": "2026-12"}).status_code == 409


def test_validacao(client):
    _dezembro(client)
    assert client.post("/api/meses", json={"ano_mes": "2026-13"}).status_code == 422
    assert client.get("/api/meses/abc").status_code == 422
    assert client.get("/api/meses/2030-01").status_code == 404
    url = "/api/meses/2026-12/lancamentos"
    assert client.post(url, json={"categoria": "  ", "saida_centavos": 1}).status_code == 422
    assert client.post(url, json={"categoria": "X", "saida_centavos": -1}).status_code == 422
    assert client.delete(f"{url}/9999").status_code == 404


def test_analise(client):
    _dezembro(client)
    r = client.post("/api/meses/2026-12/analise").json()
    d = r["dados"]
    assert d["diferenca"] == 120000
    assert d["maior_categoria"] == {"categoria": "Moradia", "centavos": 150000, "pct": 53.6}
    assert d["corte"]["corte_necessario_centavos"] == 0
    assert "sobra de R$ 1.200,00" in r["resposta"]
    assert "Moradia" in r["resposta"]


def test_corte_para_sobra_de_30pct(client):
    _dezembro(client)
    # alvo 30% de 4.000 = 1.200; hoje sobra 1.200 -> não precisa. Com 40%: alvo 1.600, corta 400.
    r = client.post("/api/meses/2026-12/chat", json={"mensagem": "onde cortar? quero 40%"}).json()
    c = r["dados"]["corte"]
    assert c["corte_necessario_centavos"] == 40000
    assert c["sugestoes"] == [{"categoria": "Moradia", "cortar_centavos": 40000}]
    assert "R$ 400,00 em Moradia" in r["resposta"]


def test_comparar_com_mes_anterior(client):
    _dezembro(client)
    client.post("/api/meses", json={"ano_mes": "2027-01"})
    lj = client.get("/api/meses/2027-01/lancamentos").json()
    mercado = next(l for l in lj if l["categoria"] == "Mercado")
    client.put(f"/api/meses/2027-01/lancamentos/{mercado['id']}",
               json={"categoria": "Mercado", "saida_centavos": 100000, "entrada_centavos": 0})
    r = client.post("/api/meses/2027-01/chat", json={"mensagem": "comparar"}).json()
    top = r["dados"]["comparacao"]["categorias"][0]
    assert top["categoria"] == "Mercado" and top["variacao_centavos"] == 20000
    assert top["variacao_pct"] == 25.0
    assert "Mercado" in r["resposta"]


def test_chat_desconhecido_lista_perguntas(client):
    _dezembro(client)
    r = client.post("/api/meses/2026-12/chat", json={"mensagem": "qual a capital da França"}).json()
    assert r["intencao"] == "desconhecida" and "onde cortar" in r["resposta"]


def test_comparacao_mensal(client):
    _dezembro(client)
    client.post("/api/meses", json={"ano_mes": "2027-01"})
    comp = client.get("/api/comparacao").json()
    assert [m["ano_mes"] for m in comp] == ["2026-12", "2027-01"]
    assert comp[0]["saldo"] == 120000


def test_persistencia_apos_reiniciar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "p.db"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        _dezembro(c)
    with TestClient(app) as c:  # novo ciclo de vida = "reinício"
        entrar(c)
        assert len(c.get("/api/meses/2026-12/lancamentos").json()) == 5


def test_criar_lancamento_idempotente_com_chave(client):
    client.post("/api/meses", json={"ano_mes": "2026-12"})
    corpo = {"categoria": "Mercado", "saida_centavos": 5000, "chave_cliente": "chave-abc-12345"}
    a = client.post("/api/meses/2026-12/lancamentos", json=corpo).json()
    b = client.post("/api/meses/2026-12/lancamentos", json=corpo).json()  # reenvio (resposta perdida)
    assert a["id"] == b["id"]
    assert len(client.get("/api/meses/2026-12/lancamentos").json()) == 1
    assert client.post("/api/meses/2026-12/lancamentos", json={**corpo, "chave_cliente": "curta"}).status_code == 422


def test_migracao_adiciona_coluna_em_banco_antigo(tmp_path, monkeypatch):
    import sqlite3

    caminho = tmp_path / "antigo.db"
    con = sqlite3.connect(caminho)
    con.executescript(
        """CREATE TABLE meses (ano_mes TEXT PRIMARY KEY, criado_em TEXT NOT NULL DEFAULT (datetime('now')), copiado_de TEXT);
           CREATE TABLE lancamentos (id INTEGER PRIMARY KEY AUTOINCREMENT, ano_mes TEXT NOT NULL, categoria TEXT NOT NULL,
             saida_centavos INTEGER NOT NULL DEFAULT 0, entrada_centavos INTEGER NOT NULL DEFAULT 0, ordem INTEGER NOT NULL DEFAULT 0);
           INSERT INTO meses (ano_mes) VALUES ('2026-10');
           INSERT INTO lancamentos (ano_mes, categoria, saida_centavos) VALUES ('2026-10', 'Velho', 123);"""
    )
    con.commit()
    con.close()
    monkeypatch.setenv("DB_PATH", str(caminho))
    from app.main import app

    with TestClient(app) as c:  # sobe e migra sem perder dados
        assert caminho.with_name("antigo.db.pre-v2.bak").exists()  # cópia de segurança antes de migrar
        entrar(c)  # a primeira conta herda os dados antigos (sem dono)
        assert c.get("/api/meses/2026-10/lancamentos").json()[0]["categoria"] == "Velho"
        r = c.post("/api/meses/2026-10/lancamentos", json={"categoria": "Novo", "chave_cliente": "chave-xyz-98765"})
        assert r.status_code == 201


def test_requisicoes_em_paralelo_nao_geram_500(client):
    """Regressão: a conexão SQLite era criada e fechada em threads diferentes do pool (500 intermitente)."""
    from concurrent.futures import ThreadPoolExecutor

    _dezembro(client)

    def chamar(i):
        return client.get("/api/meses/2026-12" if i % 2 else "/api/meses").status_code

    with ThreadPoolExecutor(max_workers=24) as pool:
        codigos = list(pool.map(chamar, range(600)))
    assert set(codigos) == {200}, {c: codigos.count(c) for c in set(codigos)}
