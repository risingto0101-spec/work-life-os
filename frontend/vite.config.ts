import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 构建产物输出到 ../web，由 FastAPI 直接托管（单端口部署）
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../web",
    emptyOutDir: true,
    target: "es2017", // 兼容 Win7 上的 Chrome/Edge 80~109
    chunkSizeWarningLimit: 1200,
  },
  server: {
    port: 5180,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8800",
        changeOrigin: true,
      },
    },
  },
});
