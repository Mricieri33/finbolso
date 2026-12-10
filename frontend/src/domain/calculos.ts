/** Regras puras do domínio: totais, diferença, meses e categorias. */
import type { CategoriaTotal, Lancamento, Mes, Resumo, SituacaoSaldo } from "./tipos";

export const MESES_PT = [
  "janeiro", "fevereiro", "março", "abril", "maio", "junho",
  "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
];
const ANO_MES_RE = /^(\d{4})-(0[1-9]|1[0-2])$/;

export function calcularResumo(lancamentos: Pick<Lancamento, "saida_centavos" | "entrada_centavos">[]): Resumo {
  let saidas = 0;
  let entradas = 0;
  for (const l of lancamentos) {
    saidas += l.saida_centavos;
    entradas += l.entrada_centavos;
  }
  return { total_saidas: saidas, total_entradas: entradas, diferenca: entradas - saidas };
}

export function situacaoSaldo(diferenca: number): SituacaoSaldo {
  return diferenca > 0 ? "sobra" : diferenca < 0 ? "falta" : "zero";
}

export function anoMesValido(texto: string): boolean {
  return ANO_MES_RE.test(texto);
}

/** "2026-11" -> "novembro de 2026" */
export function rotuloMes(anoMes: string): string {
  const m = ANO_MES_RE.exec(anoMes);
  if (!m) return anoMes;
  return `${MESES_PT[Number(m[2]) - 1]} de ${m[1]}`;
}

/** "2026-12" -> "2027-01" */
export function proximoMes(anoMes: string): string {
  const m = ANO_MES_RE.exec(anoMes);
  if (!m) return anoMes;
  const ano = Number(m[1]);
  const mes = Number(m[2]);
  return mes === 12 ? `${ano + 1}-01` : `${ano}-${String(mes + 1).padStart(2, "0")}`;
}

/** Mês mais recente existente (não depende da data de hoje). */
export function mesMaisRecente(meses: Mes[]): string | null {
  return meses.reduce<string | null>((a, m) => (a === null || m.ano_mes > a ? m.ano_mes : a), null);
}

/** Mês existente mais recente e anterior a `anoMes` (de onde a cópia sai). */
export function mesAnteriorExistente(meses: Mes[], anoMes: string): string | null {
  return meses.reduce<string | null>(
    (a, m) => (m.ano_mes < anoMes && (a === null || m.ano_mes > a) ? m.ano_mes : a),
    null,
  );
}

/** Soma saídas por categoria (ignora maiúsculas/acentos), maiores primeiro. */
export function totaisPorCategoria(lancamentos: Lancamento[]): CategoriaTotal[] {
  const chave = (s: string) => s.trim().normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const mapa = new Map<string, CategoriaTotal>();
  for (const l of lancamentos) {
    if (l.saida_centavos <= 0) continue;
    const k = chave(l.categoria);
    const atual = mapa.get(k);
    if (atual) atual.centavos += l.saida_centavos;
    else mapa.set(k, { categoria: l.categoria.trim(), centavos: l.saida_centavos });
  }
  return [...mapa.values()].sort((a, b) => b.centavos - a.centavos);
}
