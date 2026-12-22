import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { Providers } from "../app/providers";
import { AuthProvider } from "../auth/AuthProvider";
import { authStore, restoreSession } from "../auth/session";
import { db } from "../db";
import i18n from "../i18n";
import en from "../i18n/en.json";
import { onlineStore } from "../lib/network";
import { keyStateStore, setPin } from "../security/crypto";
import { idleLockStore, IDLE_LOCK_MS, lockIfIdle, lockNow, markActive } from "../security/idle";
import { syncEngine } from "../sync/engine";
import { localWrite, readRows } from "../sync/repository";
import { envelope, http, HttpResponse, makeUser, PASSWORD, server, url } from "../test/server";
import { setupFakeApi } from "../test/session";

const user = userEvent.setup({ delay: null });

function open(path: string) {
  return render(
    <Providers>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </Providers>,
  );
}
const click = async (name: string) => user.click(await screen.findByRole("button", { name }));
const heading = (name: string) => screen.findByRole("heading", { level: 1, name });
const type = async (label: string, text: string) => {
  const input = await screen.findByLabelText(label);
  await user.clear(input);
  await user.type(input, text);
};

beforeEach(async () => {
  await i18n.changeLanguage("en");
});

describe("logged out", () => {
  const ctx = setupFakeApi({ loggedIn: false });

  it("has a skip link, named navigation and a language switch in the shell", async () => {
    open("/");
    expect(await screen.findByRole("link", { name: en.app.skipToContent })).toHaveAttribute(
      "href",
      "#main",
    );
    const nav = screen.getByRole("navigation", { name: en.nav.label });
    expect(within(nav).getAllByRole("link")).toHaveLength(5);
    expect(within(nav).getByRole("link", { name: en.nav.home })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await click(en.app.switchLanguage);
    expect(document.documentElement.lang).toBe("bn");
    expect(localStorage.getItem("arogyax.lang")).toBe("bn");
  });

  it("sends protected pages to login, then back", async () => {
    ctx.api.put("patient_profiles", "0190aaaa-0000-7000-8000-00000000000e", {
      full_name: "Rahima",
      known_conditions: [],
      allergies: [],
    });
    open("/records/notes");
    await heading(en.auth.login);
    await type(en.auth.email, "rahima@example.com");
    await type(en.auth.password, PASSWORD);
    await click(en.auth.login);
    await heading(en.notes.title);
  });

  it("takes a patient without a profile to onboarding", async () => {
    open("/login");
    await type(en.auth.email, "rahima@example.com");
    await type(en.auth.password, PASSWORD);
    await click(en.auth.login);
    await heading(en.onboarding.profile);
  });

  it("login: validates, and explains a refusal", async () => {
    open("/login");
    await click(en.auth.login);
    expect(await screen.findByText(en.errors.email)).toBeInTheDocument();
    expect(screen.getByText(en.errors.required)).toBeInTheDocument();
    await type(en.auth.email, "rahima@example.com");
    await type(en.auth.password, "wrong-password");
    await click(en.auth.login);
    expect(await screen.findByText(en.errors.login)).toBeInTheDocument();
  });

  it("register: validates, maps server errors, then confirms", async () => {
    let answer = () => envelope(409, "conflict", "Email is already registered");
    let sent: unknown;
    server.use(
      http.post(url("/auth/register"), async ({ request }) => {
        sent = await request.json();
        return answer();
      }),
    );
    open("/register");
    await type(en.auth.email, "new@example.com");
    await type(en.auth.password, "short");
    await type(en.auth.passwordRepeat, "other");
    await click(en.auth.register);
    expect(await screen.findByText("Use at least 10 characters")).toBeInTheDocument();
    expect(screen.getByText(en.errors.passwordRepeat)).toBeInTheDocument();
    expect(sent).toBeUndefined();

    await type(en.auth.password, "password123");
    await type(en.auth.passwordRepeat, "password123");
    await click(en.auth.register);
    expect(await screen.findByText(en.errors.emailTaken)).toBeInTheDocument();
    expect(sent).toEqual({ email: "new@example.com", password: "password123", locale: "en" });

    answer = () =>
      envelope(422, "validation_error", "x", [
        { loc: ["body"], msg: "Value error, Password is too common", type: "value_error" },
      ]);
    await click(en.auth.register);
    expect(await screen.findByText(en.errors.passwordCommon)).toBeInTheDocument();

    answer = () => HttpResponse.json(makeUser(), { status: 201 }) as never;
    await click(en.auth.register);
    await heading(en.auth.checkEmail);
  });

  it("verify-email: good, bad and missing token", async () => {
    server.use(
      http.post(url("/auth/verify-email"), async ({ request }) =>
        ((await request.json()) as { token: string }).token === "good"
          ? HttpResponse.json(makeUser())
          : envelope(400, "http_400", "Invalid or expired token"),
      ),
    );
    const first = open("/verify-email?token=good");
    expect(await screen.findByText(en.auth.verified)).toBeInTheDocument();
    first.unmount();
    const second = open("/verify-email?token=bad");
    expect(await screen.findByText(en.errors.badLink)).toBeInTheDocument();
    second.unmount();
    open("/verify-email");
    expect(await screen.findByText(en.errors.badLink)).toBeInTheDocument();
  });

  it("forgot and reset password", async () => {
    let reset: unknown;
    server.use(
      http.post(url("/auth/forgot-password"), () => new HttpResponse(null, { status: 202 })),
      http.post(url("/auth/reset-password"), async ({ request }) => {
        reset = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const first = open("/forgot-password");
    await type(en.auth.email, "rahima@example.com");
    await click(en.auth.sendReset);
    expect(await screen.findByText(en.auth.resetSent)).toBeInTheDocument();
    first.unmount();

    open("/reset-password?token=abc");
    await type(en.auth.newPassword, "a-new-password-1");
    await type(en.auth.passwordRepeat, "a-new-password-1");
    await click(en.auth.resetTitle);
    expect(await screen.findByText(en.auth.resetDone)).toBeInTheDocument();
    expect(reset).toEqual({ token: "abc", new_password: "a-new-password-1" });
  });
});

describe("logged in", () => {
  const ctx = setupFakeApi();
  const consents = [
    {
      kind: "online_ai",
      granted: false,
      text_version: null,
      at: null,
      text: { version: 3, locale: "en", body: "**Use the AI**\n\n- One point" },
    },
    { kind: "voice_server", granted: false, text_version: null, at: null, text: null },
  ];
  const PROFILE = {
    full_name: "Rahima",
    date_of_birth: "1990-06-15",
    sex: "female" as const,
    height_cm: 160,
    weight_kg: 80,
    known_conditions: [],
    allergies: [],
    preferred_reply_script: "mirror" as const,
  };

  beforeEach(() => {
    server.use(http.get(url("/me/consents"), () => HttpResponse.json(consents)));
    server.use(http.get(url("/me/sessions"), () => HttpResponse.json([])));
  });

  it("onboarding: validates, saves locally, records consent, finishes", async () => {
    let posted: unknown;
    server.use(
      http.post(url("/me/consents"), async ({ request }) => {
        posted = await request.json();
        return HttpResponse.json(consents[0], { status: 201 });
      }),
    );
    open("/onboarding");
    await type(en.profile.full_name, "Rahima");
    await type(en.profile.phone, "12345");
    await type(en.profile.height_cm, "5");
    await click(en.common.next);
    expect(await screen.findByText(en.errors.phone)).toBeInTheDocument();
    expect(screen.getByText(en.errors.height)).toBeInTheDocument();
    expect(await db.profile.count()).toBe(0);

    await type(en.profile.phone, "০১৭১২৩৪৫৬৭৮");
    await type(en.profile.height_cm, "160");
    await type(en.profile.allergies, "penicillin, dust");
    await click(en.common.next);
    await heading(en.onboarding.consents);
    expect((await readRows("patient_profiles"))[0]).toMatchObject({
      full_name: "Rahima",
      phone: "+8801712345678",
      height_cm: 160,
      allergies: ["penicillin", "dust"],
    });

    expect(await screen.findByText("Use the AI")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: en.consents.voice_server })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: en.consents.online_ai }));
    await waitFor(() =>
      expect(posted).toEqual({ kind: "online_ai", granted: true, text_version: 3 }),
    );
    await click(en.common.next);
    await heading(en.onboarding.done);
  });

  it("profile: shows BMI, edits, and offers a choice on conflict", async () => {
    const id = await localWrite("patient_profiles", PROFILE);
    open("/profile");
    expect(await screen.findByText("31.3")).toBeInTheDocument();
    expect(await screen.findByText(en.sync.status.synced)).toBeInTheDocument();

    ctx.api.put("patient_profiles", id, { district: "Sylhet" });
    await click(en.common.edit);
    await type(en.profile.district, "Khulna");
    await click(en.common.save);
    const dialog = await screen.findByRole("dialog", { name: en.profile.conflictTitle });
    expect(within(dialog).getByText("Khulna")).toBeInTheDocument();
    expect(within(dialog).getByText("Sylhet")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: en.conflicts.keepMine }));
    await waitFor(() => expect(ctx.api.rows.get(id)?.row.district).toBe("Khulna"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("notes: create, edit, delete", async () => {
    open("/records/notes");
    await user.click(await screen.findByRole("link", { name: en.notes.new }));
    await click(en.common.save);
    expect(await screen.findByText(en.errors.required)).toBeInTheDocument();
    await type(en.notes.noteTitle, "Ask about sleep");
    await type(en.notes.tags, "visit");
    await click(en.common.save);
    await user.click(await screen.findByRole("link", { name: "Ask about sleep" }));
    await type(en.notes.body, "three weeks now");
    await click(en.common.save);
    await heading(en.notes.title);
    expect(await screen.findByText("three weeks now")).toBeInTheDocument();

    await user.click(await screen.findByRole("link", { name: "Ask about sleep" }));
    await click(en.common.delete);
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: en.common.delete }));
    expect(await screen.findByText(en.notes.empty)).toBeInTheDocument();
  });

  it("conflicts page: merges two versions of a note", async () => {
    const id = await localWrite("personal_notes", { title: "N", body: "a", tags: [] });
    await syncEngine.syncNow();
    ctx.api.put("personal_notes", id, { body: "phone text" });
    await localWrite("personal_notes", { id, body: "laptop text" });
    await syncEngine.syncNow();
    open("/conflicts");
    await click(en.conflicts.merge);
    expect(screen.getByLabelText(en.conflicts.mergedText)).toHaveValue("laptop text\n\nphone text");
    await type(en.conflicts.mergedText, "both");
    await click(en.conflicts.saveMerged);
    expect(await screen.findByText(en.conflicts.none)).toBeInTheDocument();
    await waitFor(() => expect(ctx.api.rows.get(id)?.row.body).toBe("both"));
  });

  it("diagnostics: outbox, retry, and a clock warning", async () => {
    ctx.api.reject = () => "invalid:title";
    server.use(
      http.get(url("/sync/status"), () =>
        HttpResponse.json({
          server_time: new Date(Date.now() - 20 * 60_000).toISOString(),
          latest_seq: 0,
        }),
      ),
    );
    await localWrite("personal_notes", { title: "x", body: "secret text", tags: [] });
    open("/more/sync");
    expect(await screen.findByText("invalid:title")).toBeInTheDocument();
    expect(screen.queryByText("secret text")).not.toBeInTheDocument();
    expect(await screen.findByText(/20 minutes ahead/)).toBeInTheDocument();
    ctx.api.reject = null;
    await click(en.diagnostics.retryFailed);
    expect(await screen.findByText(en.diagnostics.outboxEmpty)).toBeInTheDocument();
  });

  it("settings: ends a session, sets a PIN, warns before losing work on logout", async () => {
    let ended = "";
    server.use(
      http.get(url("/me/sessions"), () =>
        HttpResponse.json([
          {
            family_id: "f1",
            device_label: "Old phone",
            created_at: "2026-12-01T00:00:00Z",
            last_used_at: "2026-12-02T00:00:00Z",
          },
        ]),
      ),
      http.delete(url("/me/sessions/:id"), ({ params }) => {
        ended = String(params.id);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    open("/settings");
    await click(`${en.settings.endSession}: Old phone`);
    await waitFor(() => expect(ended).toBe("f1"));

    await type(en.pin.new, "123");
    await click(en.pin.set);
    expect(await screen.findByText("Use at least 6 digits")).toBeInTheDocument();
    await type(en.pin.new, "482913");
    await type(en.pin.repeat, "482913");
    await click(en.pin.set);
    expect(await screen.findByRole("button", { name: en.pin.change })).toBeInTheDocument();

    onlineStore.set(false);
    await localWrite("personal_notes", { title: "unsynced", body: "", tags: [] });
    await click(en.auth.logout);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/not synced yet: 1/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: en.auth.logout }));
    await heading(en.auth.login);
    expect(await db.personal_notes.count()).toBe(0);
  });

  it("hides /admin from patients and shows it to reviewers", async () => {
    const first = open("/admin");
    expect(await screen.findByText(en.auth.noAccess)).toBeInTheDocument();
    first.unmount();
    await db.session.update("current", { user: makeUser({ role: "reviewer" }) });
    open("/admin");
    await heading(en.admin.title);
  });

  it("idle without a PIN: password online, one tap offline", async () => {
    open("/more");
    await heading(en.nav.more);
    markActive(Date.now() - IDLE_LOCK_MS);
    expect(lockIfIdle()).toBe(true);
    await heading(en.lock.title);
    await type(en.auth.password, "wrong");
    await click(en.lock.unlock);
    expect(await screen.findByText(en.lock.wrongPassword)).toBeInTheDocument();
    await type(en.auth.password, PASSWORD);
    await click(en.lock.unlock);
    await heading(en.nav.more);

    markActive(Date.now() - IDLE_LOCK_MS);
    lockIfIdle();
    onlineStore.set(false);
    await click(en.lock.continue);
    await heading(en.nav.more);
  });

  it("idle with a PIN: forgets the key until the PIN is entered", async () => {
    await setPin("482913");
    open("/more");
    await unlock();
    markActive(Date.now() - IDLE_LOCK_MS);
    lockIfIdle();
    await heading(en.lock.title);
    expect(keyStateStore.get()).toBe("locked");
    await type(en.lock.pin, "000000");
    await click(en.lock.unlock);
    expect(await screen.findByText(en.lock.wrongPin)).toBeInTheDocument();
    await unlock();
    expect(authStore.get().status).toBe("signedIn");
  });

  it("accepts the PIN typed with Bangla digits", async () => {
    await setPin("482913");
    open("/more");
    await type(en.lock.pin, "৪৮২৯১৩");
    await click(en.lock.unlock);
    await heading(en.nav.more);
  });

  it("stays locked by 'Lock now' when the page is reloaded without a PIN", async () => {
    const page = open("/more");
    await heading(en.nav.more);
    lockNow();
    await heading(en.lock.title);
    page.unmount();
    idleLockStore.set(false); // a reload forgets everything in memory
    await restoreSession();
    open("/more");
    await heading(en.lock.title);
  });

  it.each([null, "482913"])("keeps a half-written note through the lock (PIN: %s)", async (pin) => {
    const id = await localWrite("personal_notes", { title: "Visit", body: "old", tags: [] });
    if (pin) {
      await setPin(pin);
      await restoreSession();
    }
    open(`/records/notes/${id}`);
    if (pin) {
      await type(en.lock.pin, pin);
      await click(en.lock.unlock);
    }
    await type(en.notes.body, "half written");
    await waitForDraft();
    lockNow();
    await heading(en.lock.title);
    expect(document.body.innerHTML).not.toContain("half written");
    onlineStore.set(false);
    if (pin) await type(en.lock.pin, pin);
    await click(pin ? en.lock.unlock : en.lock.continue);
    await waitFor(() => expect(screen.getByLabelText(en.notes.body)).toHaveValue("half written"));

    // Leaving the page on purpose still drops it.
    await user.click(screen.getByRole("link", { name: en.common.cancel }));
    await user.click(await screen.findByRole("link", { name: "Visit" }));
    expect(await screen.findByLabelText(en.notes.body)).toHaveValue("old");
  });

  it("keeps a half-edited profile through the lock", async () => {
    await localWrite("patient_profiles", {
      ...{ full_name: "Rahima", date_of_birth: null, sex: "female", height_cm: null },
      ...{ weight_kg: null, district: null, phone: null, emergency_contact_name: null },
      ...{ emergency_contact_phone: null, known_conditions: [], allergies: [] },
      preferred_reply_script: "mirror",
    });
    open("/profile");
    await click(en.common.edit);
    await type(en.profile.district, "Sylhet");
    await waitForDraft();
    lockNow();
    await heading(en.lock.title);
    onlineStore.set(false);
    await click(en.lock.continue);
    await waitFor(() => expect(screen.getByLabelText(en.profile.district)).toHaveValue("Sylhet"));
  });

  it("asks before another account's login deletes unsynced work", async () => {
    await localWrite("personal_notes", { title: "unsynced", body: "", tags: [] });
    await db.session.update("current", { refreshToken: null });
    await restoreSession();
    ctx.api.users.push(makeUser({ id: "other", email: "karim@example.com" }));
    open("/login");
    await type(en.auth.email, "karim@example.com");
    await type(en.auth.password, PASSWORD);
    await click(en.auth.login);
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: en.common.cancel }));
    expect(await db.outbox.count()).toBe(1);
    expect(authStore.get().status).toBe("signedOut");

    await click(en.auth.login);
    await click(en.auth.otherAccountConfirm);
    await waitFor(() => expect(authStore.get().status).toBe("signedIn"));
    expect(await db.outbox.count()).toBe(0);
  });

  /** Drafts are encrypted in the background after each keystroke. */
  const waitForDraft = () => new Promise((resolve) => setTimeout(resolve, 50));

  async function unlock() {
    await type(en.lock.pin, "482913");
    await click(en.lock.unlock);
    await heading(en.nav.more);
  }
});
