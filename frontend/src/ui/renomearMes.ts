import { anoMesValido, MESES_PT, rotuloMes } from "../domain/calculos";
import { api, ErroApi } from "../api/cliente";
import type { Mes } from "../domain/tipos";
import { aviso, h } from "./dom";
import { estado } from "./estado";

/** Modal "Renomear mês": troca o mês e o ano, mantendo os lançamentos. */
export function abrirRenomearMes(atual: string, aoRenomear: (mes: Mes) => Promise<void>): void {
  const [anoAtual = "", mesAtual = ""] = atual.split("-");
  const mes = h("select", {}, ...MESES_PT.map((nome, i) => {
    const v = String(i + 1).padStart(2, "0");
    return h("option", { value: v, selected: v === mesAtual }, nome);
  }));
  const ano = h("input", { type: "text", inputmode: "numeric", maxlength: 4, value: anoAtual, autocomplete: "off" });
  const info = h("p", { class: "dica" });
  const salvar = h("button", { type: "submit", class: "btn" }, "Salvar");
  const cancelar = h("button", { type: "button", class: "btn secundario" }, "Cancelar");
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": "Renomear mês" });

  const novo = () => `${ano.value.trim()}-${mes.value}`;
  const fechar = () => fundo.remove();
  const atualizarInfo = () => {
    const v = novo();
    const existe = v !== atual && estado.meses.some((m) => m.ano_mes === v);
    salvar.disabled = !anoMesValido(v) || existe || v === atual;
    if (!anoMesValido(v)) info.textContent = "Digite o ano com 4 números.";
    else if (existe) info.textContent = `${rotuloMes(v)} já existe.`;
    else info.textContent = v === atual ? "Escolha outro mês ou ano." : `${rotuloMes(atual)} vai passar a ser ${rotuloMes(v)}.`;
  };
  mes.addEventListener("change", atualizarInfo);
  ano.addEventListener("input", atualizarInfo);
  cancelar.addEventListener("click", fechar);
  fundo.addEventListener("click", (e) => e.target === fundo && fechar());
  fundo.addEventListener("keydown", (e) => e.key === "Escape" && fechar());

  const form = h(
    "form",
    {
      class: "modal",
      onsubmit: async (e: Event) => {
        e.preventDefault();
        if (salvar.disabled) return;
        salvar.disabled = true;
        try {
          const renomeado = await api.renomearMes(atual, novo());
          fechar();
          await aoRenomear(renomeado);
        } catch (err) {
          aviso(err instanceof ErroApi ? err.message : "Não foi possível renomear o mês", true);
          salvar.disabled = false;
        }
      },
    },
    h("h2", {}, "Renomear mês"),
    h("div", { class: "lado-a-lado" }, h("label", {}, "Mês", mes), h("label", {}, "Ano", ano)),
    info,
    h("div", { class: "botoes" }, salvar, cancelar),
  );
  fundo.append(form);
  document.body.append(fundo);
  atualizarInfo();
  mes.focus();
}
