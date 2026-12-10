import { mesMaisRecente, rotuloMes } from "../domain/calculos";
import { api, aoMudarOffline, aoSessaoExpirar, ErroRede, marcarOffline } from "../api/cliente";
import type { Usuario } from "../domain/tipos";
import { CHAVE_EXPIROU, chaveUltimoMes, limparDadosLocais } from "../sessao";
import { aplicarOperacoes } from "../domain/fila";
import { lerFila, pendentes, sincronizar } from "../sync/fila";
import { criarChat } from "./chat";
import { criarComparacao } from "./comparacao";
import { aviso, h, limpar } from "./dom";
import { estado, type Aba } from "./estado";
import { abrirNovoMes } from "./novoMes";
import { abrirRenomearMes } from "./renomearMes";
import { renderResumo } from "./resumo";
import { criarTabela } from "./tabela";
import { botaoTema } from "./tema";


/** Monta a aplicação dentro de `raiz`. Devolve ganchos usados pelo módulo PWA. */
export function iniciarApp(raiz: HTMLElement, usuario: Usuario) {
  const CHAVE_ULTIMO = chaveUltimoMes(usuario.id);
  const faixaOffline = h("div", { class: "faixa offline", role: "status", hidden: true });
  const slotPwa = h("div", { class: "slot-pwa" }); // avisos/botão do PWA entram aqui
  const botaoInstalar = h("button", { type: "button", class: "btn secundario pequeno", hidden: true, id: "btn-instalar" }, "Instalar app");
  const botaoSair = h("button", { type: "button", class: "btn secundario pequeno", onclick: () => void sair() }, "Sair");
  const seletor = h("select", { "aria-label": "Mês" });
  const anterior = h("button", { type: "button", class: "btn icone", "aria-label": "Mês anterior" }, "◀");
  const proximo = h("button", { type: "button", class: "btn icone", "aria-label": "Mês seguinte" }, "▶");
  const botaoNovo = h("button", { type: "button", class: "btn edita", onclick: () => abrirNovoMes(aoCriarMes) }, "+ Novo mês");
  const botaoRenomear = h("button", { type: "button", class: "btn icone secundario", "aria-label": "Editar mês", title: "Renomear ou excluir mês", onclick: () => void renomear() }, "✎");
  const avisoCopia = h("div", { class: "faixa copia", hidden: true });
  const abaLanc = h("button", { type: "button", role: "tab", onclick: () => mudarAba("lancamentos") }, "Lançamentos");
  const abaComp = h("button", { type: "button", role: "tab", onclick: () => mudarAba("comparacao") }, "Comparação");
  const caixaResumo = h("div", { class: "resumo" });
  const chat = criarChat();
  const tabela = criarTabela(() => { renderResumo(caixaResumo); atualizarFaixa(); }, () => void sincronizarAgora());
  const comparacao = criarComparacao();
  const botaoChat = h(
    "button",
    { type: "button", class: "btn agente", onclick: () => chat.alternar() },
    h("span", {}, "💬 Agente Ricieri"),
    h("small", {}, "Análise inteligente das suas finanças"),
  );
  const msgGeral = h("p", { class: "vazio", hidden: true });

  const painelLanc = h("div", { class: "painel" }, tabela.el, caixaResumo, h("div", { class: "botoes" }, botaoChat), chat.el);
  const painelComp = h("div", { class: "painel", hidden: true }, comparacao.el);

  raiz.append(
    faixaOffline,
    slotPwa,
    h("header", { class: "topo" }, h("h1", {}, "finbolso"), h("div", { class: "topo-acoes" }, h("span", { class: "usuario", title: usuario.email }, usuario.email), botaoTema(), botaoInstalar, botaoSair)),
    h("nav", { class: "meses", "aria-label": "Seletor de mês" }, anterior, seletor, proximo, botaoRenomear, botaoNovo),
    avisoCopia,
    h("div", { class: "abas", role: "tablist" }, abaLanc, abaComp),
    msgGeral,
    painelLanc,
    painelComp,
  );

  // ---- sessão ----
  let confirmouSair = false;
  async function sair() {
    if (estado.offline) return aviso("Sair precisa do servidor. Volte quando estiver online.", true);
    await sincronizarAgora(); // tenta enviar o que está na fila antes de sair
    const n = pendentes();
    if (n > 0 && !confirmouSair) {
      confirmouSair = true;
      window.setTimeout(() => (confirmouSair = false), 6000);
      return aviso(`${n} alteração(ões) não enviada(s) serão perdidas. Toque em Sair de novo para confirmar.`, true);
    }
    try {
      await api.logout();
    } catch {
      return aviso("Não foi possível sair agora.", true);
    }
    await limparDadosLocais(usuario.id); // nada desta conta fica no aparelho
    location.reload();
  }

  let expirando = false;
  aoSessaoExpirar(() => {
    if (expirando) return;
    expirando = true;
    sessionStorage.setItem(CHAVE_EXPIROU, "1");
    window.setTimeout(() => location.reload(), 400); // dá tempo de a edição entrar na fila antes
  });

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
    botaoRenomear.disabled = estado.offline || i < 0;
  }

  function renderAvisoCopia() {
    const d = estado.detalhe;
    const mostrar = !!estado.avisoCopia && d?.ano_mes === estado.avisoCopia.split("|")[0];
    avisoCopia.hidden = !mostrar;
    if (mostrar && d?.copiado_de) avisoCopia.textContent = `Valores copiados de ${rotuloMes(d.copiado_de)}. Revise antes de fechar.`;
  }

  function atualizarFaixa() {
    const n = pendentes();
    const plural = n === 1 ? "alteração pendente" : "alterações pendentes";
    if (estado.offline) {
      faixaOffline.className = "faixa offline";
      faixaOffline.textContent = "Offline — alterações ficam na fila e sincronizam quando o servidor voltar" + (n ? ` (${n} ${plural})` : "");
    } else if (n > 0) {
      faixaOffline.className = "faixa sync";
      faixaOffline.textContent = `${n} ${plural} — sincronizando…`;
    }
    faixaOffline.hidden = !estado.offline && n === 0;
  }

  function aplicarOffline() {
    atualizarFaixa();
    botaoNovo.disabled = estado.offline; // criar mês copia o anterior no servidor
    botaoRenomear.disabled = estado.offline || !estado.mesAtual;
    chat.aplicarOffline();
    tabela.aplicarOffline();
  }

  /** Envia a fila ao servidor (se houver pendência) e avisa o resultado. */
  async function sincronizarAgora() {
    if (pendentes() === 0) return;
    const r = await sincronizar((de, para) => tabela.trocarId(de, para));
    const feitas = r.sincronizadas + r.descartadas;
    if (feitas > 0 && !r.indisponivel && estado.offline) marcarOffline(false); // o servidor respondeu: voltou
    atualizarFaixa();
    tabela.marcarPendentes();
    if (r.sincronizadas > 0 && r.restantes === 0) aviso(`${r.sincronizadas} alteraç${r.sincronizadas === 1 ? "ão sincronizada" : "ões sincronizadas"}`);
    if (r.descartadas > 0) aviso(`${r.descartadas} alteraç${r.descartadas === 1 ? "ão descartada" : "ões descartadas"}: o servidor recusou (conflito)`, true);
  }

  async function abrirMes(anoMes: string) {
    try {
      estado.detalhe = aplicarOperacoes(await api.obterMes(anoMes), lerFila());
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
  }

  async function renomear() {
    const atual = estado.mesAtual;
    if (!atual) return;
    await sincronizarAgora(); // a fila aponta para o nome antigo: precisa estar vazia
    if (pendentes() > 0) return aviso("Espere as alterações sincronizarem antes de renomear.", true);
    abrirRenomearMes(atual, async (mes) => {
      estado.avisoCopia = null;
      estado.meses = await api.listarMeses();
      await abrirMes(mes.ano_mes);
      if (estado.aba === "comparacao") void comparacao.renderizar();
    }, async () => {
      tabela.esquecer(atual);
      estado.avisoCopia = null;
      avisoCopia.hidden = true;
      estado.detalhe = null;
      estado.mesAtual = null;
      await carregar(); // abre o mês mais recente que sobrou
      if (estado.aba === "comparacao") void comparacao.renderizar();
    });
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
  window.addEventListener("online", () => void sincronizarAgora().then(carregar));
  window.setInterval(() => !document.hidden && void sincronizarAgora(), 20_000);
  document.addEventListener("visibilitychange", () => !document.hidden && void sincronizarAgora());

  mudarAba("lancamentos");
  void sincronizarAgora().then(carregar);

  return { slotPwa, botaoInstalar };
}
