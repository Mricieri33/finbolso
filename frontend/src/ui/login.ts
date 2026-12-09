import { api, ErroApi, ErroRede } from "../api/cliente";
import { CHAVE_EXPIROU } from "../sessao";
import { h, limpar } from "./dom";

/** Tela de entrada: login e criação de conta por convite. Devolve o slot onde o PWA mostra avisos. */
export function mostrarLogin(raiz: HTMLElement, semConexao: boolean): HTMLElement {
  limpar(raiz);
  const expirou = sessionStorage.getItem(CHAVE_EXPIROU) === "1";
  sessionStorage.removeItem(CHAVE_EXPIROU);
  let modo: "entrar" | "cadastro" = "entrar";

  const erro = h("p", { class: "erro", role: "alert", hidden: true });
  const email = h("input", { id: "f-email", type: "email", inputmode: "email", autocomplete: "username", required: true, maxlength: 254 });
  const senha = h("input", { id: "f-senha", type: "password", autocomplete: "current-password", required: true, maxlength: 128 });
  const convite = h("input", { id: "f-convite", type: "text", autocomplete: "off", autocapitalize: "off", spellcheck: "false", maxlength: 64 });
  const blocoConvite = h("label", { for: "f-convite", hidden: true }, "Código do convite", convite);
  const dicaSenha = h("p", { class: "dica", hidden: true }, "Mínimo de 10 caracteres.");
  const enviar = h("button", { type: "submit", class: "btn" }, "Entrar");
  const abaEntrar = h("button", { type: "button", role: "tab" }, "Entrar");
  const abaCadastro = h("button", { type: "button", role: "tab" }, "Criar conta");
  const slotPwa = h("div", { class: "slot-pwa" });

  function mostrarErro(msg: string) {
    erro.hidden = false;
    erro.textContent = msg;
  }

  function trocar(novo: "entrar" | "cadastro") {
    modo = novo;
    const cad = novo === "cadastro";
    abaEntrar.setAttribute("aria-selected", String(!cad));
    abaCadastro.setAttribute("aria-selected", String(cad));
    blocoConvite.hidden = !cad;
    dicaSenha.hidden = !cad;
    senha.setAttribute("autocomplete", cad ? "new-password" : "current-password");
    enviar.textContent = cad ? "Criar conta" : "Entrar";
    erro.hidden = true;
  }
  abaEntrar.addEventListener("click", () => trocar("entrar"));
  abaCadastro.addEventListener("click", () => trocar("cadastro"));

  const form = h(
    "form",
    {
      class: "login-form",
      onsubmit: async (e: Event) => {
        e.preventDefault();
        erro.hidden = true;
        enviar.disabled = true;
        try {
          if (modo === "entrar") await api.login(email.value, senha.value);
          else await api.cadastro(convite.value.trim(), email.value, senha.value);
          location.reload(); // recarrega já logado: estado limpo e dados do usuário certo
        } catch (err) {
          mostrarErro(err instanceof ErroRede ? "Sem conexão com o servidor." : err instanceof ErroApi ? err.message : "Erro inesperado.");
          enviar.disabled = false;
          senha.value = "";
        }
      },
    },
    h("label", { for: "f-email" }, "E-mail", email),
    h("label", { for: "f-senha" }, "Senha", senha),
    dicaSenha,
    blocoConvite,
    erro,
    enviar,
  );

  raiz.append(
    slotPwa,
    h(
      "main",
      { class: "login" },
      h("h1", {}, "finbolso"),
      expirou ? h("div", { class: "faixa copia", role: "status" }, "Sua sessão expirou. Entre de novo. Alterações pendentes neste aparelho ficam guardadas.") : null,
      semConexao ? h("div", { class: "faixa offline", role: "status" }, "Sem conexão com o servidor. É preciso estar online para entrar.") : null,
      h("div", { class: "abas", role: "tablist" }, abaEntrar, abaCadastro),
      form,
      h("p", { class: "dica" }, "Para criar uma conta é preciso um código de convite, gerado por quem administra o app."),
    ),
  );
  trocar("entrar");
  return slotPwa;
}
