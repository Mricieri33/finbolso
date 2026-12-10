from ajuda import entrar
from fastapi.testclient import TestClient

URL = "/api/meses/2026-12/lancamentos"


def test_itens_da_calculadora_ficam_salvos(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-12"})
        linha = c.post(URL, json={"categoria": "Mercado", "saida_centavos": 3000, "saida_itens": [1000, 2000]}).json()
        assert (linha["saida_itens"], linha["entrada_itens"]) == ([1000, 2000], [])

        # editar sem mandar os itens mantém o histórico; mandar lista nova substitui
        url = f"{URL}/{linha['id']}"
        assert c.put(url, json={"categoria": "Feira", "saida_centavos": 3000}).json()["saida_itens"] == [1000, 2000]
        r = c.put(url, json={"categoria": "Feira", "saida_centavos": 2000, "saida_itens": [2000]})
        assert r.json()["saida_itens"] == [2000]

        c.post("/api/meses", json={"ano_mes": "2027-01"})
        assert c.get("/api/meses/2027-01/lancamentos").json()[0]["saida_itens"] == [2000]
        assert c.put(url, json={"categoria": "Feira", "saida_itens": [-1]}).status_code == 422
