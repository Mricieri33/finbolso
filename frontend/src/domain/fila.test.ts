import { describe, expect, it } from "vitest";
import { aplicarOperacoes, compactar, trocarId, type Operacao } from "./fila";
import type { MesDetalhe } from "./tipos";

const d = (categoria: string, s = 0, e = 0) => ({ categoria, saida_centavos: s, entrada_centavos: e });
const criar = (idLocal: number, dados = d("Nova", 100), opId = `c${idLocal}`): Operacao =>
  ({ tipo: "criar", opId, chave: `chave-${idLocal}-xxxxx`, mes: "2026-12", idLocal, dados });
const atualizar = (id: number, dados = d("Ed", 5), opId = `u${id}`): Operacao => ({ tipo: "atualizar", opId, mes: "2026-12", id, dados });
const excluir = (id: number, opId = `x${id}`): Operacao => ({ tipo: "excluir", opId, mes: "2026-12", id });

const mes: MesDetalhe = {
  ano_mes: "2026-12", copiado_de: null, criado_em: "",
  lancamentos: [
    { id: 1, categoria: "Moradia", saida_centavos: 150000, entrada_centavos: 0, ordem: 1 },
    { id: 2, categoria: "Salário", saida_centavos: 0, entrada_centavos: 400000, ordem: 2 },
  ],
  resumo: { total_saidas: 150000, total_entradas: 400000, diferenca: 250000 },
};

describe("compactar", () => {
  it("editar linha criada offline altera a própria criação", () => {
    const f = compactar([criar(-1)], atualizar(-1, d("Outra", 999)));
    expect(f).toHaveLength(1);
    expect(f[0]).toMatchObject({ tipo: "criar", dados: { categoria: "Outra", saida_centavos: 999 } });
  });
  it("duas edições da mesma linha viram uma só (vale a última)", () => {
    const f = compactar([atualizar(1, d("A", 1))], atualizar(1, d("B", 2)));
    expect(f).toHaveLength(1);
    expect(f[0]).toMatchObject({ dados: { categoria: "B", saida_centavos: 2 } });
  });
  it("excluir linha ainda não enviada some com ela da fila", () => {
    expect(compactar([criar(-1), criar(-2)], excluir(-1))).toEqual([criar(-2)]);
  });
  it("excluir linha real descarta edição pendente e enfileira a exclusão", () => {
    const f = compactar([atualizar(1)], excluir(1));
    expect(f).toEqual([excluir(1)]);
  });
  it("operação em voo não é alterada: a edição entra como operação nova", () => {
    const f = compactar([criar(-1)], atualizar(-1, d("Depois", 7)), "c-1");
    expect(f).toHaveLength(2);
    expect(f[0]).toEqual(criar(-1));
    expect(f[1]).toMatchObject({ tipo: "atualizar", id: -1 });
  });
  it("operação em voo não é removida por exclusão posterior", () => {
    const f = compactar([criar(-1)], excluir(-1), "c-1");
    expect(f.map((o) => o.tipo)).toEqual(["criar", "excluir"]);
  });
});

describe("trocarId", () => {
  it("troca provisório por real só nas operações pendentes", () => {
    const f = trocarId([atualizar(-1), excluir(-2), atualizar(3)], -1, 42);
    expect(f.map((o) => (o.tipo === "criar" ? 0 : o.id))).toEqual([42, -2, 3]);
  });
});

describe("aplicarOperacoes", () => {
  it("sem fila devolve o mês igual", () => {
    expect(aplicarOperacoes(mes, []).resumo).toEqual(mes.resumo);
  });
  it("aplica criar, atualizar e excluir e recalcula o resumo", () => {
    const r = aplicarOperacoes(mes, [criar(-5, d("Lazer", 20000)), atualizar(1, d("Moradia", 100000)), excluir(2)]);
    expect(r.lancamentos.map((l) => [l.id, l.categoria, l.saida_centavos])).toEqual([[1, "Moradia", 100000], [-5, "Lazer", 20000]]);
    expect(r.resumo).toEqual({ total_saidas: 120000, total_entradas: 0, diferenca: -120000 });
  });
  it("não altera o mês original nem operações de outro mês", () => {
    const outro: Operacao = { ...criar(-9), mes: "2027-01" };
    const r = aplicarOperacoes(mes, [outro]);
    expect(r.lancamentos).toHaveLength(2);
    expect(mes.lancamentos).toHaveLength(2);
  });
});
