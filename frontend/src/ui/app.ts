import { mesMaisRecente, rotuloMes } from "../domain/calculos";
import { api, aoMudarOffline, ErroRede } from "../api/cliente";
import { criarBackup } from "./backup";
import { criarChat } from "./chat";
import { criarComparacao } from "./comparacao";
import { aviso, h, limpar } from "./dom";
import { estado, type Aba } from "./estado";
import { abrirNovoMes } from "./novoMes";
import { renderResumo } from "./resumo";
import { criarTabela } from "./tabela";

const CHAVE_ULTIMO = "finbolso.ultimoMes";

/** Monta a aplicação dentro de `raiz`. Devolve ganchos usados pelo módulo PWA. */
export function iniciarApp(raiz: HTMLElement) {
  const faixaOffline = h("div", { class: "faixa offline", role: "status", hidden: true }, "Offline — somente consulta");
  const slotPwa = h("div", { class: "slot-pwa" }); // avisos/botão do PWA entram aqui
  const botaoInstalar = h("button", { type: "button", class: "btn secundario pequeno", hidden: true, id: "btn-instalar" }, "Instalar app");
  const seletor = h("select", { "aria-label": "Mês" });
  const anterior = h("button", { type: "button", class: "btn icone", "aria-label": "Mês anterior" }, "◀");
  const proximo = h("button", { type: "button", class: "btn icone", "aria-label": "Mês seguinte" }, "▶");
  const botaoNovo = h("button", { type: "button", class: "btn edita", onclick: () => abrirNovoMes(aoCriarMes) }, "+ Novo mês");
  const avisoCopia = h("div", { class: "faixa copia", hidden: true });
  const abaLanc = h("button", { type: "button", role: "tab", onclick: () => mudarAba("lancamentos") }, "Lançamentos");
  const abaComp = h("button", { type: "button", role: "tab", onclick: () => mudarAba("comparacao") }, "Comparação");
  const caixaResumo = h("div", { class: "resumo" });
  const chat = criarChat();
  const tabela = criarTabela(() => renderResumo(caixaResumo));
  const comparacao = criarComparacao();
  const backup = criarBackup();
  const botaoAnalisar = h("button", { type: "button", class: "btn", onclick: () => void chat.analisar() }, "Analisar mês");
  const botaoChat = h("button", { type: "button", class: "btn secundario", onclick: () => chat.alternar() }, "💬 Chat");
  const msgGeral = h("p", { class: "vazio", hidden: true });

  const painelLanc = h("div", { class: "painel" }, tabela.el, caixaResumo, h("div", { class: "botoes" }, botaoAnalisar, botaoChat), chat.el);
  const painelComp = h("div", { class: "painel", hidden: true }, comparacao.el);

  raiz.append(
    faixaOffline,
    slotPwa,
    h("header", { class: "topo" }, h("h1", {}, "finbolso"), botaoInstalar),
    h("nav", { class: "meses", "aria-label": "Seletor de mês" }, anterior, seletor, proximo, botaoNovo),
    avisoCopia,
    h("div", { class: "abas", role: "tablist" }, abaLanc, abaComp),
    msgGeral,
    painelLanc,
    painelComp,
    backup.el,
  );

  // ---- ações ----
  function lembrarMes(m: string) {
    try {
      localStorage.setItem(CHAVE_ULTIMO, m);
    } catch {
      /* armazenamento indisponível */
    }
  }
  function mesInicial(): string | null {
    let salvo: string | null = null;
    try {
      salvo = localStorage.getItem(CHAVE_ULTIMO);
    } catch {
      /* ignora */
    }
    return salvo && estado.meses.some((m) => m.ano_mes === salvo) ? salvo : mesMaisRecente(estado.meses);
  }

  function renderSeletor() {
    limpar(seletor);
    for (const m of [...estado.meses].reverse()) {
      seletor.append(h("option", { value: m.ano_mes, selected: m.ano_mes === estado.mesAtual }, rotuloMes(m.ano_mes)));
    }
    const i = estado.meses.findIndex((m) => m.ano_mes === estado.mesAtual);
    anterior.disabled = i <= 0;
    proximo.disabled = i < 0 || i >= estado.meses.length - 1;
  }

  function renderAvisoCopia() {
    const d = estado.detalhe;
    const mostrar = !!estado.avisoCopia && d?.ano_mes === estado.avisoCopia.split("|")[0];
    avisoCopia.hidden = !mostrar;
    if (mostrar && d?.copiado_de) avisoCopia.textContent = `Valores copiados de ${rotuloMes(d.copiado_de)}. Revise antes de fechar.`;
  }

  function aplicarOffline() {
    faixaOffline.hidden = !estado.offline;
    botaoNovo.disabled = estado.offline;
    chat.aplicarOffline();
    botaoAnalisar.disabled = estado.offline || !estado.mesAtual;
    tabela.renderizar();
    void backup.atualizar();
  }

  async function abrirMes(anoMes: string) {
    try {
      estado.detalhe = await api.obterMes(anoMes);
      estado.mesAtual = anoMes;
      lembrarMes(anoMes);
    } catch (e) {
      aviso(e instanceof ErroRede ? "Sem conexão e sem dados em cache deste mês" : "Não foi possível abrir o mês", true);
      return;
    }
    chat.reiniciar();
    renderSeletor();
    renderAvisoCopia();
    tabela.renderizar();
    renderResumo(caixaResumo);
    botaoAnalisar.disabled = estado.offline;
  }

  async function carregar() {
    try {
      estado.meses = await api.listarMeses();
    } catch {
      msgGeral.hidden = false;
      msgGeral.textContent = "Sem conexão com o servidor e nenhum dado em cache ainda.";
      return;
    }
    msgGeral.hidden = estado.meses.length > 0;
    msgGeral.textContent = "Nenhum mês ainda. Toque em “+ Novo mês” para começar.";
    const inicial = mesInicial();
    renderSeletor();
    if (inicial) await abrirMes(inicial);
    else {
      estado.detalhe = null;
      estado.mesAtual = null;
      tabela.renderizar();
      renderResumo(caixaResumo);
    }
  }

  async function aoCriarMes(mes: { ano_mes: string; copiado_de: string | null }) {
    estado.avisoCopia = mes.copiado_de ? `${mes.ano_mes}|${mes.copiado_de}` : null;
    estado.meses = await api.listarMeses();
    msgGeral.hidden = true;
    await abrirMes(mes.ano_mes);
    void backup.atualizar();
  }

  function mudarAba(aba: Aba) {
    estado.aba = aba;
    abaLanc.setAttribute("aria-selected", String(aba === "lancamentos"));
    abaComp.setAttribute("aria-selected", String(aba === "comparacao"));
    painelLanc.hidden = aba !== "lancamentos";
    painelComp.hidden = aba !== "comparacao";
    if (aba === "comparacao") void comparacao.renderizar();
    else comparacao.destruir();
  }

  seletor.addEventListener("change", () => void abrirMes(seletor.value));
  anterior.addEventListener("click", () => {
    const i = estado.meses.findIndex((m) => m.ano_mes === estado.mesAtual);
    const m = estado.meses[i - 1];
    if (m) void abrirMes(m.ano_mes);
  });
  proximo.addEventListener("click", () => {
    const i = estado.meses.findIndex((m) => m.ano_mes === estado.mesAtual);
    const m = estado.meses[i + 1];
    if (m) void abrirMes(m.ano_mes);
  });

  aoMudarOffline((off) => {
    if (off === estado.offline) return;
    estado.offline = off;
    aplicarOffline();
  });
  window.addEventListener("online", () => void carregar());
  window.setInterval(() => !document.hidden && void backup.atualizar(), 60_000);

  mudarAba("lancamentos");
  void carregar().then(() => backup.atualizar());

  return { slotPwa, botaoInstalar };
}
