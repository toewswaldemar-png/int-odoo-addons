import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

// the result is committed to static/app, the server needs no Node
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/int_spielplan/static/app/",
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
});
