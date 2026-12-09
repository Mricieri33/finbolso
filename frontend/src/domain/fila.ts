/** Fila de operações offline. Regras puras (sem DOM, sem rede, sem armazenamento). */
import { calcularResumo } from "./calculos";
import type { Lancamento, LancamentoEntrada, MesDetalhe } from "./tipos";

export type Operacao =
  | { tipo: "criar"; opId: string; chave: string; mes: string; idLocal: number; dados: LancamentoEntrada }
  | { tipo: "atualizar"; opId: string; mes: string; id: number; dados: LancamentoEntrada }
  | { tipo: "excluir"; opId: string; mes: string; id: number };

/** Ids negativos são provisórios: a linha foi criada offline e o servidor ainda não a conhece. */
export const ehIdLocal = (id: number): boolean => id < 0;

const alvo = (op: Operacao): number => (op.tipo === "criar" ? op.idLocal : op.id);

/**
 * Acrescenta `nova` à fila, fundindo com o que já está pendente:
 *  - editar linha ainda não enviada altera a própria criação;
 *  - editar de novo a mesma linha substitui a edição pendente;
 *  - excluir linha ainda não enviada some com ela da fila.
 * A operação `emVoo` (já sendo enviada) nunca é alterada nem removida.
 */
export function compactar(fila: Operacao[], nova: Operacao, emVoo: string | null = null): Operacao[] {
  const livre = (op: Operacao) => op.opId !== emVoo;
  if (nova.tipo === "criar") return [...fila, nova];
  const id = nova.id;
  const mesmoAlvo = (op: Operacao) => alvo(op) === id && op.mes === nova.mes;

  if (nova.tipo === "atualizar") {
    const criacao = fila.find((op) => op.tipo === "criar" && livre(op) && mesmoAlvo(op));
    if (criacao && criacao.tipo === "criar")
      return fila.map((op) => (op === criacao ? { ...criacao, dados: nova.dados } : op));
    const edicao = fila.find((op) => op.tipo === "atualizar" && livre(op) && mesmoAlvo(op));
    if (edicao) return fila.map((op) => (op === edicao ? { ...nova, opId: edicao.opId } : op));
    return [...fila, nova];
  }

  // excluir
  const criacao = fila.find((op) => op.tipo === "criar" && livre(op) && mesmoAlvo(op));
  if (criacao) return fila.filter((op) => !(mesmoAlvo(op) && livre(op)));
  return [...fila.filter((op) => !(op.tipo === "atualizar" && livre(op) && mesmoAlvo(op))), nova];
}

/** Troca o id provisório pelo id real nas operações que ainda estão na fila. */
export function trocarId(fila: Operacao[], de: number, para: number): Operacao[] {
  return fila.map((op) => (op.tipo !== "criar" && op.id === de ? { ...op, id: para } : op));
}

/** Mostra o mês como ele ficará: dados do servidor/cache + operações pendentes. */
export function aplicarOperacoes(detalhe: MesDetalhe, fila: Operacao[]): MesDetalhe {
  let lancs: Lancamento[] = detalhe.lancamentos.map((l) => ({ ...l }));
  for (const op of fila) {
    if (op.mes !== detalhe.ano_mes) continue;
    if (op.tipo === "criar") {
      if (lancs.some((l) => l.id === op.idLocal)) continue;
      const ordem = lancs.reduce((m, l) => Math.max(m, l.ordem), 0) + 1;
      lancs.push({ id: op.idLocal, ordem, ...op.dados });
    } else if (op.tipo === "atualizar") {
      lancs = lancs.map((l) => (l.id === op.id ? { ...l, ...op.dados } : l));
    } else {
      lancs = lancs.filter((l) => l.id !== op.id);
    }
  }
  return { ...detalhe, lancamentos: lancs, resumo: calcularResumo(lancs) };
}

/** Ids de linhas com alteração ainda não enviada (para marcar na tela). */
export function idsPendentes(fila: Operacao[]): Set<number> {
  return new Set(fila.map(alvo));
}
