// @vitest-environment node
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { diffKeys, flattenKeys } from "./check-i18n.ts";
import bnOk from "./__fixtures__/bn-ok.json";
import enMissing from "./__fixtures__/en-missing.json";
import enOk from "./__fixtures__/en-ok.json";

const script = fileURLToPath(new URL("./check-i18n.ts", import.meta.url));
const fixture = (name: string) => fileURLToPath(new URL(`./__fixtures__/${name}`, import.meta.url));

describe("flattenKeys", () => {
  it("turns nested objects into dotted keys", () => {
    expect(flattenKeys({ a: { b: "x", c: { d: "y" } }, e: "z" }).sort()).toEqual([
      "a.b",
      "a.c.d",
      "e",
    ]);
  });
});

describe("diffKeys", () => {
  it("reports nothing when both files have the same keys", () => {
    expect(diffKeys(bnOk, enOk)).toEqual({ missingInBn: [], missingInEn: [] });
  });

  it("reports keys missing on each side", () => {
    expect(diffKeys(bnOk, enMissing)).toEqual({
      missingInBn: ["home.extra"],
      missingInEn: ["app.switchLanguage"],
    });
  });
});

describe("CLI", () => {
  const run = (bn: string, en: string) =>
    execFileSync(process.execPath, [script, fixture(bn), fixture(en)], {
      encoding: "utf8",
      stdio: "pipe",
    });

  it("exits 0 when key sets match", () => {
    expect(run("bn-ok.json", "en-ok.json")).toContain("OK");
  });

  it("exits 1 and names the keys when they differ", () => {
    expect(() => run("bn-ok.json", "en-missing.json")).toThrowError(/app\.switchLanguage/);
  });
});
