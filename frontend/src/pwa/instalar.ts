/** Botão "Instalar app": beforeinstallprompt (Android/desktop) ou modal de passos (iOS). */
import { h } from "../ui/dom";

interface EventoInstalar extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const jaInstalado = () =>
  window.matchMedia("(display-mode: standalone)").matches ||
  (navigator as Navigator & { standalone?: boolean }).standalone === true;

const ehIOS = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

function modalIOS(): void {
  const fundo = h("div", { class: "modal-fundo", role: "dialog", "aria-modal": "true", "aria-label": "Instalar no iPhone" });
  const fechar = h("button", { type: "button", class: "btn" }, "Entendi");
  fechar.addEventListener("click", () => fundo.remove());
  fundo.addEventListener("click", (e) => e.target === fundo && fundo.remove());
  fundo.append(
    h(
      "div",
      { class: "modal" },
      h("h2", {}, "Instalar no iPhone"),
      h(
        "ol",
        {},
        h("li", {}, "Abra esta página no Safari."),
        h("li", {}, "Toque em Compartilhar (quadrado com seta ⬆︎)."),
        h("li", {}, "Role e toque em “Adicionar à Tela de Início”."),
        h("li", {}, "Toque em “Adicionar”. O ícone “fb” aparece na tela."),
      ),
      fechar,
    ),
  );
  document.body.append(fundo);
}

export function iniciarInstalacao(botao: HTMLButtonElement): void {
  if (jaInstalado()) return void (botao.hidden = true);
  let evento: EventoInstalar | null = null;

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    evento = e as EventoInstalar;
    botao.hidden = false;
  });
  window.addEventListener("appinstalled", () => {
    evento = null;
    botao.hidden = true;
  });
  window.matchMedia("(display-mode: standalone)").addEventListener("change", (e) => {
    if (e.matches) botao.hidden = true;
  });

  if (ehIOS()) botao.hidden = false; // iOS não tem beforeinstallprompt

  botao.addEventListener("click", async () => {
    if (evento) {
      await evento.prompt();
      const r = await evento.userChoice;
      if (r.outcome === "accepted") botao.hidden = true;
      evento = null;
    } else if (ehIOS()) modalIOS();
  });
}
