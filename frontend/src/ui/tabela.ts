import { calcularResumo } from "../domain/calculos";
import { formatarNumero, parseReais } from "../domain/dinheiro";
import { ehIdLocal, idsPendentes } from "../domain/fila";
import type { Lancamento, LancamentoEntrada } from "../domain/tipos";
import { api, ehIndisponivel, ehSemSessao, ErroApi, marcarOffline } from "../api/cliente";
import { enfileirar, lerFila, novoId, novoIdLocal, pendentes } from "../sync/fila";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";
import { abrirValor } from "./valor";

type Linha = HTMLTableRowElement & { cadeia?: Promise<void> };

/**
 * Tabela mensal: Tipo de gasto | Saída | Entrada. Salva cada linha ao sair do campo.
 * Com o servidor no ar e a fila vazia grava direto. Offline (ou com fila pendente) a alteração
 * entra na fila e é aplicada na tela na hora; `sincronizarAgora` envia quando der.
 */
export function criarTabela(aoAlterar: () => void, sincronizarAgora: () => void) {
  const corpo = h("tbody");
  const tabela = h(
    "table",
    { class: "tabela" },
    h("thead", {}, h("tr", {}, h("th", {}, "Categoria"), h("th", {}, "Saída (R$)"), h("th", {}, "Entrada (R$)"), h("th", { class: "parcela" }, "Parcelas"), h("th", { class: "acao" }, ""))),
    corpo,
  );
  const botaoAdd = h("button", { type: "button", class: "btn secundario", onclick: () => adicionarLinha(true) }, "+ Adicionar linha");
  const vazio = h("p", { class: "vazio" });
  const el = h("div", { class: "tabela-wrap" }, tabela, vazio, botaoAdd);

  const campos = (tr: HTMLElement) => [...tr.querySelectorAll<HTMLInputElement>("input")];
  const todosCampos = () => [...corpo.querySelectorAll<HTMLInputElement>("input")];

  function aoTeclar(ev: KeyboardEvent) {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const todos = todosCampos();
    const proximo = todos[todos.indexOf(ev.target as HTMLInputElement) + 1];
    if (proximo) proximo.focus();
    else adicionarLinha(true);
  }

  /** Marca as linhas com alteração ainda não enviada ao servidor. */
  function marcarPendentes() {
    const ids = idsPendentes(lerFila());
    for (const tr of corpo.querySelectorAll<HTMLElement>("tr")) {
      const id = Number(tr.dataset.id);
      const pend = !!tr.dataset.id && (ids.has(id) || ehIdLocal(id));
      tr.classList.toggle("pendente", pend);
      tr.title = pend ? "Aguardando sincronização com o servidor" : "";
    }
  }

  async function gravar(mes: string, id: number | null, dados: LancamentoEntrada, chave: string): Promise<Lancamento> {
    const lista = estado.detalhe!.lancamentos;
    const direto = !estado.offline && pendentes() === 0 && (id === null || !ehIdLocal(id));
    if (direto) {
      try {
        return id === null ? await api.criarLancamento(mes, dados, chave) : await api.atualizarLancamento(mes, id, dados);
      } catch (e) {
        if (!ehIndisponivel(e) && !ehSemSessao(e)) throw e;
        if (ehIndisponivel(e)) marcarOffline(true); // servidor caiu: segue pela fila (sessão expirada também)
      }
    }
    if (id === null) {
      const idLocal = novoIdLocal();
      enfileirar({ tipo: "criar", opId: novoId(), chave, mes, idLocal, dados });
      return { id: idLocal, ordem: lista.reduce((m, l) => Math.max(m, l.ordem), 0) + 1, ...dados };
    }
    enfileirar({ tipo: "atualizar", opId: novoId(), mes, id, dados });
    return { id, ordem: lista.find((l) => l.id === id)?.ordem ?? 0, ...dados };
  }

  async function salvar(tr: Linha): Promise<void> {
    if (!estado.detalhe) return;
    const [cat, sai, ent] = campos(tr) as [HTMLInputElement, HTMLInputElement, HTMLInputElement];
    const saida = parseReais(sai.value);
    const entrada = parseReais(ent.value);
    sai.setAttribute("aria-invalid", String(saida === null));
    ent.setAttribute("aria-invalid", String(entrada === null));
    if (saida === null || entrada === null) return aviso("Valor inválido. Use números, ex.: 1.234,56", true);
    const categoria = cat.value.trim();
    const novo = !tr.dataset.id;
    if (!categoria) {
      const vazia = novo && saida === 0 && entrada === 0;
      cat.setAttribute("aria-invalid", String(!vazia));
      if (!vazia) aviso("Informe a categoria", true);
      return;
    }
    cat.setAttribute("aria-invalid", "false");
    const dados = { categoria, saida_centavos: saida, entrada_centavos: entrada, parcela: Number(tr.dataset.parcela ?? 0) };
    if (novo) tr.dataset.chave ||= novoId(); // mesma chave se a criação for repetida
    try {
      const salvo = await gravar(estado.detalhe.ano_mes, novo ? null : Number(tr.dataset.id), dados, tr.dataset.chave ?? novoId());
      tr.dataset.id = String(salvo.id);
      const lista = estado.detalhe.lancamentos;
      const idx = lista.findIndex((l) => l.id === salvo.id);
      if (idx >= 0) lista[idx] = salvo;
      else lista.push(salvo);
      sai.value = saida ? formatarNumero(saida) : "";
      ent.value = entrada ? formatarNumero(entrada) : "";
      estado.detalhe.resumo = calcularResumo(lista);
      marcarPendentes();
      aoAlterar();
      if (pendentes() > 0) sincronizarAgora();
    } catch (e) {
      aviso(e instanceof ErroApi ? e.message : "Erro ao salvar", true);
    }
  }

  const fila = (tr: Linha) => {
    tr.cadeia = (tr.cadeia ?? Promise.resolve()).then(() => salvar(tr));
  };

  async function excluir(tr: Linha) {
    const d = estado.detalhe;
    if (!d) return;
    const id = Number(tr.dataset.id);
    const mes = d.ano_mes;
    let direto = !estado.offline && pendentes() === 0 && !ehIdLocal(id);
    if (direto) {
      try {
        await api.excluirLancamento(mes, id);
      } catch (e) {
        if (!ehIndisponivel(e) && !ehSemSessao(e)) throw e;
        if (ehIndisponivel(e)) marcarOffline(true);
        direto = false;
      }
    }
    if (!direto) enfileirar({ tipo: "excluir", opId: novoId(), mes, id });
    d.lancamentos = d.lancamentos.filter((x) => x.id !== id);
    d.resumo = calcularResumo(d.lancamentos);
    tr.remove();
    atualizarVazio();
    marcarPendentes();
    aoAlterar();
    if (pendentes() > 0) sincronizarAgora();
  }

  function criarLinha(l: Lancamento | null): Linha {
    const desab = !estado.detalhe;
    const campo = (rotulo: string, valor: string, extra: Record<string, unknown> = {}) =>
      h("input", { "aria-label": rotulo, value: valor, disabled: desab, enterkeyhint: "next", onkeydown: aoTeclar, onchange: () => fila(tr), ...extra });
    const cat = campo("Categoria", l?.categoria ?? "", { type: "text", maxlength: 60, autocomplete: "off", placeholder: "Ex.: Moradia" });
    const sai = campo("Valor da saída", l && l.saida_centavos ? formatarNumero(l.saida_centavos) : "", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00" });
    const ent = campo("Valor da entrada", l && l.entrada_centavos ? formatarNumero(l.entrada_centavos) : "", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00" });
    for (const [input, tipo] of [[sai, "Saída"], [ent, "Entrada"]] as const) {
      input.addEventListener("click", () => {
        input.blur(); // evita o teclado do celular abrir atrás da janela
        const categoria = cat.value.trim();
        abrirValor(categoria ? `${tipo} — ${categoria}` : tipo, input.value, (valor) => {
          if (valor === input.value) return;
          input.value = valor;
          fila(tr);
        });
      });
    }
    const rotuloParcela = (n: number) => (n ? `${n}ª` : "—");
    const par = h("button", { type: "button", class: "btn secundario caixa-parcela", "aria-label": "Parcela paga", disabled: desab }, rotuloParcela(l?.parcela ?? 0));
    par.addEventListener("click", () => {
      const categoria = cat.value.trim();
      abrirValor(
        categoria ? `Parcela — ${categoria}` : "Parcela",
        sai.value, // o valor da parcela é a saída da linha
        (valor, n) => {
          if (valor === sai.value && n === Number(tr.dataset.parcela ?? 0)) return;
          sai.value = valor;
          tr.dataset.parcela = String(n);
          par.textContent = rotuloParcela(n);
          fila(tr);
        },
        Number(tr.dataset.parcela ?? 0),
      );
    });
    const del = h("button", { type: "button", class: "btn icone perigo", "aria-label": "Excluir linha", disabled: desab }, "✕");
    let armado: number | undefined;
    del.addEventListener("click", async () => {
      if (!tr.dataset.id) {
        tr.remove();
        return atualizarVazio();
      }
      if (armado === undefined) {
        del.textContent = "Excluir?";
        del.classList.add("armado");
        armado = window.setTimeout(() => {
          del.textContent = "✕";
          del.classList.remove("armado");
          armado = undefined;
        }, 3000);
        return;
      }
      window.clearTimeout(armado);
      try {
        await excluir(tr);
      } catch (e) {
        aviso(e instanceof ErroApi ? e.message : "Não foi possível excluir", true);
      }
    });
    const tr: Linha = h("tr", l ? { "data-id": l.id, "data-parcela": l.parcela ?? 0 } : {}, h("td", {}, cat), h("td", {}, sai), h("td", {}, ent), h("td", { class: "parcela" }, par), h("td", { class: "acao" }, del));
    return tr;
  }

  function atualizarVazio() {
    vazio.hidden = corpo.children.length > 0;
  }

  function adicionarLinha(foco: boolean) {
    if (!estado.detalhe) return;
    const tr = criarLinha(null);
    corpo.append(tr);
    atualizarVazio();
    if (foco) campos(tr)[0]?.focus();
  }

  /** Só ajusta botão e texto (sem recriar as linhas, para não perder o foco de quem digita). */
  function aplicarOffline() {
    botaoAdd.disabled = !estado.detalhe;
    vazio.textContent = estado.offline
      ? "Sem lançamentos neste mês. Toque em “+ Adicionar linha” (fica na fila até o servidor voltar)."
      : "Sem lançamentos neste mês. Toque em “+ Adicionar linha”.";
  }

  function renderizar() {
    limpar(corpo);
    const d = estado.detalhe;
    if (d) for (const l of d.lancamentos) corpo.append(criarLinha(l));
    aplicarOffline();
    atualizarVazio();
    marcarPendentes();
  }

  /** Depois que o servidor criou a linha, troca o id provisório pelo real (dados e tela). */
  function trocarId(de: number, para: number) {
    for (const tr of corpo.querySelectorAll<HTMLElement>("tr")) if (tr.dataset.id === String(de)) tr.dataset.id = String(para);
    const l = estado.detalhe?.lancamentos.find((x) => x.id === de);
    if (l) l.id = para;
    marcarPendentes();
  }

  return { el, renderizar, aplicarOffline, marcarPendentes, trocarId };
}
