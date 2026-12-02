/* The device palette lives in two places and must agree in both.

   `SYSTEM_HUE` in lib/vocabulary.js is what the canvas writes into an
   SVG `fill`; the `--sys-*` tokens in styles.css are what CLAUDE.md
   requires ("add new colors as tokens, never as inline hex") and what a
   swatch or a future stylesheet rule reads. Two copies drift, so this
   is the mirror guard — the same discipline rules.js keeps against the
   API.

   It reads styles.css rather than rendering, because the thing under
   test is a token choice and the failure mode is somebody reaching for
   a status hue while adding a seventh system. A render test would pass
   with the wrong colour; this one names the rule.

   docs/specs/detections-on-the-drawing.md §4, §6.1. */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { STATUS, SYSTEM_HUE } from "../lib/vocabulary.js";

// Resolved from the project root rather than import.meta.url: the test
// environment serves this module over a non-file scheme, so new URL()
// has nothing to resolve against.
const css = readFileSync(resolve(process.cwd(), "src/styles.css"), "utf8");

/** Every `--sys-*` custom property declared anywhere in the sheet. */
function sysTokens() {
  const out = {};
  const re = /--sys-([a-z]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;/g;
  let m;
  while ((m = re.exec(css))) out[m[1]] = m[2].toLowerCase();
  return out;
}

/** The token name this spec gives each system. */
const TOKEN_FOR = {
  Lighting: "lighting",
  Power: "power",
  "Low voltage": "lowvolt",
  Distribution: "distribution",
  "Fire alarm": "firealarm",
  "Life safety": "lifesafety",
  Unknown: "unknown",
};

describe("the device palette's two copies agree", () => {
  it("has tokens to check", () => {
    /* So a renamed or deleted token block silently empties the
       assertions below rather than passing them. */
    expect(Object.keys(sysTokens()).length).toBeGreaterThanOrEqual(7);
  });

  it("declares a --sys-* token for every system hue, with the same value", () => {
    const tokens = sysTokens();
    for (const [system, hue] of Object.entries(SYSTEM_HUE)) {
      const name = TOKEN_FOR[system];
      expect(name, `no token name mapped for system ${system}`).toBeDefined();
      expect(tokens[name], `--sys-${name} is not declared`).toBeDefined();
      expect(tokens[name]).toBe(hue.toLowerCase());
    }
  });

  it("never gives a device token a review-status hue", () => {
    const status = Object.values(STATUS).map((s) => s.color.toLowerCase());
    for (const [name, value] of Object.entries(sysTokens())) {
      expect(status, `--sys-${name} wears a review-status hue`).not.toContain(value);
    }
  });
});
