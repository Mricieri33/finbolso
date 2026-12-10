import { h } from "./dom";

export type Caixa = "saida" | "entrada";

/** Modal "Limpar valores": zera saídas, entradas ou as duas. Cada opção pede um segundo toque. */
export function abrirLimparValores(aoLimpar: (caixas: Caixa[]) => void): void {
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": "Limpar valores" });
  const fechar = () => fundo.remove();
  const opcoes: [string, Caixa[]][] = [
    ["Limpar todas as saídas", ["saida"]],
    ["Limpar todas as entradas", ["entrada"]],
    ["Limpar saídas e entradas", ["saida", "entrada"]],
  ];
  let armado: HTMLButtonElement | null = null;
  const botoes = opcoes.map(([texto, caixas]) => {
    const botao = h("button", { type: "button", class: "btn perigo" }, texto);
    botao.addEventListener("click", () => {
      if (armado === botao) {
        fechar();
        return aoLimpar(caixas);
      }
      // só um fica armado por vez
      botoes.forEach((b, i) => {
        b.textContent = opcoes[i]![0];
        b.classList.remove("armado");
      });
      armado = botao;
      botao.textContent = `Confirmar: ${texto.toLowerCase()}`;
      botao.classList.add("armado");
    });
    return botao;
  });
  const cancelar = h("button", { type: "button", class: "btn secundario", onclick: fechar }, "Cancelar");
  fundo.addEventListener("click", (e) => e.target === fundo && fechar());
  fundo.addEventListener("keydown", (e) => e.key === "Escape" && fechar());
  fundo.append(
    h("div", { class: "modal" }, h("h2", {}, "Limpar valores"), h("p", { class: "dica" }, "Vale só para o mês aberto. As linhas continuam e dá para desfazer."), ...botoes, cancelar),
  );
  document.body.append(fundo);
  cancelar.focus();
}
