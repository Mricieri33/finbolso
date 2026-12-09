import { Chart, registerables } from "chart.js";
import { rotuloMes, totaisPorCategoria } from "../domain/calculos";
import { formatarBRL } from "../domain/dinheiro";
import { api } from "../api/cliente";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";

Chart.register(...registerables);

const CORES = ["#0f766e", "#2563eb", "#d97706", "#9333ea", "#dc2626", "#0891b2", "#65a30d", "#db2777", "#4b5563", "#ca8a04"];

/** Aba "Comparação mensal": barras (entradas x saídas), linha (saldo) e pizza (categorias do mês). */
export function criarComparacao() {
  const graficos: Chart[] = [];
  const el = h("section", { class: "comparacao" });

  function canvas(titulo: string): { bloco: HTMLElement; cv: HTMLCanvasElement } {
    const cv = h("canvas", { role: "img", "aria-label": titulo });
    return { bloco: h("figure", { class: "grafico" }, h("figcaption", {}, titulo), h("div", { class: "caixa" }, cv)), cv };
  }

  function destruir() {
    while (graficos.length) graficos.pop()?.destroy();
  }

  const eixoBRL = { ticks: { callback: (v: string | number) => formatarBRL(Number(v)) } };
  const dica = { callbacks: { label: (c: { dataset: { label?: string }; parsed: { y: number | null } }) => `${c.dataset.label ?? ""}: ${formatarBRL(c.parsed.y ?? 0)}` } };

  async function renderizar() {
    destruir();
    limpar(el);
    let dados;
    try {
      dados = await api.comparacao();
    } catch {
      el.append(h("p", { class: "vazio" }, "Não foi possível carregar a comparação."));
      return;
    }
    if (dados.length < 1) {
      el.append(h("p", { class: "vazio" }, "Crie ao menos um mês para ver os gráficos."));
      return;
    }
    if (dados.length < 2) el.append(h("p", { class: "dica" }, "Com 2 ou mais meses a comparação fica mais útil."));
    const rotulos = dados.map((d) => d.ano_mes);

    const b = canvas("Entradas x saídas por mês");
    const l = canvas("Saldo por mês");
    el.append(b.bloco, l.bloco);
    graficos.push(
      new Chart(b.cv, {
        type: "bar",
        data: {
          labels: rotulos,
          datasets: [
            { label: "Entradas", data: dados.map((d) => d.total_entradas), backgroundColor: "#0f766e" },
            { label: "Saídas", data: dados.map((d) => d.total_saidas), backgroundColor: "#dc2626" },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: eixoBRL }, plugins: { tooltip: dica } },
      }),
      new Chart(l.cv, {
        type: "line",
        data: { labels: rotulos, datasets: [{ label: "Saldo", data: dados.map((d) => d.saldo), borderColor: "#2563eb", backgroundColor: "#2563eb", tension: 0.25 }] },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: eixoBRL }, plugins: { tooltip: dica } },
      }),
    );

    // Pizza: categorias de saída do mês escolhido.
    const seletor = h("select", { "aria-label": "Mês da pizza" }, ...rotulos.slice().reverse().map((m) => h("option", { value: m, selected: m === estado.mesAtual }, rotuloMes(m))));
    const p = canvas("Categorias de saída do mês");
    const topo = h("div", { class: "pizza-topo" }, seletor);
    el.append(h("div", { class: "pizza" }, topo, p.bloco));
    let pizza: Chart | null = null;
    async function desenharPizza(mes: string) {
      pizza?.destroy();
      try {
        const cats = totaisPorCategoria((await api.obterMes(mes)).lancamentos);
        if (!cats.length) return aviso("Esse mês não tem saídas", true);
        pizza = new Chart(p.cv, {
          type: "pie",
          data: { labels: cats.map((c) => c.categoria), datasets: [{ data: cats.map((c) => c.centavos), backgroundColor: cats.map((_, i) => CORES[i % CORES.length]) }] },
          options: { responsive: true, maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (c) => `${c.label}: ${formatarBRL(Number(c.parsed))}` } } } },
        });
        graficos.push(pizza);
      } catch {
        aviso("Não foi possível carregar o mês", true);
      }
    }
    seletor.addEventListener("change", () => void desenharPizza(seletor.value));
    await desenharPizza(seletor.value);
  }

  return { el, renderizar, destruir };
}
