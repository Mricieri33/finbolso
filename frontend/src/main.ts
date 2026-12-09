import "./ui/estilos.css";
import { iniciarApp } from "./ui/app";
import { iniciarInstalacao } from "./pwa/instalar";
import { registrarServiceWorker } from "./pwa/registrar";

const raiz = document.getElementById("app");
if (raiz) {
  const { slotPwa, botaoInstalar } = iniciarApp(raiz);
  iniciarInstalacao(botaoInstalar);
  registrarServiceWorker(slotPwa);
}
