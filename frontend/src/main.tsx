import "./index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import App from "./App";
import { Providers } from "./app/providers";
import { AuthProvider } from "./auth/AuthProvider";
import { UpdatePrompt } from "./components/UpdatePrompt";
import { captureInstallPrompt } from "./lib/install";

captureInstallPrompt();

const root = document.getElementById("root");
if (!root) throw new Error("#root element missing in index.html");

createRoot(root).render(
  <StrictMode>
    <Providers>
      <UpdatePrompt />
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </Providers>
  </StrictMode>,
);
