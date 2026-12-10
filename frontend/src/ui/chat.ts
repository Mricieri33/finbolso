import { api, ErroApi, ErroRede } from "../api/cliente";
import type { RespostaChat } from "../domain/tipos";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";

const ATALHOS = ["analisar mês", "onde cortar", "maior gasto", "sobra", "comparar"];

/** Painel do chatbot: regras locais; perguntas livres vão à IA externa se o servidor tiver chave. */
export function criarChat() {
  const lista = h("div", { class: "chat-lista", role: "log", "aria-live": "polite" });
  const pct = h("input", { type: "text", inputmode: "decimal", class: "num pct", value: "10", "aria-label": "Porcentagem da renda que quero guardar no mês" });
  const campo = h("input", { type: "text", placeholder: "Pergunte ao Agente Ricieri…", maxlength: 300, "aria-label": "Mensagem" });
  const enviar = h("button", { type: "submit", class: "btn" }, "Enviar");
  const atalhos = ATALHOS.map((a) => h("button", { type: "button", class: "chip", onclick: () => perguntar(a) }, a));
  const form = h("form", { class: "chat-form", onsubmit: (e: Event) => { e.preventDefault(); const t = campo.value.trim(); campo.value = ""; if (t) void perguntar(t); } }, campo, enviar);
  const dicas = h(
    "details",
    { class: "dicas" },
    h("summary", {}, "Como usar"),
    h(
      "ul",
      {},
      h("li", {}, "Toque num atalho acima para uma resposta rápida sobre o mês aberto."),
      h("li", {}, "Ajuste quanto quer guardar e toque em \"onde cortar\" para ver onde reduzir."),
      h("li", {}, "Ou escreva do seu jeito: \"gastei mais com mercado do que em outubro?\", \"em qual mês sobrou mais?\", \"como posso economizar no lazer?\""),
      h("li", {}, "O agente só consulta: ele não cria nem altera lançamentos."),
    ),
  );
  const el = h(
    "section",
    { class: "chat", hidden: true, "aria-label": "Agente Ricieri" },
    dicas,
    h("div", { class: "chips" }, ...atalhos),
    h("label", { class: "alvo" }, "Quero guardar ", pct, " % do que ganho"),
    lista,
    form,
  );

  function sobraPct(): number {
    const n = Number(pct.value.replace(",", "."));
    return Number.isFinite(n) && n >= 0 && n <= 100 ? n : 10;
  }

  function bolha(texto: string, quem: "eu" | "bot", rodape?: string) {
    lista.append(h("div", { class: `bolha ${quem}` }, texto, rodape ? h("small", { class: "fonte" }, rodape) : null));
    lista.scrollTop = lista.scrollHeight;
  }

  async function executar(rotuloUsuario: string, chamada: (mes: string) => Promise<RespostaChat>) {
    if (!estado.mesAtual) return;
    if (estado.offline) return aviso("Offline — o Agente Ricieri precisa do servidor", true);
    abrir();
    bolha(rotuloUsuario, "eu");
    try {
      const r = await chamada(estado.mesAtual);
      bolha(r.resposta, "bot", r.fonte === "ia" ? "Resposta de IA externa (Google Gemini). Confira os valores." : (r.aviso ?? undefined));
    } catch (e) {
      bolha(e instanceof ErroRede ? "Sem conexão com o servidor." : e instanceof ErroApi ? e.message : "Erro inesperado.", "bot");
    }
  }

  function perguntar(msg: string) {
    return executar(msg, (mes) => api.conversar(mes, msg, sobraPct()));
  }
  function abrir() {
    el.hidden = false;
  }
  function alternar() {
    el.hidden = !el.hidden;
  }
  function reiniciar() {
    limpar(lista);
  }
  function aplicarOffline() {
    for (const c of [campo, enviar, pct, ...atalhos]) c.disabled = estado.offline;
  }

  return { el, alternar, reiniciar, aplicarOffline };
}
