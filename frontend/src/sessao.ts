/** Sessão do usuário neste aparelho: quem está logado e o que precisa ser limpo ao trocar/sair. */
import { api, ErroRede } from "./api/cliente";
import type { Usuario } from "./domain/tipos";
import { apagarFilaDe, definirUsuarioDaFila } from "./sync/fila";

const CHAVE_USUARIO = "finbolso.usuario";
export const CHAVE_EXPIROU = "finbolso.expirou";
export const chaveUltimoMes = (uid: number): string => `finbolso.ultimoMes.${uid}`;

export async function verificarSessao(): Promise<{ usuario: Usuario | null; semConexao: boolean }> {
  try {
    return { usuario: await api.eu(), semConexao: false };
  } catch (e) {
    return { usuario: null, semConexao: e instanceof ErroRede };
  }
}

async function apagarCacheDaApi(): Promise<void> {
  if ("caches" in window) await caches.delete("finbolso-api"); // respostas em cache são de UM usuário
}

/** Chamado ao entrar no app. Se a conta mudou neste aparelho, descarta cache e fila da anterior. */
export async function prepararUsuario(u: Usuario): Promise<void> {
  const anterior = Number(localStorage.getItem(CHAVE_USUARIO) ?? 0);
  if (anterior && anterior !== u.id) {
    apagarFilaDe(anterior);
    localStorage.removeItem(chaveUltimoMes(anterior));
    await apagarCacheDaApi();
  }
  localStorage.setItem(CHAVE_USUARIO, String(u.id));
  definirUsuarioDaFila(u.id);
}

/** Saída explícita: nada dessa conta fica no aparelho. */
export async function limparDadosLocais(uid: number): Promise<void> {
  apagarFilaDe(uid);
  localStorage.removeItem(chaveUltimoMes(uid));
  localStorage.removeItem(CHAVE_USUARIO);
  await apagarCacheDaApi();
}
