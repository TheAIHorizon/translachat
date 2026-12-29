import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "0.0.0.0",
    port: 5400,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8400", changeOrigin: true },
      "/health": { target: "http://127.0.0.1:8400", changeOrigin: true },
      "/ws": {
        target: "ws://127.0.0.1:8400",
        changeOrigin: true,
        ws: true,
      },
      "/yjs": {
        target: "ws://127.0.0.1:1234",
        changeOrigin: true,
        ws: true,
        rewrite: (p) => p.replace(/^\/yjs/, ""),
      },
    },
  },
});
