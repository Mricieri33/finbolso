import { calcularResumo } from "../domain/calculos";
import { formatarNumero, parseReais } from "../domain/dinheiro";
import type { Lancamento } from "../domain/tipos";
import { api, ErroApi, ErroRede } from "../api/cliente";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";

type Linha = HTMLTableRowElement & { cadeia?: Promise<void> };

/** Tabela mensal: Tipo de gasto | Saída | Entrada. Salva cada linha ao sair do campo. */
export function criarTabela(aoAlterar: () => void) {
  const corpo = h("tbody");
  const tabela = h(
    "table",
    { class: "tabela" },
    h("thead", {}, h("tr", {}, h("th", {}, "Categoria"), h("th", {}, "Saída (R$)"), h("th", {}, "Entrada (R$)"), h("th", { class: "acao" }, ""))),
    corpo,
  );
  const botaoAdd = h("button", { type: "button", class: "btn secundario edita", onclick: () => adicionarLinha(true) }, "+ Adicionar linha");
  const vazio = h("p", { class: "vazio" }, "Sem lançamentos neste mês. Toque em “+ Adicionar linha”.");
  const el = h("div", { class: "tabela-wrap" }, tabela, vazio, botaoAdd);

  function campos(tr: HTMLElement): HTMLInputElement[] {
    return [...tr.querySelectorAll<HTMLInputElement>("input")];
  }

  function todosCampos(): HTMLInputElement[] {
    return [...corpo.querySelectorAll<HTMLInputElement>("input")];
  }

  function aoTeclar(ev: KeyboardEvent) {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const todos = todosCampos();
    const i = todos.indexOf(ev.target as HTMLInputElement);
    const proximo = todos[i + 1];
    if (proximo) proximo.focus();
    else adicionarLinha(true);
  }

  async function salvar(tr: Linha): Promise<void> {
    if (estado.offline || !estado.detalhe) return;
    const [cat, sai, ent] = campos(tr) as [HTMLInputElement, HTMLInputElement, HTMLInputElement];
    const saida = parseReais(sai.value);
    const entrada = parseReais(ent.value);
    sai.setAttribute("aria-invalid", String(saida === null));
    ent.setAttribute("aria-invalid", String(entrada === null));
    if (saida === null || entrada === null) return aviso("Valor inválido. Use números, ex.: 1.234,56", true);
    const categoria = cat.value.trim();
    const novo = !tr.dataset.id;
    if (!categoria) {
      cat.setAttribute("aria-invalid", String(!(novo && saida === 0 && entrada === 0)));
      if (!(novo && saida === 0 && entrada === 0)) aviso("Informe a categoria", true);
      return;
    }
    cat.setAttribute("aria-invalid", "false");
    const dados = { categoria, saida_centavos: saida, entrada_centavos: entrada };
    const mes = estado.detalhe.ano_mes;
    try {
      const salvo: Lancamento = novo
        ? await api.criarLancamento(mes, dados)
        : await api.atualizarLancamento(mes, Number(tr.dataset.id), dados);
      tr.dataset.id = String(salvo.id);
      const lista = estado.detalhe.lancamentos;
      const idx = lista.findIndex((l) => l.id === salvo.id);
      if (idx >= 0) lista[idx] = salvo;
      else lista.push(salvo);
      sai.value = saida ? formatarNumero(saida) : "";
      ent.value = entrada ? formatarNumero(entrada) : "";
      estado.detalhe.resumo = calcularResumo(lista);
      aoAlterar();
    } catch (e) {
      aviso(e instanceof ErroRede ? "Sem conexão: não salvou" : e instanceof ErroApi ? e.message : "Erro ao salvar", true);
    }
  }

  function fila(tr: Linha) {
    tr.cadeia = (tr.cadeia ?? Promise.resolve()).then(() => salvar(tr));
  }

  function criarLinha(l: Lancamento | null): Linha {
    const desab = estado.offline;
    const campo = (rotulo: string, valor: string, extra: Record<string, unknown> = {}) =>
      h("input", { "aria-label": rotulo, value: valor, disabled: desab, enterkeyhint: "next", onkeydown: aoTeclar, onchange: () => fila(tr), ...extra });
    const cat = campo("Categoria", l?.categoria ?? "", { type: "text", maxlength: 60, autocomplete: "off", placeholder: "Ex.: Moradia" });
    const sai = campo("Valor da saída", l && l.saida_centavos ? formatarNumero(l.saida_centavos) : "", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00" });
    const ent = campo("Valor da entrada", l && l.entrada_centavos ? formatarNumero(l.entrada_centavos) : "", { type: "text", inputmode: "decimal", class: "num", placeholder: "0,00" });
    const del = h("button", { type: "button", class: "btn icone perigo edita", "aria-label": "Excluir linha", disabled: desab }, "✕");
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
        const id = Number(tr.dataset.id);
        await api.excluirLancamento(estado.detalhe!.ano_mes, id);
        estado.detalhe!.lancamentos = estado.detalhe!.lancamentos.filter((x) => x.id !== id);
        estado.detalhe!.resumo = calcularResumo(estado.detalhe!.lancamentos);
        tr.remove();
        atualizarVazio();
        aoAlterar();
      } catch (e) {
        aviso(e instanceof ErroApi ? e.message : "Não foi possível excluir", true);
      }
    });
    const tr: Linha = h("tr", l ? { "data-id": l.id } : {}, h("td", {}, cat), h("td", {}, sai), h("td", {}, ent), h("td", { class: "acao" }, del));
    return tr;
  }

  function atualizarVazio() {
    vazio.hidden = corpo.children.length > 0;
  }

  function adicionarLinha(foco: boolean) {
    if (estado.offline || !estado.detalhe) return;
    const tr = criarLinha(null);
    corpo.append(tr);
    atualizarVazio();
    if (foco) campos(tr)[0]?.focus();
  }

  function renderizar() {
    limpar(corpo);
    const d = estado.detalhe;
    if (d) for (const l of d.lancamentos) corpo.append(criarLinha(l));
    botaoAdd.disabled = estado.offline || !d;
    vazio.textContent = estado.offline ? "Sem lançamentos neste mês." : "Sem lançamentos neste mês. Toque em “+ Adicionar linha”.";
    atualizarVazio();
  }

  return { el, renderizar };
}
