import json

import httpx
import pytest
from ajuda import H, entrar
from fastapi.testclient import TestClient

from app import ia
from app.agente import Ferramentas
from app.db import connect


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

    def falso(pergunta, contexto, ferramentas):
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
    for msg in ("analisar mês", "onde cortar", "Maior gasto", "sobra", "comparar"):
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


def _gemini_simulado(monkeypatch, *partes):
    """Cada chamada HTTP devolve a próxima parte; guarda os corpos enviados."""
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    fila, enviados = list(partes), []

    def post(url, headers, json, timeout):
        enviados.append(json)
        parte = fila.pop(0) if len(fila) > 1 else fila[0]
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [parte]}}]})

    monkeypatch.setattr(httpx, "post", post)
    return enviados


def _pedido(nome, **args):
    return {"functionCall": {"name": nome, "args": args}, "thoughtSignature": "assinatura"}


def test_agente_consulta_ferramenta_e_responde(c, monkeypatch):
    enviados = _gemini_simulado(monkeypatch, _pedido("ver_mes", ano_mes="2026-11"), {"text": "Moradia pesa."})
    r = _chat(c, "posso comprar um carro?")
    assert r["fonte"] == "ia" and r["resposta"] == "Moradia pesa."
    modelo, retorno = enviados[1]["contents"][1:]
    assert modelo["parts"][0]["thoughtSignature"] == "assinatura"
    dados = retorno["parts"][0]["functionResponse"]["response"]
    assert dados["categorias_saida_centavos"] == {"Moradia": 150000}


def test_agente_para_no_limite_de_rodadas(c, monkeypatch):
    enviados = _gemini_simulado(monkeypatch, _pedido("listar_meses"))
    r = _chat(c, "posso comprar um carro?")
    assert r["fonte"] == "regras" and "IA indisponível" in r["aviso"]
    assert len(enviados) == ia.MAX_RODADAS
    assert enviados[-1]["toolConfig"]["functionCallingConfig"]["mode"] == "NONE"


def test_ferramentas_nao_enxergam_outra_conta(c):
    conn = connect()
    try:
        outro = Ferramentas(conn, 999)
        assert outro.executar("listar_meses", {}) == {"meses": []}
        assert outro.executar("comparar_meses", {}) == {"meses": []}
        assert "erro" in outro.executar("ver_mes", {"ano_mes": "2026-11"})
        assert "erro" in outro.executar("apagar_tudo", {})
    finally:
        conn.close()


@pytest.mark.parametrize("msg", ["em qual mês sobrou mais?", "como reduzir o gasto com lazer?", "compare outubro com novembro"])
def test_pergunta_digitada_com_palavra_chave_vai_para_o_agente(c, monkeypatch, msg):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(ia, "_chamar", lambda *a: "resposta do agente")
    assert _chat(c, msg)["fonte"] == "ia"


def test_503_passageiro_tenta_de_novo(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(ia, "ESPERA_503_S", 0)
    fila = [httpx.Response(503), httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "oi"}]}}]})]
    monkeypatch.setattr(httpx, "post", lambda *a, **k: fila.pop(0))
    assert ia._chamar("p?", {}) == "oi"
