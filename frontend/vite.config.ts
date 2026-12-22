import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

// The app and the API share one origin in dev and in `vite preview`, so no CORS, and a phone behind
// the tunnel (make share) needs only one URL. ws: WebSocket upgrades too.
const proxy = {
  "/api": { target: process.env.API_PROXY_TARGET ?? "http://localhost:8000", ws: true },
};

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // injectManifest: src/sw/sw.ts holds our own logic (Background Sync, later push).
      strategies: "injectManifest",
      srcDir: "src/sw",
      filename: "sw.ts",
      registerType: "prompt",
      injectRegister: false, // registered by src/components/UpdatePrompt.tsx
      injectManifest: { globPatterns: ["**/*.{js,css,html,woff2,svg,png,ico}"] },
      manifest: {
        name: "ArogyaX",
        short_name: "ArogyaX",
        description: "ইন্টারনেট না থাকলেও আপনার স্বাস্থ্যের তথ্য এক জায়গায়।",
        lang: "bn",
        start_url: "/",
        display: "standalone",
        theme_color: "#0f766e",
        background_color: "#f7faf9",
        icons: [
          { src: "pwa-192x192.png", sizes: "192x192", type: "image/png" },
          { src: "pwa-512x512.png", sizes: "512x512", type: "image/png" },
          {
            src: "maskable-icon-512x512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
      },
    }),
  ],
  server: { proxy, allowedHosts: [".trycloudflare.com"] },
  preview: { proxy },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}", "scripts/**/*.test.ts"],
    // Node's fetch cannot resolve relative URLs, so tests get an absolute API origin.
    env: { VITE_API_BASE_URL: "http://localhost:3000" },
  },
});
