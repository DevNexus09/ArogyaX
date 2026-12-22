import { createStore } from "./store";

interface InstallPromptEvent extends Event {
  prompt: () => Promise<unknown>;
}

/** Chromium's saved install prompt. Null where not offered (iOS, or already installed). */
export const installPromptStore = createStore<InstallPromptEvent | null>(null);

/** Must run before React renders: the event fires once, early. */
export function captureInstallPrompt(): void {
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    installPromptStore.set(event as InstallPromptEvent);
  });
  window.addEventListener("appinstalled", () => installPromptStore.set(null));
}

export const isIos = () => /iPhone|iPad|iPod/.test(navigator.userAgent);
export const isInstalled = () => window.matchMedia?.("(display-mode: standalone)").matches ?? false;
