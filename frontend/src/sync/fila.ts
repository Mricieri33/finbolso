/** Fila offline persistida em localStorage e sincronização com o servidor. */
import { api, ehIndisponivel, ErroApi, marcarOffline } from "../api/cliente";
import { compactar, ehIdLocal, trocarId, type Operacao } from "../domain/fila";

const CHAVE = "finbolso.fila.v1";
let emVoo: string | null = null;
let voando: Promise<ResultadoSync> | null = null;
let sequencia = 0;

export interface ResultadoSync {
  sincronizadas: number;
  descartadas: number;
  restantes: number;
  indisponivel: boolean;
}

export function lerFila(): Operacao[] {
  try {
    const bruto: unknown = JSON.parse(localStorage.getItem(CHAVE) ?? "[]");
    return Array.isArray(bruto) ? (bruto as Operacao[]) : [];
  } catch {
    return [];
  }
}

function gravar(fila: Operacao[]): void {
  localStorage.setItem(CHAVE, JSON.stringify(fila));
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
  const r: ResultadoSync = { sincronizadas: 0, descartadas: 0, restantes: 0, indisponivel: false };
  for (;;) {
    const op = lerFila()[0];
    if (!op) break;
    emVoo = op.opId;
    try {
      await enviar(op, aoMapearId);
      remover(op.opId);
      r.sincronizadas++;
    } catch (e) {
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
