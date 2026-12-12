import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// El build queda dentro del paquete Python: uvicorn lo sirve sin necesidad de Node.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/troubleshooting_agent/api/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
