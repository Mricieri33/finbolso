"""Chatbot de análise POR REGRAS (sem IA externa). Funções puras sobre dados do mês."""
import re
import unicodedata

MESES_PT = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
LIMITE_CORTE_POR_CATEGORIA = 0.5  # sugere cortar no máximo 50% de cada categoria

PERGUNTAS = [
    "onde cortar — quanto cortar e em qual categoria para fechar com sobra",
    "maior gasto — categoria que mais pesa nas saídas",
    "sobra — sobra ou falta prevista no mês",
    "comparar — categorias vs. mês anterior",
    "analisar — visão completa do mês",
]


# Textos exatos dos botões de atalho do app: estes são respondidos pelas regras, sem IA.
ATALHOS = {"analisar", "analisar mes", "onde cortar", "maior gasto", "sobra", "comparar"}


def eh_atalho(mensagem: str) -> bool:
    return _norm(mensagem).strip() in ATALHOS


def brl(centavos: int) -> str:
    sinal = "-" if centavos < 0 else ""
    reais, cent = divmod(abs(centavos), 100)
    return f"{sinal}R$ {reais:,}".replace(",", ".") + f",{cent:02d}"


def rotulo(ano_mes: str) -> str:
    ano, mes = ano_mes.split("-")
    return f"{MESES_PT[int(mes) - 1]} de {ano}"


def _norm(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sem if not unicodedata.combining(c))


def agrupar_saidas(lancamentos: list[dict]) -> list[tuple[str, int]]:
    """Soma saídas por categoria (sem diferenciar maiúsculas/acentos), maiores primeiro."""
    nomes: dict[str, str] = {}
    totais: dict[str, int] = {}
    for l in lancamentos:
        if l["saida_centavos"] <= 0:
            continue
        chave = _norm(l["categoria"].strip())
        nomes.setdefault(chave, l["categoria"].strip())
        totais[chave] = totais.get(chave, 0) + l["saida_centavos"]
    return sorted(((nomes[k], v) for k, v in totais.items()), key=lambda x: (-x[1], x[0]))


def calcular_corte(entradas: int, saidas: int, cats: list[tuple[str, int]], sobra_pct: float) -> dict:
    """Quanto cortar (e onde) para fechar com sobra de sobra_pct% das entradas."""
    alvo = round(entradas * sobra_pct / 100)
    necessario = max(0, alvo - (entradas - saidas))
    restante = necessario
    sugestoes = []
    for nome, valor in cats:
        if restante <= 0:
            break
        pode = int(valor * LIMITE_CORTE_POR_CATEGORIA)
        tira = min(restante, pode)
        if tira > 0:
            sugestoes.append({"categoria": nome, "cortar_centavos": tira})
            restante -= tira
    return {
        "sobra_alvo_pct": sobra_pct,
        "sobra_alvo_centavos": alvo,
        "corte_necessario_centavos": necessario,
        "sugestoes": sugestoes,
        "viavel": restante <= 0,
        "faltou_centavos": max(0, restante),
    }


def comparar_categorias(atual: list[tuple[str, int]], anterior: list[tuple[str, int]]) -> list[dict]:
    ant = {_norm(n): v for n, v in anterior}
    itens = []
    for nome, valor in atual:
        antes = ant.get(_norm(nome), 0)
        delta = valor - antes
        pct = round(delta / antes * 100, 1) if antes > 0 else None
        itens.append(
            {"categoria": nome, "atual_centavos": valor, "anterior_centavos": antes,
             "variacao_centavos": delta, "variacao_pct": pct, "nova": antes == 0}
        )
    return sorted(itens, key=lambda i: -i["variacao_centavos"])


def analisar(lancamentos: list[dict], anterior: list[dict] | None, ano_mes_anterior: str | None,
             sobra_pct: float = 10) -> dict:
    cats = agrupar_saidas(lancamentos)
    saidas = sum(l["saida_centavos"] for l in lancamentos)
    entradas = sum(l["entrada_centavos"] for l in lancamentos)
    dif = entradas - saidas
    maior = None
    if cats:
        nome, valor = cats[0]
        maior = {"categoria": nome, "centavos": valor, "pct": round(valor / saidas * 100, 1)}
    comp = None
    if anterior is not None and ano_mes_anterior:
        comp = {"mes_anterior": ano_mes_anterior,
                "categorias": comparar_categorias(cats, agrupar_saidas(anterior))}
    return {
        "total_entradas": entradas, "total_saidas": saidas, "diferenca": dif,
        "maior_categoria": maior,
        "corte": calcular_corte(entradas, saidas, cats, sobra_pct),
        "comparacao": comp,
    }


# ---- texto ----

def _t_sobra(a: dict) -> str:
    d = a["diferenca"]
    base = f"Entradas {brl(a['total_entradas'])}, saídas {brl(a['total_saidas'])}. "
    if d > 0:
        return base + f"Previsão: sobra de {brl(d)}."
    if d < 0:
        return base + f"Previsão: falta de {brl(-d)}."
    return base + "Previsão: fecha no zero."


def _t_maior(a: dict) -> str:
    m = a["maior_categoria"]
    if not m:
        return "Não há saídas lançadas."
    return f"Maior gasto: {m['categoria']}, {brl(m['centavos'])} ({str(m['pct']).replace('.', ',')}% das saídas)."


def _t_corte(a: dict) -> str:
    c = a["corte"]
    pct = f"{c['sobra_alvo_pct']:g}".replace(".", ",")
    if c["corte_necessario_centavos"] == 0:
        return f"Não precisa cortar: já fecha com sobra de pelo menos {pct}% das entradas."
    partes = [f"{brl(s['cortar_centavos'])} em {s['categoria']}" for s in c["sugestoes"]]
    txt = f"Para fechar com sobra de {pct}% das entradas, corte {brl(c['corte_necessario_centavos'])}"
    if partes:
        txt += ": " + "; ".join(partes) + "."
    else:
        txt += "."
    if not c["viavel"]:
        txt += (f" Mesmo cortando até 50% de cada categoria ainda faltariam "
                f"{brl(c['faltou_centavos'])}: aumente as entradas ou revise o orçamento.")
    return txt


def _t_comparar(a: dict) -> str:
    comp = a["comparacao"]
    if not comp:
        return "Não há mês anterior para comparar."
    sobem = [i for i in comp["categorias"] if i["variacao_centavos"] > 0][:3]
    ref = rotulo(comp["mes_anterior"])
    if not sobem:
        return f"Nenhuma categoria subiu em relação a {ref}."
    linhas = []
    for i in sobem:
        extra = "nova" if i["nova"] else f"+{str(i['variacao_pct']).replace('.', ',')}%"
        linhas.append(f"{i['categoria']} +{brl(i['variacao_centavos'])} ({extra})")
    return f"Mais subiram vs. {ref}: " + "; ".join(linhas) + "."


def _vazio(lancamentos: list[dict]) -> bool:
    return not lancamentos


def _intencao(mensagem: str) -> str:
    m = _norm(mensagem)
    if any(k in m for k in ("onde cortar", "cortar", "corte", "reduzir")):
        return "cortar"
    if any(k in m for k in ("maior gasto", "maior", "pesa", "mais gasto")):
        return "maior"
    if any(k in m for k in ("compar", "anterior", "subiu")):
        return "comparar"
    if any(k in m for k in ("sobra", "falta", "saldo", "sobrou")):
        return "sobra"
    if "analis" in m or "resumo" in m:
        return "analise"
    return "desconhecida"


def _pct_na_mensagem(mensagem: str, padrao: float) -> float:
    achado = re.search(r"(\d+(?:[.,]\d+)?)\s*%", mensagem)
    if not achado:
        return padrao
    return min(100.0, float(achado.group(1).replace(",", ".")))


def texto_analise(a: dict) -> str:
    return "\n".join([_t_sobra(a), _t_maior(a), _t_corte(a), _t_comparar(a)])


def responder(mensagem: str, lancamentos: list[dict], anterior: list[dict] | None,
              ano_mes_anterior: str | None, sobra_pct: float = 10) -> dict:
    intencao = _intencao(mensagem)
    if intencao == "desconhecida":
        resp = "Não entendi. Posso responder:\n- " + "\n- ".join(PERGUNTAS)
        return {"resposta": resp, "intencao": intencao, "dados": {}}
    if _vazio(lancamentos):
        return {"resposta": "O mês ainda não tem lançamentos. Preencha e pergunte de novo.",
                "intencao": intencao, "dados": {}}
    a = analisar(lancamentos, anterior, ano_mes_anterior, _pct_na_mensagem(mensagem, sobra_pct))
    texto = {"cortar": _t_corte, "maior": _t_maior, "sobra": _t_sobra,
             "comparar": _t_comparar, "analise": texto_analise}[intencao](a)
    return {"resposta": texto, "intencao": intencao, "dados": a}
