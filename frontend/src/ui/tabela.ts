import { calcularResumo } from "../domain/calculos";
import { trocarIdNoHistorico, type Passo } from "../domain/desfazer";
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
    h("thead", {}, h("tr", {}, h("th", { class: "arrastar" }, ""), h("th", {}, "Categoria"), h("th", {}, "Saída (R$)"), h("th", {}, "Entrada (R$)"), h("th", { class: "parcela" }, "Parcelas"), h("th", { class: "acao" }, ""))),
    corpo,
  );
  const botaoAdd = h("button", { type: "button", class: "btn secundario", onclick: () => adicionarLinha(true) }, "+ Adicionar linha");
  const botaoDesfazer = h("button", { type: "button", class: "btn secundario", disabled: true, onclick: () => void desfazer() }, "↶ Desfazer");
  const vazio = h("p", { class: "vazio" });
  const el = h("div", { class: "tabela-wrap" }, tabela, vazio, h("div", { class: "botoes" }, botaoAdd, botaoDesfazer));

  // histórico do mês aberto; some ao trocar de mês ou recarregar a página
  let passos: Passo[] = [];
  let mesDosPassos: string | null = null;
  let desfazendo = false;
  const atualizarDesfazer = () => (botaoDesfazer.disabled = desfazendo || passos.length === 0);
  function registrar(p: Passo) {
    passos = [...passos, p].slice(-50);
    atualizarDesfazer();
  }
  const dadosDe = (l: Lancamento): LancamentoEntrada => ({
    categoria: l.categoria, saida_centavos: l.saida_centavos, entrada_centavos: l.entrada_centavos, parcela: l.parcela ?? 0,
  });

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
      const anterior = lista[idx];
      if (anterior) {
        lista[idx] = salvo;
        const antes = dadosDe(anterior);
        if (JSON.stringify(antes) !== JSON.stringify(dadosDe(salvo))) registrar({ tipo: "editou", id: salvo.id, antes });
      } else {
        lista.push(salvo);
        registrar({ tipo: "criou", id: salvo.id });
      }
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

  const linhas = () => [...corpo.querySelectorAll<HTMLElement>("tr")];

  /** Envia ao servidor a ordem que está na tela. Só online e sem alterações na fila. */
  async function salvarOrdem() {
    const d = estado.detalhe;
    if (!d) return;
    const ids = linhas().filter((tr) => tr.dataset.id).map((tr) => Number(tr.dataset.id));
    if (ids.every((id, i) => d.lancamentos[i]?.id === id)) return;
    const antes = d.lancamentos.map((l) => l.id);
    try {
      await api.reordenar(d.ano_mes, ids);
      aplicarOrdem(ids);
      registrar({ tipo: "ordenou", antes });
    } catch (e) {
      aviso(e instanceof ErroApi ? e.message : "Não foi possível mudar a ordem", true);
      renderizar(); // volta para a ordem salva
    }
  }

  function aplicarOrdem(ids: number[]) {
    const d = estado.detalhe!;
    d.lancamentos = ids.flatMap((id, i) => d.lancamentos.filter((l) => l.id === id).map((l) => ({ ...l, ordem: i + 1 })));
  }

  function podeReordenar(): boolean {
    if (!estado.offline && pendentes() === 0) return true;
    aviso("Mudar a ordem precisa do servidor e de tudo sincronizado.", true);
    return false;
  }

  /** Botão de arrastar (toque ou mouse); com o teclado, setas para cima e para baixo. */
  function criarAlca(linha: () => Linha, desab: boolean) {
    const alca = h("button", { type: "button", class: "alca", "aria-label": "Arrastar linha (ou use as setas)", disabled: desab }, "⠿");
    alca.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || !podeReordenar()) return;
      ev.preventDefault();
      const tr = linha();
      tr.classList.add("arrastando");
      // move as outras linhas em volta da arrastada, que assim não perde o toque
      const mover = (e: PointerEvent) => {
        for (;;) {
          const antes = tr.previousElementSibling;
          const depois = tr.nextElementSibling;
          if (antes && e.clientY < antes.getBoundingClientRect().top + antes.clientHeight / 2) tr.after(antes);
          else if (depois && e.clientY > depois.getBoundingClientRect().top + depois.clientHeight / 2) tr.before(depois);
          else break;
        }
      };
      const soltar = () => {
        window.removeEventListener("pointermove", mover);
        window.removeEventListener("pointerup", soltar);
        window.removeEventListener("pointercancel", soltar);
        tr.classList.remove("arrastando");
        void salvarOrdem();
      };
      window.addEventListener("pointermove", mover);
      window.addEventListener("pointerup", soltar);
      window.addEventListener("pointercancel", soltar);
    });
    alca.addEventListener("keydown", (ev) => {
      if (ev.key !== "ArrowUp" && ev.key !== "ArrowDown") return;
      ev.preventDefault();
      if (!podeReordenar()) return;
      const tr = linha();
      const vizinha = ev.key === "ArrowUp" ? tr.previousElementSibling : tr.nextElementSibling;
      if (!vizinha) return;
      if (ev.key === "ArrowUp") tr.after(vizinha);
      else tr.before(vizinha);
      void salvarOrdem();
    });
    return alca;
  }

  /** Apaga no servidor (ou põe na fila) e tira dos dados em memória. */
  async function apagar(mes: string, id: number) {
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
    const d = estado.detalhe!;
    d.lancamentos = d.lancamentos.filter((x) => x.id !== id);
  }

  function aposAlterar() {
    estado.detalhe!.resumo = calcularResumo(estado.detalhe!.lancamentos);
    atualizarVazio();
    marcarPendentes();
    aoAlterar();
    if (pendentes() > 0) sincronizarAgora();
  }

  async function excluir(tr: Linha) {
    const d = estado.detalhe;
    if (!d) return;
    const id = Number(tr.dataset.id);
    const posicao = d.lancamentos.findIndex((l) => l.id === id);
    const linha = d.lancamentos[posicao];
    await apagar(d.ano_mes, id);
    if (linha) registrar({ tipo: "excluiu", id, antes: dadosDe(linha), posicao });
    tr.remove();
    aposAlterar();
  }

  /** Volta a última ação feita neste mês. */
  async function desfazer() {
    if (desfazendo || !estado.detalhe) return;
    desfazendo = true;
    atualizarDesfazer();
    try {
      await Promise.all(linhas().map((tr) => (tr as Linha).cadeia)); // espera o que ainda está salvando
      const d = estado.detalhe;
      const p = passos[passos.length - 1];
      if (!p || (p.tipo === "ordenou" && !podeReordenar())) return;
      const mes = d.ano_mes;
      if (p.tipo === "criou") {
        await apagar(mes, p.id);
        passos.pop();
      } else if (p.tipo === "editou") {
        const salvo = await gravar(mes, p.id, p.antes, novoId());
        d.lancamentos = d.lancamentos.map((l) => (l.id === p.id ? salvo : l));
        passos.pop();
      } else if (p.tipo === "excluiu") {
        const salvo = await gravar(mes, null, p.antes, novoId());
        passos.pop();
        passos = trocarIdNoHistorico(passos, p.id, salvo.id);
        d.lancamentos.splice(p.posicao, 0, salvo);
        // devolve a linha ao lugar; sem servidor ela fica no fim
        if (!estado.offline && pendentes() === 0) {
          const ids = d.lancamentos.map((l) => l.id);
          await api.reordenar(mes, ids);
          aplicarOrdem(ids);
        } else d.lancamentos.push(...d.lancamentos.splice(p.posicao, 1));
      } else {
        // linhas criadas depois da mudança de ordem ficam no fim
        const atuais = d.lancamentos.map((l) => l.id);
        const ids = [...p.antes.filter((id) => atuais.includes(id)), ...atuais.filter((id) => !p.antes.includes(id))];
        await api.reordenar(mes, ids);
        aplicarOrdem(ids);
        passos.pop();
      }
      renderizar();
      aposAlterar();
      aviso("Ação desfeita");
    } catch (e) {
      aviso(e instanceof ErroApi ? e.message : "Não foi possível desfazer", true);
    } finally {
      desfazendo = false;
      atualizarDesfazer();
    }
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
    const tr: Linha = h("tr", l ? { "data-id": l.id, "data-parcela": l.parcela ?? 0 } : {}, h("td", { class: "arrastar" }, criarAlca(() => tr, desab)), h("td", {}, cat), h("td", {}, sai), h("td", {}, ent), h("td", { class: "parcela" }, par), h("td", { class: "acao" }, del));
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
    if ((d?.ano_mes ?? null) !== mesDosPassos) {
      passos = [];
      mesDosPassos = d?.ano_mes ?? null;
      atualizarDesfazer();
    }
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
    passos = trocarIdNoHistorico(passos, de, para);
    marcarPendentes();
  }

  return { el, renderizar, aplicarOffline, marcarPendentes, trocarId };
}
