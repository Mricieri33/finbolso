/** Tema claro/escuro. Segue o aparelho até a pessoa escolher no botão. */
import { h } from "./dom";

const CHAVE = "finbolso.tema";
type Tema = "claro" | "escuro";

function temaSalvo(): Tema | null {
  try {
    const t = localStorage.getItem(CHAVE);
    return t === "claro" || t === "escuro" ? t : null;
  } catch {
    return null; // armazenamento indisponível
  }
}

const temaAtual = (): Tema => (document.documentElement.dataset.tema === "escuro" ? "escuro" : "claro");

function aplicar(tema: Tema) {
  document.documentElement.dataset.tema = tema;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", tema === "escuro" ? "#0f1115" : "#0f766e");
}

/** Chamar antes de desenhar a tela, para não piscar no tema errado. */
export function iniciarTema(): void {
  aplicar(temaSalvo() ?? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro"));
}

export function botaoTema(): HTMLButtonElement {
  const botao = h("button", { type: "button", class: "btn secundario pequeno" });
  const rotular = () => {
    const escuro = temaAtual() === "escuro";
    botao.textContent = escuro ? "☀️" : "🌙";
    botao.setAttribute("aria-label", escuro ? "Usar tema claro" : "Usar tema escuro");
    botao.title = escuro ? "Tema claro" : "Tema escuro";
  };
  botao.addEventListener("click", () => {
    const novo: Tema = temaAtual() === "escuro" ? "claro" : "escuro";
    aplicar(novo);
    try {
      localStorage.setItem(CHAVE, novo);
    } catch {
      /* vale só até recarregar */
    }
    rotular();
  });
  rotular();
  return botao;
}
