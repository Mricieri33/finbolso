import { formatarBRL, formatarNumero, itensValidos, parseReais, somarCentavos } from "../domain/dinheiro";
import { situacaoParcelas, valorDaParcela, type Parcelamento } from "../domain/parcelas";
import { aviso, h, limpar } from "./dom";

/**
 * Janela ampliada de um valor (saída ou entrada), com calculadora opcional:
 * cada quantia adicionada entra na soma, e o total vai para o campo "Valor".
 * `itens` é o histórico salvo dessas quantias, que pode ser editado.
 * Com `parcelamento`, a janela também calcula a parcela a partir do total da compra
 * e mostra quanto já foi pago.
 */
export function abrirValor(
  titulo: string,
  atual: string,
  itens: number[],
  aoAplicar: (valor: string, itens: number[], parcelamento: Parcelamento) => void,
  parcelamento?: Parcelamento,
): void {
  let parcelas = [...itens];
  const inicial = parcelamento ?? { numero: 0, quantidade: 0, total: 0 };
  const inteiro = (valorInicial: number, exemplo: string) =>
    h("input", { type: "text", inputmode: "numeric", class: "num", value: valorInicial || "", placeholder: exemplo, maxlength: 3, autocomplete: "off" });
  const total = h("input", { type: "text", inputmode: "decimal", class: "num", value: inicial.total ? formatarNumero(inicial.total) : "", placeholder: "0,00", autocomplete: "off" });
  const quantidade = inteiro(inicial.quantidade, "Ex.: 10");
  const numero = inteiro(inicial.numero, "Ex.: 3");
  const situacao = h("p", { class: "situacao", role: "status", hidden: true });
  const campoParcelas = !parcelamento
    ? null
    : h(
        "div",
        { class: "parcelamento" },
        h("label", {}, "Valor total da compra (R$)", total),
        h("div", { class: "lado-a-lado" }, h("label", {}, "Parcela atual", numero), h("label", {}, "Total de parcelas", quantidade)),
      );

  const valor = h("input", { type: "text", inputmode: "decimal", class: "num grande", value: atual, placeholder: "0,00", autocomplete: "off" });
  const parcela = h("input", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00", autocomplete: "off", enterkeyhint: "enter", "aria-label": "Valor a somar" });
  const lista = h("ul", { class: "parcelas", "aria-label": "Valores somados" });
  const somar = h("button", { type: "button", class: "btn" }, "+ Somar");
  const calculadora = h("div", { class: "calculadora", hidden: true }, h("div", { class: "somar" }, parcela, somar), lista);
  const alternar = h("button", { type: "button", class: "btn secundario", "aria-expanded": "false" }, "🧮 Calculadora");
  const cancelar = h("button", { type: "button", class: "btn secundario" }, "Cancelar");
  const excluirParcela = inicial.numero || inicial.total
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
    aoAplicar(atual, itens, { numero: 0, quantidade: 0, total: 0 });
  });

  /** O que está digitado nos campos de parcelamento; null se algum for inválido. */
  function lerParcelamento(): Parcelamento | null {
    const centavos = parseReais(total.value);
    const n = numero.value.trim();
    const q = quantidade.value.trim();
    const inteiros = /^\d{0,3}$/;
    if (centavos === null || !inteiros.test(n) || !inteiros.test(q)) return null;
    return { numero: Number(n), quantidade: Number(q), total: centavos };
  }

  function mostrarSituacao() {
    const p = lerParcelamento();
    const s = p && situacaoParcelas(p);
    situacao.hidden = !s;
    if (s) situacao.textContent = `Já pago: ${formatarBRL(s.pago)} · Falta: ${formatarBRL(s.falta)}`;
  }

  // total ou quantidade mudou: recalcula o valor da parcela
  function recalcular() {
    const p = lerParcelamento();
    if (p && p.total && p.quantidade) {
      valor.value = formatarNumero(valorDaParcela(p.total, p.quantidade));
      valor.setAttribute("aria-invalid", "false");
      parcelas = [];
      renderParcelas();
    }
    mostrarSituacao();
  }
  total.addEventListener("input", recalcular);
  quantidade.addEventListener("input", recalcular);
  numero.addEventListener("input", mostrarSituacao);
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
        const p = lerParcelamento();
        if (!p) return aviso("Confira o total e os números das parcelas.", true);
        if (p.quantidade && p.numero > p.quantidade) return aviso("A parcela atual é maior que o total de parcelas.", true);
        fechar();
        aoAplicar(centavos ? formatarNumero(centavos) : "", itensValidos(parcelas, centavos), p);
      },
    },
    h("h2", {}, titulo),
    campoParcelas,
    h("label", {}, parcelamento ? "Valor da parcela (R$)" : "Valor (R$)", valor),
    situacao,
    alternar,
    calculadora,
    excluirParcela,
    h("div", { class: "botoes" }, h("button", { type: "submit", class: "btn" }, "Aplicar"), cancelar),
  );
  fundo.append(form);
  document.body.append(fundo);
  // com histórico salvo, a calculadora já abre mostrando os lançamentos
  if (parcelas.length) {
    calculadora.hidden = false;
    alternar.setAttribute("aria-expanded", "true");
    renderParcelas();
  }
  mostrarSituacao();
  const primeiro = campoParcelas ? total : valor;
  primeiro.focus();
  primeiro.select();
}
