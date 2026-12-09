import { api, ErroApi } from "../api/cliente";
import { aviso, h, limpar } from "./dom";
import { estado } from "./estado";

function dataCurta(iso: string): string {
  const [dia = "", hora = ""] = iso.split("T");
  const [a, m, d] = dia.split("-");
  return `${d}/${m}/${a} ${hora}`;
}

/** Indicador discreto do último backup + botão "Fazer backup agora". */
export function criarBackup() {
  const texto = h("span", { class: "backup-texto" }, "Backup: …");
  const botao = h("button", { type: "button", class: "btn secundario pequeno edita", onclick: () => void agora() }, "Fazer backup agora");
  const el = h("footer", { class: "backup" }, texto, botao);

  async function atualizar() {
    try {
      const s = await api.statusBackup();
      botao.disabled = estado.offline || !s.configurado || !s.acessivel;
      let t = !s.configurado ? "Backup não configurado" : !s.acessivel ? "Pasta de backup inacessível" : s.ultimo_backup ? `Último backup ${dataCurta(s.ultimo_backup)}` : "Ainda sem backup";
      if (s.nuvem === "ok") t += " · nuvem ✓";
      else if (s.nuvem === "erro") t += " · nuvem com erro";
      limpar(texto);
      texto.append(t);
    } catch {
      botao.disabled = true;
      texto.textContent = "Backup: indisponível";
    }
  }

  async function agora() {
    botao.disabled = true;
    try {
      await api.fazerBackup();
      aviso("Backup feito");
    } catch (e) {
      aviso(e instanceof ErroApi ? e.message : "Falha no backup", true);
    }
    await atualizar();
  }

  return { el, atualizar };
}
