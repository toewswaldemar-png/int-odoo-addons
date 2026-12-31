import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

// "npm run dev" shows changes at once, with the data of a running Odoo (ODOO_URL in .env.local).
// Only reading is passed on: the plan, and the messages that say it changed.
function devServer(odoo) {
  if (!odoo) throw new Error("Set ODOO_URL in app/.env.local, for example http://localhost:8069");
  return {
    host: true,
    port: 5173,
    strictPort: true,
    proxy: {
      "/int_spielplan/data": { target: odoo, changeOrigin: true },
      "/websocket": { target: odoo, changeOrigin: true, ws: true },
    },
  };
}

// the result of the build is committed to static/app, the server needs no Node
export default defineConfig(({ command, mode }) => ({
  plugins: [react(), tailwindcss()],
  base: command === "serve" ? "/" : "/int_spielplan/static/app/",
  server: command === "serve" ? devServer(loadEnv(mode, import.meta.dirname, "ODOO_").ODOO_URL) : undefined,
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  build: {
    outDir: "../static/app",
    emptyOutDir: true,
    // the page is an Odoo template, so there is no index.html

    rollupOptions: {
      input: "src/main.jsx",
      output: { entryFileNames: "spielplan.js", assetFileNames: (a) => (a.names[0].endsWith(".css") ? "spielplan.css" : "[name][extname]") },
    },
  },
}));
