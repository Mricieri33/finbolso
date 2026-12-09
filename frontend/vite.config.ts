import { defineConfig } from "vite";

// Em dev, o Vite repassa /api para o backend (caminho relativo, igual em produção).
export default defineConfig({
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  build: { outDir: "dist", sourcemap: false },
});
