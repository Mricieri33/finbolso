/** Moeda: Real brasileiro, guardado em centavos (inteiro). Regras puras, sem DOM. */

export const MAX_CENTAVOS = 10 ** 12;

/** 123456 -> "1.234,56" */
export function formatarNumero(centavos: number): string {
  const sinal = centavos < 0 ? "-" : "";
  const abs = Math.abs(Math.trunc(centavos));
  const reais = Math.floor(abs / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${sinal}${reais},${(abs % 100).toString().padStart(2, "0")}`;
}

/** 123456 -> "R$ 1.234,56" */
export function formatarBRL(centavos: number): string {
  const n = formatarNumero(centavos);
  return n.startsWith("-") ? `-R$ ${n.slice(1)}` : `R$ ${n}`;
}

/** Soma valores em centavos. Total acima do limite devolve null. */
export function somarCentavos(valores: number[]): number | null {
  const total = valores.reduce((soma, v) => soma + v, 0);
  return total <= MAX_CENTAVOS ? total : null;
}

/** O histórico da calculadora só vale se ainda somar o valor da caixa (que pode ter sido digitado por cima). */
export function itensValidos(itens: number[], valor: number): number[] {
  return itens.length && somarCentavos(itens) === valor ? itens : [];
}

/**
 * Lê o que a pessoa digitou ("1.234,56", "1234,5", "1234.56", "R$ 10") e devolve centavos.
 * Vazio vale 0. Texto inválido ou negativo devolve null.
 */
export function parseReais(texto: string): number | null {
  let s = texto.replace(/R\$|\s/g, "");
  if (s === "") return 0;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return null;
  const [inteiro = "0", frac = ""] = s.split(".");
  const centavos = parseInt(inteiro, 10) * 100 + parseInt(frac.padEnd(2, "0") || "0", 10);
  return centavos <= MAX_CENTAVOS ? centavos : null;
}
