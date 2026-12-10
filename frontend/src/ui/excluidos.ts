import { formatarBRL } from "../domain/dinheiro";
import { api, ErroApi } from "../api/cliente";
import type { Excluido } from "../domain/tipos";
import { aviso, h, limpar } from "./dom";

/** Modal "Excluídos": lista as linhas apagadas do mês e deixa restaurar uma ou todas. */
export function abrirExcluidos(anoMes: string, aoRestaurar: () => Promise<void>): void {
  const lista = h("ul", { class: "excluidos" });
  const info = h("p", { class: "dica" }, "Carregando…");
  const todos = h("button", { type: "button", class: "btn", hidden: true }, "Restaurar todos");
  const fecharBotao = h("button", { type: "button", class: "btn secundario" }, "Fechar");
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": "Excluídos" });
  const fechar = () => fundo.remove();
  fecharBotao.addEventListener("click", fechar);
  fundo.addEventListener("click", (e) => e.target === fundo && fechar());
  fundo.addEventListener("keydown", (e) => e.key === "Escape" && fechar());

  let itens: Excluido[] = [];

  /** Restaura em sequência e atualiza a tabela uma vez no fim. */
  async function restaurar(escolhidos: Excluido[]) {
    for (const b of fundo.querySelectorAll("button")) b.disabled = true;
    try {
      for (const item of escolhidos) await api.restaurar(anoMes, item.id);
      aviso(escolhidos.length === 1 ? "Linha restaurada" : `${escolhidos.length} linhas restauradas`);
    } catch (e) {
      aviso(e instanceof ErroApi ? e.message : "Não foi possível restaurar", true);
    }
    fecharBotao.disabled = false;
    todos.disabled = false;
    await aoRestaurar();
    await carregar();
  }

  function desenhar() {
    limpar(lista);
    for (const item of itens) {
      const valores = [
        item.saida_centavos ? `Saída ${formatarBRL(item.saida_centavos)}` : "",
        item.entrada_centavos ? `Entrada ${formatarBRL(item.entrada_centavos)}` : "",
      ].filter(Boolean).join(" · ") || "Sem valor";
      const botao = h("button", { type: "button", class: "btn secundario pequeno", "aria-label": `Restaurar ${item.categoria}` }, "Restaurar");
      botao.addEventListener("click", () => void restaurar([item]));
      lista.append(h("li", {}, h("span", {}, h("strong", {}, item.categoria), h("small", {}, valores)), botao));
    }
    info.textContent = itens.length ? "" : "Nada excluído neste mês.";
    info.hidden = itens.length > 0;
    todos.hidden = itens.length < 2;
  }

  async function carregar() {
    try {
      itens = await api.listarExcluidos(anoMes);
      desenhar();
    } catch {
      info.hidden = false;
      info.textContent = "Não foi possível carregar. É preciso estar online.";
    }
  }

  // na ordem inversa da exclusão: o último apagado volta primeiro
  todos.addEventListener("click", () => void restaurar(itens));
  fundo.append(h("div", { class: "modal" }, h("h2", {}, "Excluídos"), info, lista, h("div", { class: "botoes" }, todos, fecharBotao)));
  document.body.append(fundo);
  fecharBotao.focus();
  void carregar();
}
