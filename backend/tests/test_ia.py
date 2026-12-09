import json

import httpx
import pytest
from ajuda import H, entrar
from fastapi.testclient import TestClient

from app import ia


@pytest.fixture()
def c(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    from app.main import app

    with TestClient(app) as cli:
        entrar(cli)
        cli.post("/api/meses", json={"ano_mes": "2026-11"})
        cli.post("/api/meses/2026-11/lancamentos", json={"categoria": "Moradia", "saida_centavos": 150000})
        cli.post("/api/meses/2026-11/lancamentos", json={"categoria": "Salário", "entrada_centavos": 400000})
        yield cli


def _chat(c, msg):
    return c.post("/api/meses/2026-11/chat", json={"mensagem": msg}).json()


def test_sem_chave_usa_regras(c):
    r = _chat(c, "posso comprar um carro?")
    assert r["fonte"] == "regras" and r["intencao"] == "desconhecida" and r["aviso"] is None


def test_com_chave_pergunta_livre_vai_para_ia(c, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    vistos = {}

    def falso(pergunta, contexto):
        vistos["p"], vistos["ctx"] = pergunta, contexto
        return "Resposta da IA"

    monkeypatch.setattr(ia, "_chamar", falso)
    r = _chat(c, "posso comprar um carro?")
    assert r["fonte"] == "ia" and r["resposta"] == "Resposta da IA"
    texto = json.dumps(vistos["ctx"])
    assert "Moradia" in texto and "150000" in texto
    assert "a@exemplo.com" not in texto and "email" not in texto.lower()  # nada de identificação


def test_perguntas_conhecidas_ficam_nas_regras(c, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(ia, "_chamar", lambda *a: pytest.fail("não devia chamar a IA"))
    for msg in ("onde cortar", "maior gasto", "sobra"):
        assert _chat(c, msg)["fonte"] == "regras"
    assert c.post("/api/meses/2026-11/analise").json()["fonte"] == "regras"


def test_falha_da_ia_cai_para_regras_com_aviso(c, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")

    def quebra(*a):
        raise ia.IaIndisponivel("HTTP 429")

    monkeypatch.setattr(ia, "_chamar", quebra)
    r = _chat(c, "posso comprar um carro?")
    assert r["fonte"] == "regras" and "IA indisponível" in r["aviso"]


def test_limite_diario_por_conta(c, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setenv("IA_LIMITE_DIA", "2")
    monkeypatch.setattr(ia, "_chamar", lambda *a: "ok")
    fontes = [_chat(c, f"pergunta livre {i}")["fonte"] for i in range(4)]
    assert fontes == ["ia", "ia", "regras", "regras"]


def test_mes_vazio_nao_gasta_cota(c, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(ia, "_chamar", lambda *a: pytest.fail("não devia chamar a IA"))
    c.post("/api/meses", json={"ano_mes": "2026-12"})  # copia o anterior; esvazia para o teste
    for l in c.get("/api/meses/2026-12/lancamentos").json():
        c.delete(f"/api/meses/2026-12/lancamentos/{l['id']}")
    r = c.post("/api/meses/2026-12/chat", json={"mensagem": "posso comprar um carro?"}).json()
    assert r["fonte"] == "regras"


def test_chamada_http_envia_chave_no_cabecalho_e_nao_na_url(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    capturado = {}

    def post(url, headers, json, timeout):
        capturado.update(url=url, headers=headers, corpo=json)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": " oi "}]}}]})

    monkeypatch.setattr(httpx, "post", post)
    assert ia._chamar("p?", {"x": 1}) == "oi"
    assert "chave-falsa" not in capturado["url"] and capturado["headers"]["x-goog-api-key"] == "chave-falsa-de-teste"
    assert "gemini-3.5-flash-lite" in capturado["url"]


@pytest.mark.parametrize("resp", [httpx.Response(500, text="segredo no corpo"), httpx.Response(200, json={"candidates": []})])
def test_respostas_ruins_viram_indisponivel_sem_vazar_corpo(monkeypatch, resp):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: resp)
    with pytest.raises(ia.IaIndisponivel) as e:
        ia._chamar("p", {})
    assert "segredo" not in str(e.value)


def test_erro_de_rede_vira_indisponivel(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")

    def estoura(*a, **k):
        raise httpx.ConnectTimeout("x chave-falsa-de-teste")

    monkeypatch.setattr(httpx, "post", estoura)
    with pytest.raises(ia.IaIndisponivel) as e:
        ia._chamar("p", {})
    assert "chave-falsa" not in str(e.value)
