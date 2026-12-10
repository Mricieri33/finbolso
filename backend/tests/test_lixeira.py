from ajuda import entrar
from fastapi.testclient import TestClient

URL = "/api/meses/2026-12/lancamentos"
LIXO = "/api/meses/2026-12/excluidos"


def test_excluir_e_restaurar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    from app.main import app

    with TestClient(app) as c, TestClient(app) as outra:
        entrar(c)
        c.post("/api/meses", json={"ano_mes": "2026-12"})
        a = c.post(URL, json={"categoria": "A", "saida_centavos": 300, "saida_itens": [100, 200]}).json()
        c.post(URL, json={"categoria": "B"})
        assert c.delete(f"{URL}/{a['id']}").status_code == 204

        [item] = c.get(LIXO).json()
        assert (item["categoria"], item["saida_centavos"]) == ("A", 300)

        # outra conta não vê nem restaura
        entrar(outra, "b@exemplo.com")
        outra.post("/api/meses", json={"ano_mes": "2026-12"})
        assert outra.get(LIXO).json() == []
        assert outra.post(f"{LIXO}/{item['id']}/restaurar").status_code == 404

        assert c.post(f"{LIXO}/{item['id']}/restaurar").status_code == 200
        linhas = c.get(URL).json()
        assert [l["categoria"] for l in linhas] == ["A", "B"]  # volta ao mesmo lugar
        assert linhas[0]["saida_itens"] == [100, 200]
        assert c.get(LIXO).json() == []
        assert c.post(f"{LIXO}/{item['id']}/restaurar").status_code == 404  # não duplica
