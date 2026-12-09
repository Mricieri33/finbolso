import { calcularResumo, situacaoSaldo } from "../domain/calculos";
import { formatarBRL } from "../domain/dinheiro";
import { estado } from "./estado";
import { h, limpar } from "./dom";

/** Caixa de resumo: saídas, entradas e diferença (verde se sobrou, vermelho se faltou). */
export function renderResumo(el: HTMLElement): void {
  limpar(el);
  if (!estado.detalhe) return;
  const r = calcularResumo(estado.detalhe.lancamentos);
  const sit = situacaoSaldo(r.diferenca);
  const rotulo = sit === "sobra" ? "Sobra ▲" : sit === "falta" ? "Falta ▼" : "Zerado";
  el.className = `resumo ${sit}`;
  el.append(
    h("div", { class: "linha" }, h("span", {}, "Saídas"), h("strong", {}, formatarBRL(r.total_saidas))),
    h("div", { class: "linha" }, h("span", {}, "Entradas"), h("strong", {}, formatarBRL(r.total_entradas))),
    h("div", { class: "linha total" }, h("span", {}, rotulo), h("strong", {}, formatarBRL(Math.abs(r.diferenca)))),
  );
}
