/** Registra o service worker e mostra "Nova versão disponível — atualizar". */
import { h } from "../ui/dom";

export function registrarServiceWorker(slot: HTMLElement): void {
  if (!("serviceWorker" in navigator) || !import.meta.env.PROD) return;
  let atualizando = false;

  function mostrarAviso(novo: ServiceWorker) {
    if (slot.querySelector(".update")) return;
    const botao = h("button", { type: "button", class: "btn pequeno" }, "atualizar");
    botao.addEventListener("click", () => {
      atualizando = true;
      novo.postMessage({ tipo: "SKIP_WAITING" });
    });
    slot.append(h("div", { class: "faixa update", role: "status" }, h("span", {}, "Nova versão disponível —"), botao));
  }

  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).then((reg) => {
      if (reg.waiting && navigator.serviceWorker.controller) mostrarAviso(reg.waiting);
      reg.addEventListener("updatefound", () => {
        const novo = reg.installing;
        novo?.addEventListener("statechange", () => {
          if (novo.state === "installed" && navigator.serviceWorker.controller) mostrarAviso(novo);
        });
      });
      window.setInterval(() => void reg.update(), 30 * 60 * 1000);
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden) void reg.update();
      });
    });
    // Recarrega só depois do clique em "atualizar" (não na primeira instalação).
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (atualizando) location.reload();
    });
  });
}
