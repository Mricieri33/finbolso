import type { Mes, MesDetalhe } from "../domain/tipos";

export type Aba = "lancamentos" | "comparacao";

/** Estado único da tela. Os dados vêm sempre da API (SQLite no servidor). */
export const estado = {
  meses: [] as Mes[],
  mesAtual: null as string | null,
  detalhe: null as MesDetalhe | null,
  offline: false,
  aba: "lancamentos" as Aba,
  avisoCopia: null as string | null,
};
