import { api, ErroApi, ErroRede } from "../api/cliente";
import type { RespostaChat } from "../domain/tipos";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";

const ATALHOS = ["onde cortar", "maior gasto", "sobra", "comparar"];

/** Painel do chatbot: regras locais; perguntas livres vão à IA externa se o servidor tiver chave. */
export function criarChat() {
  const lista = h("div", { class: "chat-lista", role: "log", "aria-live": "polite" });
  const pct = h("input", { type: "text", inputmode: "decimal", class: "num pct", value: "10", "aria-label": "Sobra alvo em porcentagem" });
  const campo = h("input", { type: "text", placeholder: "Pergunte: onde cortar, maior gasto…", maxlength: 300, "aria-label": "Mensagem" });
  const enviar = h("button", { type: "submit", class: "btn" }, "Enviar");
  const atalhos = ATALHOS.map((a) => h("button", { type: "button", class: "chip", onclick: () => perguntar(a) }, a));
  const form = h("form", { class: "chat-form", onsubmit: (e: Event) => { e.preventDefault(); const t = campo.value.trim(); campo.value = ""; if (t) void perguntar(t); } }, campo, enviar);
  const el = h(
    "section",
    { class: "chat", hidden: true, "aria-label": "Chat de análise" },
    h("div", { class: "chips" }, ...atalhos),
    h("label", { class: "alvo" }, "Sobra alvo ", pct, " %"),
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
    if (estado.offline) return aviso("Offline — o chat precisa do servidor", true);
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
  function analisar() {
    return executar("Analisar mês", (mes) => api.analisar(mes, sobraPct()));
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

  return { el, analisar, alternar, reiniciar, aplicarOffline };
}
