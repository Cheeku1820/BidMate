/* The device palette is a second axis over the drawing, and the whole
   risk of adding it is that it reaches into the four review hues. These
   assertions are the rule, not a snapshot: a new system hue that happens
   to equal `--green` would put green on unapproved work, which CLAUDE.md
   forbids outright.

   docs/specs/detections-on-the-drawing.md §4, §6.1, §6.3. */

import { describe, expect, it } from "vitest";
import { STATUS, STATUS_RING, SYSTEMS, SYSTEM_HUE, systemHue } from "./vocabulary.js";

describe("the device palette", () => {
  it("gives every system in SYSTEMS a hue", () => {
    for (const s of SYSTEMS) expect(SYSTEM_HUE[s]).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it("falls back to the unknown hue for a system the engine invented", () => {
    expect(systemHue("Mechanical")).toBe(SYSTEM_HUE.Unknown);
    expect(systemHue("")).toBe(SYSTEM_HUE.Unknown);
    expect(systemHue(null)).toBe(SYSTEM_HUE.Unknown);
    expect(systemHue(undefined)).toBe(SYSTEM_HUE.Unknown);
  });

  it("never paints a device in a review-status hue", () => {
    const status = Object.values(STATUS).map((s) => s.color.toLowerCase());
    for (const hue of Object.values(SYSTEM_HUE)) expect(status).not.toContain(hue.toLowerCase());
  });
});

describe("the status ring treatments", () => {
  it("covers every status key, rejected included", () => {
    for (const k of Object.keys(STATUS)) {
      expect(STATUS_RING[k]).toBeDefined();
      expect(STATUS_RING[k].width).toBeGreaterThan(0);
    }
  });

  it("gives each review label a channel that survives grayscale", () => {
    expect(STATUS_RING.missing.dash).toBeTruthy(); // dashed
    expect(STATUS_RING.approved.double).toBe(true); // double ring
    expect(STATUS_RING.attention.width).toBeGreaterThan(STATUS_RING.ready.width);
  });
});
