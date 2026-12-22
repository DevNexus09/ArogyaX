import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiFailure } from "../api/client";
import { errorKeys } from "./api-errors";
import { formatDateTime } from "./format";
import { ageYears, bmi, todayInDhaka } from "./health";
import { onlineStore, probe, watchNetwork } from "./network";
import { uuid7 } from "./uuid7";
import { normalizeBdPhone, passwordError, splitList } from "./validation";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("uuid7", () => {
  it("is a valid v7 and sorts in creation order", () => {
    const ids = Array.from({ length: 5000 }, () => uuid7());
    expect(ids[0]).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect([...ids].sort()).toEqual(ids);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("keeps the order when the clock steps back", () => {
    const first = uuid7();
    expect(uuid7(Date.now() - 60_000) > first).toBe(true);
  });
});

describe("network", () => {
  const answer = (body: string, status = 200) =>
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response(body, { status }))),
    );

  it("is online only when the API itself answers", async () => {
    answer('{"status":"ok"}');
    expect(await probe()).toBe(true);
    answer("<html>Log in to Wi-Fi</html>"); // captive portal
    expect(await probe()).toBe(false);
    answer("{}", 502);
    expect(await probe()).toBe(false);
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("offline"))),
    );
    expect(await probe()).toBe(false);
  });

  it("counts a rate-limited answer as reachable", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response("{}", { status: 429 })));
    expect(await probe()).toBe(true);
  });

  it("reacts to browser events and probes every 30 s", async () => {
    vi.useFakeTimers();
    answer('{"status":"ok"}');
    const stop = watchNetwork();
    await vi.advanceTimersByTimeAsync(0);
    expect(onlineStore.get()).toBe(true);
    window.dispatchEvent(new Event("offline"));
    expect(onlineStore.get()).toBe(false);
    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(onlineStore.get()).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(fetch).toHaveBeenCalledTimes(3);
    stop();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetch).toHaveBeenCalledTimes(3);
  });
});

describe("health numbers match the server's rules", () => {
  it("age", () => {
    expect(ageYears("1990-06-15", "2026-06-14")).toBe(35);
    expect(ageYears("1990-06-15", "2026-06-15")).toBe(36);
    expect(ageYears("2004-02-29", "2026-02-28")).toBe(21);
    expect(ageYears("2004-02-29", "2026-03-01")).toBe(22);
    expect(ageYears(null)).toBeNull();
  });
  it("BMI", () => {
    expect(bmi(160, 80)).toBe(31.3); // 31.25 rounds half up
    expect(bmi(null, 80)).toBeNull();
  });
  it("uses the Dhaka calendar day", () => {
    expect(todayInDhaka(new Date("2026-12-21T18:30:00Z"))).toBe("2026-12-22");
    expect(formatDateTime("2026-12-21T18:30:00Z", "en")).toContain("22 Dec 2026");
  });
});

describe("validation", () => {
  it.each([
    ["01712345678", "+8801712345678"],
    ["8801712-345678", "+8801712345678"],
    ["০১৭১২৩৪৫৬৭৮", "+8801712345678"],
    ["01212345678", null],
    ["+14155550123", null],
  ])("phone %s", (raw, expected) => expect(normalizeBdPhone(raw)).toBe(expected));

  it("password and lists", () => {
    expect(passwordError("short")).toBe("errors.passwordShort");
    expect(passwordError("me@example.com", "ME@example.com")).toBe("errors.passwordIsEmail");
    expect(passwordError("long enough 1")).toBeUndefined();
    expect(splitList(" a, b\nc,, a ")).toEqual(["a", "b", "c"]);
  });
});

describe("errorKeys", () => {
  const failure = (status: number, details: unknown, message = "Request validation failed") =>
    new ApiFailure(status, { error: { code: "x", message, details } });

  it("maps server errors to fields or to the form", () => {
    expect(errorKeys(failure(422, [{ loc: ["body", "email"], msg: "bad" }]))).toEqual({
      fields: { email: "errors.invalid" },
    });
    const policy = [{ loc: ["body"], msg: "Value error, Password is too common" }];
    expect(errorKeys(failure(422, policy)).fields).toEqual({ password: "errors.passwordCommon" });
    expect(errorKeys(failure(422, null, "Password is too common")).fields).toEqual({
      password: "errors.passwordCommon",
    });
    expect(errorKeys(failure(429, null)).form).toBe("errors.tooMany");
    expect(errorKeys(new TypeError("fetch failed")).form).toBe("errors.network");
  });
});
