import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// A API do grupo fica sob /api/v1. Em desenvolvimento, o Vite repassa as chamadas ao backend local
// (ECONOMIA_API; a demo da entrega usa a API na porta 8010).
const API = process.env.ECONOMIA_API ?? "http://localhost:8001";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api/v1": API },
  },
  build: { outDir: "dist", sourcemap: true },
});
