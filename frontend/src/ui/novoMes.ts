import { anoMesValido, mesAnteriorExistente, mesMaisRecente, proximoMes, rotuloMes } from "../domain/calculos";
import { api, ErroApi } from "../api/cliente";
import type { Mes } from "../domain/tipos";
import { aviso, h } from "./dom";
import { estado } from "./estado";

/** Modal "Novo mês": sugere o mês seguinte ao mais recente existente (nunca "hoje"). */
export function abrirNovoMes(aoCriar: (mes: Mes) => Promise<void>): void {
  const recente = mesMaisRecente(estado.meses);
  const campo = h("input", { type: "text", value: recente ? proximoMes(recente) : "", placeholder: "AAAA-MM", inputmode: "numeric", maxlength: 7, "aria-label": "Mês no formato AAAA-MM" });
  const info = h("p", { class: "dica" });
  const criar = h("button", { type: "submit", class: "btn" }, "Criar");
  const cancelar = h("button", { type: "button", class: "btn secundario" }, "Cancelar");
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": "Novo mês" });

  const fechar = () => fundo.remove();
  let excluidos: string[] = [];
  const atualizarInfo = () => {
    const v = campo.value.trim();
    if (!anoMesValido(v)) info.textContent = "Use o formato AAAA-MM, ex.: 2026-12.";
    else if (estado.meses.some((m) => m.ano_mes === v)) info.textContent = `${rotuloMes(v)} já existe.`;
    else if (excluidos.includes(v)) info.textContent = `${rotuloMes(v)} foi excluído antes: as linhas dele vão voltar.`;
    else {
      const ant = mesAnteriorExistente(estado.meses, v);
      info.textContent = ant ? `Vai copiar categorias e valores de ${rotuloMes(ant)}.` : "Sem mês anterior: abre vazio.";
    }
  };
  campo.addEventListener("input", atualizarInfo);
  cancelar.addEventListener("click", fechar);
  fundo.addEventListener("click", (e) => e.target === fundo && fechar());

  const form = h(
    "form",
    {
      class: "modal",
      onsubmit: async (e: Event) => {
        e.preventDefault();
        const v = campo.value.trim();
        if (!anoMesValido(v)) return atualizarInfo();
        criar.disabled = true;
        try {
          const mes = await api.criarMes(v);
          fechar();
          await aoCriar(mes);
        } catch (err) {
          aviso(err instanceof ErroApi ? err.message : "Não foi possível criar o mês", true);
          criar.disabled = false;
        }
      },
    },
    h("h2", {}, "Novo mês"),
    h("label", {}, "Mês (AAAA-MM)", campo),
    info,
    h("div", { class: "botoes" }, criar, cancelar),
  );
  fundo.append(form);
  document.body.append(fundo);
  atualizarInfo();
  void api.mesesExcluidos().then((lista) => {
    excluidos = lista;
    atualizarInfo();
  }).catch(() => {}); // sem essa lista, só o texto de ajuda fica genérico
  campo.focus();
  campo.select();
}
