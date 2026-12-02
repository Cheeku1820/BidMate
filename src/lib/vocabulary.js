/* ============================================================
   vocabulary.js — the four review labels, their order, and the system
   list. The spine CLAUDE.md protects: four statuses, never a fifth.

   Split out of the former data.js, which carried this alongside the
   twelve-item seed fixture. The fixture is gone; the vocabulary is not
   fixture data and never was.
   ============================================================ */

export const STATUS = {
  ready: { key: "ready", label: "Ready to review", color: "#23528f", tint: "#e8f0fa" },
  attention: { key: "attention", label: "Needs attention", color: "#9c5f06", tint: "#fbf0dc" },
  missing: { key: "missing", label: "Missing information", color: "#b0322a", tint: "#fbe9e7" },
  approved: { key: "approved", label: "Estimator approved", color: "#1c6f47", tint: "#e6f3ec" },
  rejected: { key: "rejected", label: "Rejected", color: "#86827a", tint: "#f7f5f0" },
};

export const STATUS_ORDER = ["missing", "attention", "ready", "approved", "rejected"];

export const SYSTEMS = ["Power", "Lighting", "Distribution", "Life safety", "Low voltage", "Fire alarm"];

/* ------------------------------------------------------------------
   The device palette — a SECOND axis over the drawing, mirrored by the
   `--sys-*` tokens in styles.css (systemColors.test.js enforces the
   mirror, the way rules.js mirrors the API).

   Fill hue says what a device is; the ring says where its review stands.
   Nothing here is load-bearing: the glyph and the item panel carry
   device type as well, so a grayscale print or a colour-vision
   difference loses nothing required. That is what lets this palette
   exist at all beside a status vocabulary that is never colour alone.

   None of these may be — or sit near — `--blue`, `--green`, `--amber`
   or `--red`. Green on an unapproved device is the specific accident
   this constraint exists to prevent. `--slate` and `--plum` are spoken
   for too: note status and the ROM's counted/assumed axis own them.

   docs/specs/detections-on-the-drawing.md §6.1.
   ------------------------------------------------------------------ */

export const SYSTEM_HUE = {
  Lighting: "#6b3fc4", // violet
  Power: "#0b7a6e", // teal
  "Low voltage": "#1593c7", // cyan
  Distribution: "#b02a92", // magenta
  "Fire alarm": "#c2407a", // rose — deliberately pink rather than red
  "Life safety": "#8a5324", // warm brown
  Unknown: "#85807a", // neutral grey
};

/** `Item.system` is free text on a String(100) column, so the language
 *  path can and does write a value outside SYSTEMS. An unrecognised
 *  system takes the neutral hue rather than leaving `fill` undefined. */
export function systemHue(system) {
  return SYSTEM_HUE[system] || SYSTEM_HUE.Unknown;
}

/* A classified device is drawn at 0.30; one nobody could name is drawn
   fainter. The grey is already the quietest hue in the palette, and a
   mark that says nothing about what it is should not compete with the
   plan geometry underneath it for attention it cannot repay.
   docs/specs/detections-on-the-drawing.md §6.1. */
const FILL_OPACITY = 0.3;
const FILL_OPACITY_UNKNOWN = 0.22;

/** The opacity a system's fill is drawn at. Takes the same free-text
 *  value `systemHue` does, and buckets an unrecognised one the same way. */
export function systemFillOpacity(system) {
  return SYSTEM_HUE[system] && system !== "Unknown" ? FILL_OPACITY : FILL_OPACITY_UNKNOWN;
}

/* Status is drawn as the ring around a device mark. Because the fill now
   carries a hue of its own, the ring cannot be hue alone -- each status
   gets a stroke treatment that survives a grayscale print:
   dashed for missing (the same dash unverified measurements use), a
   double ring for approved, a heavier stroke for attention.

   `rejected` is in STATUS but is not one of the four review labels; it
   has an entry here so a rejected item drawn with its layer switched on
   gets a real stroke width rather than undefined.

   docs/specs/detections-on-the-drawing.md §6.3. */

export const STATUS_RING = {
  ready: { width: 1.6, dash: null, double: false },
  attention: { width: 2.6, dash: null, double: false },
  missing: { width: 2.2, dash: "5 3.5", double: false },
  approved: { width: 2.2, dash: null, double: true },
  rejected: { width: 1.4, dash: null, double: false },
};
