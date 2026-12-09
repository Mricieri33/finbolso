/** Fila offline persistida em localStorage e sincronização com o servidor. */
import { api, ehIndisponivel, ehSemSessao, ErroApi, marcarOffline } from "../api/cliente";
import { compactar, ehIdLocal, trocarId, type Operacao } from "../domain/fila";

const PREFIXO = "finbolso.fila.v2.";
let usuarioId: number | null = null;
let emVoo: string | null = null;
let voando: Promise<ResultadoSync> | null = null;
let sequencia = 0;

export interface ResultadoSync {
  sincronizadas: number;
  descartadas: number;
  restantes: number;
  indisponivel: boolean;
  semSessao: boolean;
}

/** A fila é de UMA conta: cada usuário tem a sua, e um usuário nunca envia a fila de outro. */
export function definirUsuarioDaFila(id: number | null): void {
  usuarioId = id;
  localStorage.removeItem("finbolso.fila.v1"); // formato antigo, sem dono
}

const chaveFila = (): string | null => (usuarioId === null ? null : PREFIXO + usuarioId);

/** Apaga a fila de uma conta (ex.: ao trocar de usuário no mesmo aparelho). */
export function apagarFilaDe(id: number): void {
  localStorage.removeItem(PREFIXO + id);
}

export function lerFila(): Operacao[] {
  const chave = chaveFila();
  if (!chave) return [];
  try {
    const bruto: unknown = JSON.parse(localStorage.getItem(chave) ?? "[]");
    return Array.isArray(bruto) ? (bruto as Operacao[]) : [];
  } catch {
    return [];
  }
}

function gravar(fila: Operacao[]): void {
  const chave = chaveFila();
  if (chave) localStorage.setItem(chave, JSON.stringify(fila));
}

export const pendentes = (): number => lerFila().length;

export function enfileirar(op: Operacao): void {
  gravar(compactar(lerFila(), op, emVoo));
}

export function novoId(): string {
  return crypto.randomUUID();
}

/** Id provisório negativo e único para linhas criadas offline. */
export function novoIdLocal(): number {
  return -(Date.now() * 100 + (sequencia++ % 100));
}

function remover(opId: string): void {
  gravar(lerFila().filter((o) => o.opId !== opId));
}

async function enviar(op: Operacao, aoMapearId: (de: number, para: number) => void): Promise<void> {
  if (op.tipo === "criar") {
    const salvo = await api.criarLancamento(op.mes, op.dados, op.chave);
    // Síncrono: troca o id provisório na fila e na tela antes de qualquer outra edição entrar.
    gravar(trocarId(lerFila(), op.idLocal, salvo.id));
    aoMapearId(op.idLocal, salvo.id);
  } else if (op.tipo === "atualizar") {
    if (ehIdLocal(op.id)) throw new ErroApi(404, "linha nunca chegou ao servidor");
    await api.atualizarLancamento(op.mes, op.id, op.dados);
  } else {
    if (ehIdLocal(op.id)) return;
    try {
      await api.excluirLancamento(op.mes, op.id);
    } catch (e) {
      if (!(e instanceof ErroApi && e.status === 404)) throw e; // já não existe: objetivo cumprido
    }
  }
}

async function processar(aoMapearId: (de: number, para: number) => void): Promise<ResultadoSync> {
  const r: ResultadoSync = { sincronizadas: 0, descartadas: 0, restantes: 0, indisponivel: false, semSessao: false };
  for (;;) {
    const op = lerFila()[0];
    if (!op) break;
    emVoo = op.opId;
    try {
      await enviar(op, aoMapearId);
      remover(op.opId);
      r.sincronizadas++;
    } catch (e) {
      if (ehSemSessao(e)) {
        r.semSessao = true; // sessão expirou: mantém a fila e espera o login
        break;
      }
      if (ehIndisponivel(e)) {
        r.indisponivel = true;
        marcarOffline(true);
        break;
      }
      remover(op.opId); // recusada pelo servidor (conflito/validação): descarta e segue
      r.descartadas++;
    } finally {
      emVoo = null;
    }
  }
  r.restantes = pendentes();
  return r;
}

/** Envia a fila em ordem. Uma execução por vez; chamadas simultâneas compartilham o resultado. */
export function sincronizar(aoMapearId: (de: number, para: number) => void): Promise<ResultadoSync> {
  voando ??= processar(aoMapearId).finally(() => {
    voando = null;
  });
  return voando;
}
