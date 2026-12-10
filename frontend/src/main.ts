import "./ui/estilos.css";
import { iniciarApp } from "./ui/app";
import { iniciarTema } from "./ui/tema";
import { mostrarLogin } from "./ui/login";
import { iniciarInstalacao } from "./pwa/instalar";
import { registrarServiceWorker } from "./pwa/registrar";
import { prepararUsuario, verificarSessao } from "./sessao";

async function iniciar(raiz: HTMLElement) {
  const { usuario, semConexao } = await verificarSessao();
  if (!usuario) {
    registrarServiceWorker(mostrarLogin(raiz, semConexao));
    return;
  }
  await prepararUsuario(usuario);
  const { slotPwa, botaoInstalar } = iniciarApp(raiz, usuario);
  iniciarInstalacao(botaoInstalar);
  registrarServiceWorker(slotPwa);
}

iniciarTema();
const raiz = document.getElementById("app");
if (raiz) void iniciar(raiz);
