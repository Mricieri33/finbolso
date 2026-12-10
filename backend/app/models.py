"""Modelos Pydantic. Valores sempre em centavos (inteiro)."""
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, field_validator

MAX_CENTAVOS = 10**12
MAX_PARCELA = 999
ANO_MES_RE = r"^\d{4}-(0[1-9]|1[0-2])$"

AnoMes = Annotated[str, StringConstraints(pattern=ANO_MES_RE)]
Categoria = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


# Valores somados na calculadora, um a um.
Itens = Annotated[list[Annotated[int, Field(gt=0, le=MAX_CENTAVOS)]], Field(max_length=200)]


class LancamentoIn(BaseModel):
    categoria: Categoria
    saida_centavos: int = Field(0, ge=0, le=MAX_CENTAVOS)
    entrada_centavos: int = Field(0, ge=0, le=MAX_CENTAVOS)
    # Número da parcela paga (0 = sem parcela). Ausente na edição = mantém o valor atual.
    parcela: int | None = Field(None, ge=0, le=MAX_PARCELA)
    parcelas_total: int | None = Field(None, ge=0, le=MAX_PARCELA)
    valor_total_centavos: int | None = Field(None, ge=0, le=MAX_CENTAVOS)
    saida_itens: Itens | None = None
    entrada_itens: Itens | None = None


class LancamentoCriar(LancamentoIn):
    # Chave de idempotência gerada pelo app (fila offline): reenviar não duplica a linha.
    chave_cliente: Annotated[str, StringConstraints(min_length=8, max_length=64)] | None = None


class Lancamento(LancamentoIn):
    id: int
    ordem: int
    parcela: int = 0
    parcelas_total: int = 0
    valor_total_centavos: int = 0
    saida_itens: list[int] = []
    entrada_itens: list[int] = []


class Excluido(Lancamento):
    excluido_em: str


class OrdemIn(BaseModel):
    ids: list[int] = Field(max_length=1000)


class MesIn(BaseModel):
    ano_mes: AnoMes


class Resumo(BaseModel):
    total_saidas: int
    total_entradas: int
    diferenca: int


class Mes(BaseModel):
    ano_mes: str
    copiado_de: str | None = None
    criado_em: str


class MesDetalhe(Mes):
    lancamentos: list[Lancamento]
    resumo: Resumo


class ComparacaoMes(BaseModel):
    ano_mes: str
    total_entradas: int
    total_saidas: int
    saldo: int


class ChatIn(BaseModel):
    mensagem: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    sobra_pct: float = Field(10, ge=0, le=100)


class AnaliseIn(BaseModel):
    sobra_pct: float = Field(10, ge=0, le=100)


class ChatOut(BaseModel):
    resposta: str
    intencao: str
    dados: dict[str, Any] = {}
    fonte: str = "regras"  # "regras" (calculado aqui) ou "ia" (Gemini, serviço externo)
    aviso: str | None = None


EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def _email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not __import__("re").fullmatch(EMAIL_RE, v):
        raise ValueError("E-mail inválido")
    return v


class LoginIn(BaseModel):
    email: str
    senha: Annotated[str, StringConstraints(min_length=1, max_length=256)]

    _normalizar = field_validator("email")(_email)


class CadastroIn(BaseModel):
    convite: Annotated[str, StringConstraints(min_length=8, max_length=64)]
    email: str
    senha: Annotated[str, StringConstraints(min_length=1, max_length=256)]

    _normalizar = field_validator("email")(_email)


class UsuarioOut(BaseModel):
    id: int
    email: str
