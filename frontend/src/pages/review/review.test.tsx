import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../App";
import { Providers } from "../../app/providers";
import { AuthProvider } from "../../auth/AuthProvider";
import { db, type User } from "../../db";
import i18n from "../../i18n";
import en from "../../i18n/en.json";
import { onlineStore } from "../../lib/network";
import { envelope, http, HttpResponse, makeUser, server, url } from "../../test/server";
import { setupFakeApi } from "../../test/session";
import type { ReviewItem } from "./api";

const user = userEvent.setup({ delay: null });
const DOCTOR = makeUser({ role: "reviewer", full_name: "Dr Rahman", bmdc_reg_no: "A-12345" });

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

function item(type: ReviewItem["item_type"], key: string, body: object): ReviewItem {
  return {
    id: `id-${key}`,
    item_type: type,
    item_key: key,
    status: "in_review",
    current: { id: `v-${key}`, hash: "h", body: { ...body }, created_at: "", source_commit: null },
    latest_decision: null,
    previous_approved: null,
    sources: [],
  };
}
const symptom = (code: string, label: string) =>
  item("symptom", code, { code, label_en: label, label_bn: `বাংলা ${label}` });
const template = (id: string, text: string) =>
  item("template", id, {
    id,
    purpose: "P",
    slots: [],
    max_chars: 99,
    text: { bn: `বাংলা ${text}`, en: text, banglish: `bl ${text}` },
  });

let items: ReviewItem[];
let decisions: { version: string; body: unknown }[];

// The app restores its user from the local database.
const signIn = (who: User) => db.session.update("current", { user: who });

// jsdom has none. New Chromium returns a promise, which an effect must not return as its cleanup.
window.scrollTo = vi.fn(() => Promise.resolve());

describe("content review", () => {
  setupFakeApi();

  beforeEach(async () => {
    await i18n.changeLanguage("en");
    await signIn(DOCTOR);
    decisions = [];
    items = [
      symptom("SYM_CHEST_PAIN", "Chest pain"),
      symptom("SYM_COLD_SWEAT", "Cold sweat"),
      template("go_now", "Go to hospital now."),
      template("q_sweat", "Do you sweat?"),
      item("safety_rule", "RF_HEART", {
        id: "RF_HEART",
        severity: "emergency",
        action: "call_999",
        template_id: "go_now",
        description_en: "Possible heart attack",
        when: { all: [{ symptom: "SYM_CHEST_PAIN" }, { symptom: "SYM_COLD_SWEAT" }] },
      }),
      item("workflow", "demo", {
        id: "demo",
        title: "Demo",
        entry: { any_n: { n: 1, symptoms: ["SYM_CHEST_PAIN"] } },
        slots: [
          {
            id: "sweat",
            type: "bool",
            sources: ["answer"],
            question_template_id: "q_sweat",
            required: true,
          },
        ],
        missing_required_template_id: "go_now",
        out_of_range_template_id: "go_now",
        cooldown_hours: 24,
      }),
      {
        ...item("guidance", "fever.en", {
          frontmatter: { title_en: "Fever" },
          lang: "en",
          markdown: "## Overview\nFever is common. <!-- src: WHO: Fever -->\n- drink water",
        }),
        sources: [{ name: "WHO: Fever", url: "https://www.who.int/", accessed: "2026-12-01" }],
      },
    ];
    server.use(
      http.get(url("/review/queue"), () =>
        HttpResponse.json(
          items.map(({ id, item_type, item_key, status, current }) => ({
            id,
            item_type,
            item_key,
            status,
            version_id: current.id,
          })),
        ),
      ),
      http.get(url("/review/items/:id"), ({ params }) => {
        const found = items.find((i) => i.id === params.id);
        return found ? HttpResponse.json(found) : envelope(404, "not_found", "Item not found");
      }),
      http.post(url("/review/versions/:id/decision"), async ({ params, request }) => {
        const body = (await request.json()) as { decision: "approved"; comment: string };
        decisions.push({ version: String(params.id), body });
        const index = items.findIndex((i) => i.current.id === params.id);
        const next: ReviewItem = {
          ...(items[index] as ReviewItem),
          status: body.decision,
          latest_decision: {
            ...body,
            reviewer_name: "Dr Rahman",
            reviewer_bmdc_no: "A-12345",
            decided_at: "2026-12-23T06:00:00Z",
          },
        };
        items[index] = next;
        return HttpResponse.json(next);
      }),
    );
  });

  it("queue: tabs per type with counts, and a status filter", async () => {
    (items[0] as ReviewItem).status = "approved";
    open("/admin/review");
    const tabs = await screen.findByRole("navigation", { name: en.review.types });
    expect(within(tabs).getByRole("link", { name: "Symptoms 1" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "SYM_COLD_SWEAT" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "SYM_CHEST_PAIN" })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(en.review.status), "approved");
    expect(await screen.findByRole("link", { name: "SYM_CHEST_PAIN" })).toBeInTheDocument();
    await user.click(within(tabs).getByRole("link", { name: "Templates 0" }));
    expect(await screen.findByText(en.review.empty)).toBeInTheDocument();
  });

  it("rule: a sentence with real labels and the text the patient will see", async () => {
    open("/admin/review/items/id-RF_HEART");
    expect(
      await screen.findByText(
        "IF chest pain is present AND cold sweat is present THEN emergency → call 999",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Go to hospital now.")).toBeInTheDocument();
    expect(screen.getByText("bl Go to hospital now.")).toBeInTheDocument();
  });

  it("rule: cannot be approved while something it uses cannot be shown", async () => {
    items = items.filter((i) => i.item_key !== "go_now");
    open("/admin/review/items/id-RF_HEART");
    expect(await screen.findByText(/template:go_now/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: en.review.approve })).not.toBeInTheDocument();
  });

  it("workflow: the questions in order", async () => {
    open("/admin/review/items/id-demo");
    expect(await screen.findByText("Do you sweat?")).toBeInTheDocument();
    expect(screen.getByText(/at least 1 of: Chest pain/)).toBeInTheDocument();
  });

  it("guidance: rendered, with sources and small source tags", async () => {
    open("/admin/review/items/id-fever.en");
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "WHO: Fever" })).toHaveAttribute(
      "href",
      "https://www.who.int/",
    );
    expect(screen.getByText("Fever is common.")).toBeInTheDocument();
    expect(screen.queryByText(/<!--/)).not.toBeInTheDocument();
  });

  it("shows what changed since the last approved version", async () => {
    const rule = items[2] as ReviewItem;
    rule.previous_approved = {
      ...rule.current,
      id: "old",
      body: { ...rule.current.body, text: { bn: "x", en: "Go to hospital today.", banglish: "y" } },
    };
    open("/admin/review/items/id-go_now");
    const changes = await screen.findByRole("region", { name: en.review.changes });
    expect(within(changes).getByText("today.", { selector: "del" })).toBeInTheDocument();
    expect(within(changes).getByText("now.", { selector: "ins" })).toBeInTheDocument();
  });

  it("approves with the keyboard, on the version shown, and offers the next item", async () => {
    open("/admin/review/items/id-SYM_CHEST_PAIN");
    const approve = await screen.findByRole("button", { name: en.review.approve });
    expect(screen.getByText(/Dr Rahman.*A-12345/)).toBeInTheDocument();
    approve.focus();
    await user.keyboard("{Enter}");
    await waitFor(() =>
      expect(decisions).toEqual([
        { version: "v-SYM_CHEST_PAIN", body: { decision: "approved", comment: "" } },
      ]),
    );
    await user.click(await screen.findByRole("link", { name: en.review.next }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "SYM_COLD_SWEAT" }),
    ).toBeInTheDocument();
  });

  it("asks for a comment before requesting changes", async () => {
    open("/admin/review/items/id-SYM_CHEST_PAIN");
    await user.click(await screen.findByRole("button", { name: en.review.requestChanges }));
    expect(await screen.findByText(en.review.commentRequired)).toBeInTheDocument();
    expect(decisions).toEqual([]);
    await user.type(screen.getByLabelText(en.review.comment), "Wrong label");
    await user.click(screen.getByRole("button", { name: en.review.requestChanges }));
    await waitFor(() => expect(decisions).toHaveLength(1));
    expect(decisions[0]?.body).toEqual({ decision: "changes_requested", comment: "Wrong label" });
    expect(await screen.findByText("Wrong label", { selector: "p" })).toBeInTheDocument();
  });

  it("keeps the comment and explains when the decision is refused", async () => {
    server.use(
      http.post(url("/review/versions/:id/decision"), () =>
        envelope(409, "conflict", "This is no longer the current version"),
      ),
    );
    open("/admin/review/items/id-SYM_CHEST_PAIN");
    await user.type(await screen.findByLabelText(en.review.comment), "Note");
    await user.click(screen.getByRole("button", { name: en.review.approve }));
    expect(await screen.findByText(/no longer the current version/)).toBeInTheDocument();
    expect(screen.getByLabelText(en.review.comment)).toHaveValue("Note");
  });

  it.each([
    ["an admin", makeUser({ role: "admin" }), en.review.readOnly],
    ["a reviewer without a BMDC number", makeUser({ role: "reviewer" }), en.review.noIdentity],
  ])("%s can read but not decide", async (_, who, message) => {
    await signIn(who);
    open("/admin/review/items/id-SYM_CHEST_PAIN");
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: en.review.approve })).not.toBeInTheDocument();
  });

  it("progress: percent approved per type and what is still missing", async () => {
    (items[0] as ReviewItem).status = "approved";
    open("/admin/review/progress");
    expect(await screen.findByRole("progressbar", { name: "Symptoms" })).toHaveValue(1);
    expect(screen.getByText("1 of 2 (50%)")).toBeInTheDocument();
    const missing = screen.getByRole("region", { name: en.review.blocking });
    expect(within(missing).getByRole("link", { name: "SYM_COLD_SWEAT" })).toBeInTheDocument();
    expect(within(missing).queryByRole("link", { name: "SYM_CHEST_PAIN" })).toBeNull();
  });

  it("needs a connection, and a role", async () => {
    const first = open("/admin/review");
    await screen.findByRole("navigation", { name: en.review.types });
    act(() => onlineStore.set(false));
    expect(await screen.findByText(en.offline.title)).toBeInTheDocument();
    first.unmount();
    onlineStore.set(true);
    await signIn(makeUser());
    open("/admin/review");
    expect(await screen.findByText(en.auth.noAccess)).toBeInTheDocument();
  });
});
