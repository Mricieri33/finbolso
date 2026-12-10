/** Histórico para o botão "Desfazer". Regras puras (sem DOM, sem rede). */
import type { LancamentoEntrada } from "./tipos";

/** Cada passo guarda o necessário para voltar ao estado anterior à ação. */
export type Passo =
  | { tipo: "criou"; id: number }
  | { tipo: "editou"; id: number; antes: LancamentoEntrada }
  | { tipo: "excluiu"; id: number; antes: LancamentoEntrada; posicao: number }
  | { tipo: "ordenou"; antes: number[] };

/** Uma linha mudou de id (sincronizada ou recriada): atualiza os passos que apontam para ela. */
export function trocarIdNoHistorico(passos: Passo[], de: number, para: number): Passo[] {
  const troca = (id: number) => (id === de ? para : id);
  return passos.map((p) => (p.tipo === "ordenou" ? { ...p, antes: p.antes.map(troca) } : { ...p, id: troca(p.id) }));
}
