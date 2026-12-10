/** Cliente HTTP tipado. Sempre caminhos relativos (/api/...). */
import type {
  ComparacaoMes, Excluido, Lancamento, LancamentoEntrada, Mes, MesDetalhe, RespostaChat, Usuario,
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

type OuvinteSessao = () => void;
let aoExpirar: OuvinteSessao = () => {};

/** Avisa quando o servidor responde 401 fora das rotas de login (sessão ausente ou expirada). */
export function aoSessaoExpirar(fn: OuvinteSessao): void {
  aoExpirar = fn;
}

/** 401 = sem sessão. Não é "servidor fora": a fila offline deve ser mantida. */
export function ehSemSessao(e: unknown): boolean {
  return e instanceof ErroApi && e.status === 401;
}

/** Força o estado offline (ex.: uma escrita falhou por falta de servidor). */
export function marcarOffline(offline: boolean): void {
  ouvinte(offline);
}

/** Erro de "servidor indisponível": sem rede ou 5xx (ex.: 502 do tailscale serve com o backend parado). */
export function ehIndisponivel(e: unknown): boolean {
  return e instanceof ErroRede || (e instanceof ErroApi && e.status >= 500);
}

async function requisitar<T>(metodo: string, url: string, corpo?: unknown): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: metodo,
      credentials: "same-origin",
      // X-Finbolso: proteção anti-CSRF exigida pelo backend nas escritas (força preflight de CORS)
      headers: corpo === undefined ? { "X-Finbolso": "1" } : { "Content-Type": "application/json", "X-Finbolso": "1" },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
    });
  } catch {
    if (metodo === "GET") ouvinte(true);
    throw new ErroRede();
  }
  if (metodo === "GET") ouvinte(resp.headers.get("X-Finbolso-Cache") === "1");
  if (resp.status === 401 && !url.startsWith("/api/auth/")) aoExpirar();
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
  eu: () => requisitar<Usuario>("GET", "/api/auth/eu"),
  login: (email: string, senha: string) => requisitar<Usuario>("POST", "/api/auth/login", { email, senha }),
  cadastro: (convite: string, email: string, senha: string) =>
    requisitar<Usuario>("POST", "/api/auth/cadastro", { convite, email, senha }),
  logout: () => requisitar<void>("POST", "/api/auth/logout"),
  listarMeses: () => requisitar<Mes[]>("GET", "/api/meses"),
  criarMes: (anoMes: string) => requisitar<Mes>("POST", "/api/meses", { ano_mes: anoMes }),
  renomearMes: (anoMes: string, novo: string) => requisitar<Mes>("PUT", base(anoMes), { ano_mes: novo }),
  excluirMes: (anoMes: string) => requisitar<void>("DELETE", base(anoMes)),
  mesesExcluidos: () => requisitar<string[]>("GET", "/api/meses-excluidos"),
  obterMes: (anoMes: string) => requisitar<MesDetalhe>("GET", base(anoMes)),
  /** `chave` torna a criação idempotente: reenviar a mesma chave não duplica a linha. */
  criarLancamento: (anoMes: string, l: LancamentoEntrada, chave?: string) =>
    requisitar<Lancamento>("POST", `${base(anoMes)}/lancamentos`, chave ? { ...l, chave_cliente: chave } : l),
  atualizarLancamento: (anoMes: string, id: number, l: LancamentoEntrada) =>
    requisitar<Lancamento>("PUT", `${base(anoMes)}/lancamentos/${id}`, l),
  excluirLancamento: (anoMes: string, id: number) =>
    requisitar<void>("DELETE", `${base(anoMes)}/lancamentos/${id}`),
  reordenar: (anoMes: string, ids: number[]) => requisitar<void>("PUT", `${base(anoMes)}/ordem`, { ids }),
  listarExcluidos: (anoMes: string) => requisitar<Excluido[]>("GET", `${base(anoMes)}/excluidos`),
  restaurar: (anoMes: string, id: number) => requisitar<Lancamento>("POST", `${base(anoMes)}/excluidos/${id}/restaurar`),
  comparacao: () => requisitar<ComparacaoMes[]>("GET", "/api/comparacao"),
  conversar: (anoMes: string, mensagem: string, sobraPct: number) =>
    requisitar<RespostaChat>("POST", `${base(anoMes)}/chat`, { mensagem, sobra_pct: sobraPct }),
  analisar: (anoMes: string, sobraPct: number) =>
    requisitar<RespostaChat>("POST", `${base(anoMes)}/analise`, { sobra_pct: sobraPct }),
};
