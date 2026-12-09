import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

/** Gera dist/sw.js a partir de sw-template.js: versão = hash do build, pré-cache = arquivos do dist. */
function swPlugin(): Plugin {
  let raiz = "";
  let saida = "";
  const listar = (dir: string): string[] =>
    readdirSync(dir).flatMap((n) => {
      const p = join(dir, n);
      return statSync(p).isDirectory() ? listar(p) : [p];
    });
  return {
    name: "finbolso-sw",
    apply: "build",
    configResolved(c) {
      raiz = c.root;
      saida = resolve(c.root, c.build.outDir);
    },
    closeBundle() {
      const arquivos = listar(saida).filter((p) => relative(saida, p) !== "sw.js" && !p.split("/").pop()!.startsWith(".")).sort();
      const hash = createHash("sha1");
      for (const p of arquivos) hash.update(relative(saida, p)).update(readFileSync(p));
      const urls = ["/", ...arquivos.map((p) => "/" + relative(saida, p).split("\\").join("/"))];
      const molde = readFileSync(resolve(raiz, "sw-template.js"), "utf8");
      const sw = molde.replace('"__VERSAO__"', JSON.stringify(hash.digest("hex").slice(0, 10))).replace("= __PRECACHE__;", `= ${JSON.stringify(urls, null, 2)};`);
      writeFileSync(join(saida, "sw.js"), sw);
    },
  };
}

// Em dev, o Vite repassa /api para o backend (caminho relativo, igual em produção).
export default defineConfig({
  plugins: [swPlugin()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist", sourcemap: false },
});
