/** Cliente HTTP tipado. Sempre caminhos relativos (/api/...). */
import type {
  ComparacaoMes, Lancamento, LancamentoEntrada, Mes, MesDetalhe, RespostaChat, StatusBackup,
} from "../domain/tipos";

/** Sem conexão com o servidor. */
export class ErroRede extends Error {
  constructor() {
    super("Sem conexão com o servidor");
  }
}

export class ErroApi extends Error {
  constructor(public status: number, mensagem: string) {
    super(mensagem);
  }
}

type OuvinteOffline = (offline: boolean) => void;
let ouvinte: OuvinteOffline = () => {};

/** Avisa quando a resposta veio do cache do service worker (modo offline). */
export function aoMudarOffline(fn: OuvinteOffline): void {
  ouvinte = fn;
}

async function requisitar<T>(metodo: string, url: string, corpo?: unknown): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: metodo,
      headers: corpo === undefined ? undefined : { "Content-Type": "application/json" },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
    });
  } catch {
    if (metodo === "GET") ouvinte(true);
    throw new ErroRede();
  }
  if (metodo === "GET") ouvinte(resp.headers.get("X-Finbolso-Cache") === "1");
  if (!resp.ok) {
    let msg = `Erro ${resp.status}`;
    try {
      const j = (await resp.json()) as { detail?: unknown };
      if (typeof j.detail === "string") msg = j.detail;
    } catch {
      /* corpo sem JSON */
    }
    throw new ErroApi(resp.status, msg);
  }
  return resp.status === 204 ? (undefined as T) : ((await resp.json()) as T);
}

const base = (anoMes: string) => `/api/meses/${encodeURIComponent(anoMes)}`;

export const api = {
  listarMeses: () => requisitar<Mes[]>("GET", "/api/meses"),
  criarMes: (anoMes: string) => requisitar<Mes>("POST", "/api/meses", { ano_mes: anoMes }),
  obterMes: (anoMes: string) => requisitar<MesDetalhe>("GET", base(anoMes)),
  criarLancamento: (anoMes: string, l: LancamentoEntrada) =>
    requisitar<Lancamento>("POST", `${base(anoMes)}/lancamentos`, l),
  atualizarLancamento: (anoMes: string, id: number, l: LancamentoEntrada) =>
    requisitar<Lancamento>("PUT", `${base(anoMes)}/lancamentos/${id}`, l),
  excluirLancamento: (anoMes: string, id: number) =>
    requisitar<void>("DELETE", `${base(anoMes)}/lancamentos/${id}`),
  comparacao: () => requisitar<ComparacaoMes[]>("GET", "/api/comparacao"),
  conversar: (anoMes: string, mensagem: string, sobraPct: number) =>
    requisitar<RespostaChat>("POST", `${base(anoMes)}/chat`, { mensagem, sobra_pct: sobraPct }),
  analisar: (anoMes: string, sobraPct: number) =>
    requisitar<RespostaChat>("POST", `${base(anoMes)}/analise`, { sobra_pct: sobraPct }),
  statusBackup: () => requisitar<StatusBackup>("GET", "/api/backup/status"),
  fazerBackup: () => requisitar<StatusBackup & { arquivo: string }>("POST", "/api/backup"),
};
