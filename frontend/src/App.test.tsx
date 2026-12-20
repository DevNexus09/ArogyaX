import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "./App";
import { Providers } from "./app/providers";
import i18n from "./i18n";
import bn from "./i18n/bn.json";
import en from "./i18n/en.json";

function renderApp() {
  return render(
    <Providers>
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>
    </Providers>,
  );
}

describe("App", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("bn");
  });

  it("shows the app name in Bangla by default", () => {
    renderApp();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(bn.app.name);
    expect(document.documentElement.lang).toBe("bn");
  });

  it("shows the app name in English after switching language", async () => {
    renderApp();
    await userEvent.click(screen.getByRole("button", { name: bn.app.switchLanguage }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(en.app.name);
    expect(document.documentElement.lang).toBe("en");
  });
});
