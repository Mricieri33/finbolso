import { formatarBRL, formatarNumero, parseReais, somarCentavos } from "../domain/dinheiro";
import { aviso, h, limpar } from "./dom";

/**
 * Janela ampliada de um valor (saída ou entrada), com calculadora opcional:
 * cada quantia adicionada entra na soma, e o total vai para o campo "Valor".
 * Com `numeroParcela` (0 = nenhuma), a janela também pede o número da parcela paga.
 */
export function abrirValor(titulo: string, atual: string, aoAplicar: (valor: string, numeroParcela: number) => void, numeroParcela?: number): void {
  let parcelas: number[] = [];
  const numero = h("input", { type: "text", inputmode: "numeric", class: "num grande", value: numeroParcela || "", placeholder: "Ex.: 3", maxlength: 3, autocomplete: "off" });
  const campoNumero = numeroParcela === undefined ? null : h("label", {}, "Nº da parcela paga", numero);

  const valor = h("input", { type: "text", inputmode: "decimal", class: "num grande", value: atual, placeholder: "0,00", autocomplete: "off" });
  const parcela = h("input", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00", autocomplete: "off", enterkeyhint: "enter", "aria-label": "Valor a somar" });
  const lista = h("ul", { class: "parcelas", "aria-label": "Valores somados" });
  const somar = h("button", { type: "button", class: "btn" }, "+ Somar");
  const calculadora = h("div", { class: "calculadora", hidden: true }, h("div", { class: "somar" }, parcela, somar), lista);
  const alternar = h("button", { type: "button", class: "btn secundario", "aria-expanded": "false" }, "🧮 Calculadora");
  const cancelar = h("button", { type: "button", class: "btn secundario" }, "Cancelar");
  const excluirParcela = numeroParcela
    ? h("button", { type: "button", class: "btn perigo" }, "Excluir parcela")
    : null;
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": titulo });

  const fechar = () => fundo.remove();

  function renderParcelas() {
    limpar(lista);
    parcelas.forEach((centavos, i) => {
      const remover = h("button", { type: "button", class: "btn icone perigo", "aria-label": `Remover ${formatarBRL(centavos)}` }, "✕");
      remover.addEventListener("click", () => {
        parcelas.splice(i, 1);
        const total = somarCentavos(parcelas) ?? 0;
        valor.value = total ? formatarNumero(total) : "";
        renderParcelas();
      });
      lista.append(h("li", {}, h("span", {}, formatarBRL(centavos)), remover));
    });
  }

  /** Soma o que está digitado na calculadora. Devolve false se o texto for inválido. */
  function adicionar(): boolean {
    const nova = parseReais(parcela.value);
    // o valor que já estava no campo vira a primeira parcela
    const base = parcelas.length ? parcelas : [parseReais(valor.value) ?? 0].filter((c) => c > 0);
    const novas = nova ? [...base, nova] : base;
    const total = nova === null ? null : somarCentavos(novas);
    parcela.setAttribute("aria-invalid", String(total === null));
    if (total === null) {
      aviso("Valor inválido. Use números, ex.: 1.234,56", true);
      return false;
    }
    if (!nova) return true;
    parcelas = novas;
    valor.value = formatarNumero(total);
    valor.setAttribute("aria-invalid", "false");
    parcela.value = "";
    renderParcelas();
    return true;
  }

  somar.addEventListener("click", () => {
    adicionar();
    parcela.focus();
  });
  parcela.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    adicionar();
  });
  // valor digitado à mão substitui a soma
  valor.addEventListener("input", () => {
    parcelas = [];
    renderParcelas();
  });
  alternar.addEventListener("click", () => {
    calculadora.hidden = !calculadora.hidden;
    alternar.setAttribute("aria-expanded", String(!calculadora.hidden));
    if (!calculadora.hidden) parcela.focus();
  });
  cancelar.addEventListener("click", fechar);
  // tira só a marcação de parcela; o valor da linha continua como estava
  excluirParcela?.addEventListener("click", () => {
    fechar();
    aoAplicar(atual, 0);
  });
  fundo.addEventListener("click", (e) => e.target === fundo && fechar());
  fundo.addEventListener("keydown", (e) => e.key === "Escape" && fechar());

  const form = h(
    "form",
    {
      class: "modal",
      onsubmit: (e: Event) => {
        e.preventDefault();
        // parcela digitada e ainda não somada também conta
        if (!calculadora.hidden && parcela.value.trim() && !adicionar()) return;
        const centavos = parseReais(valor.value);
        valor.setAttribute("aria-invalid", String(centavos === null));
        if (centavos === null) return aviso("Valor inválido. Use números, ex.: 1.234,56", true);
        const n = numero.value.trim();
        const numeroValido = /^\d{0,3}$/.test(n);
        numero.setAttribute("aria-invalid", String(!numeroValido));
        if (!numeroValido) return aviso("Número da parcela inválido. Use de 1 a 999.", true);
        fechar();
        aoAplicar(centavos ? formatarNumero(centavos) : "", Number(n));
      },
    },
    h("h2", {}, titulo),
    campoNumero,
    h("label", {}, "Valor (R$)", valor),
    alternar,
    calculadora,
    excluirParcela,
    h("div", { class: "botoes" }, h("button", { type: "submit", class: "btn" }, "Aplicar"), cancelar),
  );
  fundo.append(form);
  document.body.append(fundo);
  const primeiro = campoNumero ? numero : valor;
  primeiro.focus();
  primeiro.select();
}
