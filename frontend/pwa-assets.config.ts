// Regenerate the icons in public/ after changing the logo: pnpm icons
import { defineConfig, minimal2023Preset } from "@vite-pwa/assets-generator/config";

export default defineConfig({
  preset: {
    ...minimal2023Preset,
    // iOS and maskable icons have no transparency: fill with the brand colour.
    maskable: {
      ...minimal2023Preset.maskable,
      resizeOptions: { background: "#0f766e", fit: "contain" },
    },
    apple: { ...minimal2023Preset.apple, resizeOptions: { background: "#0f766e", fit: "contain" } },
  },
  images: ["public/logo.svg"],
});
