/** Helpers mínimos de DOM. Texto sempre via textContent/nós de texto (sem innerHTML). */
type Filho = Node | string | null | false | undefined;
type Attrs = Record<string, unknown>;

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Attrs = {},
  ...filhos: Filho[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v as EventListener);
    else if (k === "class") el.className = String(v);
    else if (k === "value") (el as unknown as HTMLInputElement).value = String(v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const f of filhos) if (f) el.append(f);
  return el;
}

export function limpar(el: Element): void {
  el.replaceChildren();
}

let temporizador: number | undefined;
export function aviso(texto: string, erro = false): void {
  let el = document.getElementById("toast");
  if (!el) {
    el = h("div", { id: "toast", role: "status", "aria-live": "polite" });
    document.body.append(el);
  }
  el.textContent = texto;
  el.className = erro ? "toast erro visivel" : "toast visivel";
  window.clearTimeout(temporizador);
  temporizador = window.setTimeout(() => el?.classList.remove("visivel"), 3500);
}
