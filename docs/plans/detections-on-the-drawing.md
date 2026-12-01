# Detections on the drawing — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Draw every counted placement on the blueprint canvas — filled in a device-system hue, ringed in the review-status hue — with a density-driven detail tier and a system toggle row that buys detail back on a dense sheet.

**Architecture:** Pure vocabulary and geometry first (`vocabulary.js`, `Symbols.jsx`, a new `detailTier.js`), then the render path in `BlueprintCanvas.jsx`, then the toggle row through `CanvasPane.jsx` and `Workspace.jsx`. Nothing server-side moves; `Item.placements` already carries the coordinates and already reaches the client.

**Tech Stack:** React 18 function components, plain CSS tokens in `src/styles.css`, Vitest + Testing Library (`npm test`), Vite build (`npm run build`).

**Spec:** [`docs/specs/detections-on-the-drawing.md`](../specs/detections-on-the-drawing.md)

## Global Constraints

- **No green, amber or red in the device palette.** `--green #1c6f47`, `--amber #9c5f06`, `--red #b0322a`, `--blue #23528f` belong to review status. A device hue equal or close to one of them is a bug, not a taste question.
- **Do not reuse `--slate` / `--plum`.** Note status and the ROM's counted/assumed axis own those pairs.
- **Colours are declared as tokens in `src/styles.css`.** `vocabulary.js` mirrors the hex for SVG attributes, the way `STATUS` already does, and a test enforces the mirror.
- **Layer and system toggles filter what is drawn, never what is counted.** No totals query gains a filter.
- **Sentence case** in all interface copy. No exclamation marks, no "successfully", no "please".
- **One tab stop per item, never per placement.**
- **`npm run build` must pass before each commit.**

## Review Focus

Inputs the spec implies but does not enumerate. Each has a test, pinned to the task that owns the code.

1. **A `system` value outside `SYSTEMS`** — the language path writes free text into a `String(100)` column, so "Mechanical" or `""` will arrive. Must resolve to the unknown hue, never `undefined` in a `fill`. *(Task 1)*
2. **`placements: []`** — an empty array is not null, so a `?.length` guard passes it through to a zero-mark item that silently vanishes from the sheet. Must draw one mark at `x`/`y`. *(Task 3)*
3. **A malformed placement** — `null`, a one-element array, a non-finite coordinate. Older stored rows predate ingest's filter. Must be skipped, not drawn at the paper's top-left corner. *(Task 3)*
4. **`status: "rejected"`** — `STATUS` has a fifth key that is not a review label, and the rejected layer is off by default but switchable on. The ring treatment table must cover it rather than yielding an undefined stroke width. *(Task 1)*
5. **An item with no coordinates at all** — a companion allowance line has null `x`, `y` and `path` (`located()` at `BlueprintCanvas.jsx:23`). It must still draw nothing, and must not be counted toward the viewport mark budget. *(Task 3)*

---

### Task 1: The device palette and the status ring treatments

**Files:**
- Modify: `src/lib/vocabulary.js`
- Modify: `src/styles.css` (token block at the top)
- Test: `src/lib/vocabulary.test.js` (create)
- Test: `src/components/systemColors.test.js` (create)

**Interfaces:**
- Consumes: `SYSTEMS`, `STATUS` from `src/lib/vocabulary.js`
- Produces:
  - `SYSTEM_HUE: Record<string, string>` — one hex per entry in `SYSTEMS`, plus an `Unknown` key
  - `systemHue(system: string | null | undefined) => string` — exact match against `SYSTEM_HUE`, else `SYSTEM_HUE.Unknown`
  - `STATUS_RING: Record<string, { width: number, dash: string | null, double: boolean }>` — one entry per key in `STATUS`, including `rejected`

- [ ] **Step 1: Write the failing tests in `src/lib/vocabulary.test.js`**

```js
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
    expect(STATUS_RING.missing.dash).toBeTruthy();   // dashed
    expect(STATUS_RING.approved.double).toBe(true);  // double ring
    expect(STATUS_RING.attention.width).toBeGreaterThan(STATUS_RING.ready.width);
  });
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `npm test -- src/lib/vocabulary.test.js`
Expected: FAIL — `SYSTEM_HUE is not defined`

- [ ] **Step 3: Add `SYSTEM_HUE`, `systemHue()` and `STATUS_RING` to `src/lib/vocabulary.js`**

Hues, one per `SYSTEMS` entry plus `Unknown`, chosen inside the Global Constraints: indigo-violet for Lighting, teal for Power, magenta for Distribution, warm brown for Life safety, cyan for Low voltage, a distinct warm red-violet for Fire alarm, neutral grey for Unknown. Check each against `--sheet #fdfcf9` and against a mid-grey rendered tile before settling on it.

`STATUS_RING` values from spec §6.3 — ready `{1.6, null, false}`, attention `{2.6, null, false}`, missing `{2.2, "5 3.5", false}`, approved `{2.2, null, true}`, rejected `{1.4, null, false}`.

- [ ] **Step 4: Add the matching `--sys-*` tokens to `src/styles.css`**

In the token block at the top, in their own commented group beneath the status roles, naming the axis: `--sys-lighting`, `--sys-power`, `--sys-distribution`, `--sys-lifesafety`, `--sys-lowvolt`, `--sys-firealarm`, `--sys-unknown`. The comment states that these are a second axis and are not load-bearing — the glyph and the item panel carry device type too.

- [ ] **Step 5: Write the mirror guard in `src/components/systemColors.test.js`**

Modelled on the existing `originColors.test.js` — reads `src/styles.css` from `process.cwd()` rather than rendering. Assertions: every `--sys-*` token's value equals the corresponding `SYSTEM_HUE` entry, and no `--sys-*` token's value equals `--blue`, `--green`, `--amber` or `--red`.

- [ ] **Step 6: Run both test files**

Run: `npm test -- src/lib/vocabulary.test.js src/components/systemColors.test.js`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add src/lib/vocabulary.js src/styles.css src/lib/vocabulary.test.js src/components/systemColors.test.js
git commit -m "feat: a device-system palette that cannot wear a review hue"
```

---

### Task 2: The mark size ladder

**Files:**
- Modify: `src/components/Symbols.jsx`
- Test: `src/components/Symbols.test.jsx` (create)

**Interfaces:**
- Produces: `markRadius(symbol: string) => number` — paper units, three steps

- [ ] **Step 1: Write the failing test**

```js
describe("markRadius", () => {
  it("sizes gear above fixtures above devices", () => {
    expect(markRadius("panel")).toBeGreaterThan(markRadius("highbay"));
    expect(markRadius("highbay")).toBeGreaterThan(markRadius("receptacle"));
  });

  it("gives an unrecognised symbol the middle step rather than zero", () => {
    expect(markRadius("sdjkfh")).toBe(markRadius("unknown"));
    expect(markRadius(undefined)).toBeGreaterThan(0);
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `npm test -- src/components/Symbols.test.jsx`
Expected: FAIL — `markRadius is not a function`

- [ ] **Step 3: Export `markRadius` from `src/components/Symbols.jsx`**

Next to `SymbolGlyph`, because both are keyed on the same value and splitting them guarantees they drift (spec §6.2). Values from spec §6.2: large 14 for `panel` and `disconnect`; medium 9 for `highbay`, `troffer`, `exit`, `unknown`; small 6 for `receptacle`, `switch`, `data`, `junction`, `generic`. Anything unrecognised takes the medium step.

- [ ] **Step 4: Run to verify it passes**

Run: `npm test -- src/components/Symbols.test.jsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/components/Symbols.jsx src/components/Symbols.test.jsx
git commit -m "feat: a three-step mark size that reads as scale without claiming to be scale"
```

---

### Task 3: The detail tier, as a pure function

Owns Review Focus items 2, 3 and 5 — every malformed-coordinate case is decided here, once, so the render path never guards again.

**Files:**
- Create: `src/components/canvas/detailTier.js`
- Test: `src/components/canvas/detailTier.test.js`

**Interfaces:**
- Consumes: nothing from earlier tasks
- Produces:
  - `MARK_BUDGET: number` and `GLYPH_ZOOM: number` — two named constants, each with its reasoning in a comment beside it
  - `itemMarks(item) => Array<[number, number]>` — an item's drawable sheet-space coordinates: its valid `placements`, or `[[x, y]]` when there are none, or `[]` when it has no position at all
  - `detailTier({ items, sheet, view, size }) => { tier: "clustered" | "individual" | "glyph", marksInView: number }`

`itemMarks` is the one place a coordinate is validated. A placement is valid when it is an array of at least two finite numbers. `detailTier` counts marks whose paper position falls inside the viewport (plus a 30 px margin) and returns `clustered` above `MARK_BUDGET`, otherwise `glyph` when `view.scale >= GLYPH_ZOOM`, otherwise `individual`.

- [ ] **Step 1: Write the failing tests**

```js
const SHEET = { widthPt: 1000, heightPt: 750 };
const VIEW = { scale: 1, tx: 0, ty: 0 };
const SIZE = { w: 900, h: 600 };
const item = (over) => ({ id: "i", x: 100, y: 100, placements: null, ...over });

describe("itemMarks", () => {
  it("uses the placements when there are some", () => {
    expect(itemMarks(item({ placements: [[1, 2], [3, 4]] }))).toEqual([[1, 2], [3, 4]]);
  });

  it("falls back to x/y for an empty placements array, not to nothing", () => {
    expect(itemMarks(item({ placements: [] }))).toEqual([[100, 100]]);
  });

  it("falls back to x/y when placements is null", () => {
    expect(itemMarks(item({ placements: null }))).toEqual([[100, 100]]);
  });

  it("skips a malformed placement rather than drawing it at the origin", () => {
    expect(itemMarks(item({ placements: [[1, 2], null, [3], [NaN, 5], ["a", "b"]] }))).toEqual([[1, 2]]);
  });

  it("gives an item with no position at all no marks", () => {
    expect(itemMarks(item({ x: null, y: null, placements: null }))).toEqual([]);
    expect(itemMarks(item({ x: null, y: null, placements: [] }))).toEqual([]);
  });
});

describe("detailTier", () => {
  it("clusters when more marks than the budget land in view", () => {
    const many = [item({ placements: Array.from({ length: MARK_BUDGET + 1 }, () => [500, 375]) })];
    expect(detailTier({ items: many, sheet: SHEET, view: VIEW, size: SIZE }).tier).toBe("clustered");
  });

  it("draws individually when the same sheet is filtered below the budget", () => {
    const few = [item({ placements: Array.from({ length: 10 }, () => [500, 375]) })];
    const r = detailTier({ items: few, sheet: SHEET, view: VIEW, size: SIZE });
    expect(r.tier).toBe("individual");
    expect(r.marksInView).toBe(10);
  });

  it("adds glyphs once the zoom is close enough", () => {
    const few = [item({ placements: [[500, 375]] })];
    expect(detailTier({ items: few, sheet: SHEET, view: { ...VIEW, scale: GLYPH_ZOOM }, size: SIZE }).tier).toBe("glyph");
  });

  it("does not count marks panned off screen", () => {
    const off = [item({ placements: [[500, 375]] })];
    expect(detailTier({ items: off, sheet: SHEET, view: { ...VIEW, tx: -5000 }, size: SIZE }).marksInView).toBe(0);
  });

  it("does not count an item with no position", () => {
    expect(detailTier({ items: [item({ x: null, y: null })], sheet: SHEET, view: VIEW, size: SIZE }).marksInView).toBe(0);
  });
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `npm test -- src/components/canvas/detailTier.test.js`
Expected: FAIL — cannot resolve `./detailTier.js`

- [ ] **Step 3: Implement `src/components/canvas/detailTier.js`**

Use `pointToPaper` from `src/lib/sheetGeometry.js` so the viewport test runs in the same paper space the canvas draws in. Starting values: `MARK_BUDGET = 240` (roughly one mark per 1250 px² on a 900 × 600 viewport, about 35 px apart — the point at which discs stop being separable) and `GLYPH_ZOOM = 1.5` (the zoom at which a 9-unit disc is wide enough to hold a glyph). Both are expected to move once a real bid set has been through them; say so in the comments.

- [ ] **Step 4: Run to verify they pass**

Run: `npm test -- src/components/canvas/detailTier.test.js`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/components/canvas/detailTier.js src/components/canvas/detailTier.test.js
git commit -m "feat: the detail tier keys on marks in view, not on zoom"
```

---

### Task 4: Draw every placement

**Files:**
- Modify: `src/components/BlueprintCanvas.jsx` — replace the point-marker block at `:321–367`, delete the selected-item placement rings at `:300–319`
- Test: `src/components/BlueprintCanvas.markers.test.jsx` (create)

**Interfaces:**
- Consumes: `systemHue`, `STATUS_RING` (Task 1), `markRadius` (Task 2), `itemMarks`, `detailTier` (Task 3)
- Produces: nothing other tasks import

Each mark is **one `<circle>`** carrying both fill and stroke, plus a second concentric circle only when `STATUS_RING[status].double`. Carry `data-item-id` on every mark so tests and hit handling can find them. The hit target widens to an effective radius of 10 paper units via a transparent stroke with `pointer-events: stroke` on the same element — no second element per placement. Memoise each item's marks so a status change on one item re-renders that item alone.

One tab stop per item: the first mark carries `tabIndex`, `role="button"` and the existing `aria-label`; every other mark is `aria-hidden` and pointer-only. The warning badge draws once per item, on the first mark. Selection thickens the ring and adds a white outer halo on **every** mark of that item. Remote selection draws its dashed reviewer-colour ring on every mark at a lighter weight. `dimmed()` and the layer filter continue to apply per item.

- [ ] **Step 1: Write the failing tests**

```js
it("draws one mark per placement, not one per item", () => {
  const items = [recept({ placements: [[100, 100], [200, 100], [300, 100]] })];
  const { container } = canvas(THREE_TWO, items);
  expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(3);
});

it("fills by system and rings by review status", () => {
  const { container } = canvas(THREE_TWO, [recept({ system: "Power", status: "attention" })]);
  const mark = container.querySelector('[data-item-id="i1"]');
  expect(mark.getAttribute("fill")).toBe(systemHue("Power"));
  expect(mark.getAttribute("stroke")).toBe(STATUS.attention.color);
  expect(mark.getAttribute("stroke-width")).toBe(String(STATUS_RING.attention.width));
});

it("dashes a missing-information ring and doubles an approved one", () => {
  const { container } = canvas(THREE_TWO, [
    recept({ id: "a", status: "missing" }),
    recept({ id: "b", status: "approved", x: 400 }),
  ]);
  expect(container.querySelector('[data-item-id="a"]').getAttribute("stroke-dasharray")).toBe("5 3.5");
  expect(container.querySelectorAll('[data-item-id="b"]').length).toBe(2); // ring + inner ring
});

it("keeps one tab stop per item however many placements it has", () => {
  const items = [recept({ placements: Array.from({ length: 12 }, (_, i) => [50 + i * 20, 100]) })];
  const { container } = canvas(THREE_TWO, items);
  expect(container.querySelectorAll('[tabindex]').length).toBe(1);
});

it("draws one warning badge per item, not one per placement", () => {
  const items = [recept({ status: "attention", warnings: [{ title: "t" }], placements: [[100, 100], [200, 100]] })];
  const { container } = canvas(THREE_TWO, items);
  expect(container.querySelectorAll(".marker__badge").length).toBe(1);
});

it("selects the item from any of its placements", async () => {
  const onSelect = vi.fn();
  const items = [recept({ placements: [[100, 100], [200, 100]] })];
  const { container } = canvas(THREE_TWO, items, { onSelect });
  await userEvent.click(container.querySelectorAll('[data-item-id="i1"]')[1]);
  expect(onSelect).toHaveBeenCalledWith("i1");
});

it("draws nothing for a companion allowance with no position", () => {
  const { container } = canvas(THREE_TWO, [recept({ x: null, y: null, placements: null })]);
  expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(0);
});

it("highlights every placement of the selected item, so 'which forty-seven' is answerable", () => {
  const items = [recept({ placements: [[100, 100], [200, 100], [300, 100]] })];
  const { container } = canvas(THREE_TWO, items, { selectedId: "i1" });
  expect(container.querySelectorAll(".marker--selected").length).toBe(3);
});

it("rings every placement in the colleague's colour for a remote selection", () => {
  const items = [recept({ placements: [[100, 100], [200, 100]] })];
  const remote = [{ itemId: "i1", color: "#aa3377" }];
  const { container } = canvas(THREE_TWO, items, { remoteSelections: remote });
  expect(container.querySelectorAll('[stroke="#aa3377"]').length).toBe(2);
});
```

Add a `recept(over)` helper to the new file mirroring the item shape in the existing `BlueprintCanvas.test.jsx` — `{ id: "i1", sheetId: "s1", x: 100, y: 100, status: "ready", system: "Power", symbol: "receptacle", name: "r", quantity: 1, unit: "ea", description: "" }`. `ready` has no double ring, so a placement count and an element count are the same number for the default item.

- [ ] **Step 2: Run to verify they fail**

Run: `npm test -- src/components/BlueprintCanvas.markers.test.jsx`
Expected: FAIL — one mark per item, no `data-item-id`

- [ ] **Step 3: Rewrite the point-marker block in `src/components/BlueprintCanvas.jsx`**

Replace `:321–367` with the per-mark render above, and delete `:300–319` — the selected item's hollow placement rings are superseded by drawing every placement.

- [ ] **Step 4: Run the new tests and the existing canvas suite**

Run: `npm test -- src/components/BlueprintCanvas`
Expected: PASS. `BlueprintCanvas.test.jsx`'s paper-geometry assertions select `g[transform^="translate"]`; update those selectors to the new mark shape rather than reintroducing a wrapper `<g>` per placement.

- [ ] **Step 5: Run the build**

Run: `npm run build`
Expected: succeeds

- [ ] **Step 6: Commit**

```bash
git add src/components/BlueprintCanvas.jsx src/components/BlueprintCanvas.markers.test.jsx src/components/BlueprintCanvas.test.jsx
git commit -m "feat: every counted placement on the page, not one marker for forty-seven"
```

---

### Task 5: The clustered tier

**Files:**
- Modify: `src/components/BlueprintCanvas.jsx`
- Test: `src/components/BlueprintCanvas.markers.test.jsx` (extend)

**Interfaces:**
- Consumes: `detailTier`, `itemMarks` (Task 3)

Above the budget, each item draws one mark at the centroid of its marks, in the same system fill and status ring, with the placement count as text inside it. Radius grows with the count, capped. The badge rule and the single tab stop are unchanged. The clustered mark must not be today's plain marker — the count is what keeps it from reintroducing the problem (spec §6.4).

- [ ] **Step 1: Write the failing tests**

```js
it("collapses to one mark per item carrying its count when the view is too dense", () => {
  const items = [recept({ placements: Array.from({ length: MARK_BUDGET + 5 }, () => [500, 375]) })];
  const { container } = canvas(THREE_TWO, items);
  expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(1);
  expect(container.querySelector('[data-item-id="i1"]').parentElement.textContent).toContain(String(MARK_BUDGET + 5));
});

it("keeps the system fill and the status ring when clustered", () => {
  const items = [recept({ system: "Lighting", status: "missing", placements: Array.from({ length: MARK_BUDGET + 5 }, () => [500, 375]) })];
  const { container } = canvas(THREE_TWO, items);
  const m = container.querySelector('[data-item-id="i1"]');
  expect(m.getAttribute("fill")).toBe(systemHue("Lighting"));
  expect(m.getAttribute("stroke-dasharray")).toBe("5 3.5");
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `npm test -- src/components/BlueprintCanvas.markers.test.jsx`
Expected: FAIL — still one mark per placement

- [ ] **Step 3: Branch the render on `detailTier(...).tier` in `src/components/BlueprintCanvas.jsx`**

- [ ] **Step 4: Run the tests and the build**

Run: `npm test -- src/components/BlueprintCanvas && npm run build`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/components/BlueprintCanvas.jsx src/components/BlueprintCanvas.markers.test.jsx
git commit -m "feat: a collapsed cluster says how many it stands for"
```

---

### Task 6: The system toggle row

**Files:**
- Modify: `src/components/CanvasPane.jsx:5-12` (layer list) and the layers popover at `:52-61`
- Modify: `src/components/Workspace.jsx:75` (layers state)
- Modify: `src/components/BlueprintCanvas.jsx` (the `visible` memo at `:226-237`)
- Test: `src/components/CanvasPane.systems.test.jsx` (create)

**Interfaces:**
- Consumes: `SYSTEMS`, `SYSTEM_HUE` (Task 1)
- Produces: `layers.systems: Record<string, boolean>` — one key per `SYSTEMS` entry plus `Unknown`, all `true` by default

The popover gains a second section under the existing layers, headed "System", one switch per entry with its hue as a swatch. An item whose `systemHue()` bucket is switched off is filtered out of `visible` in the canvas, alongside the existing status-layer rules. Totals are untouched — the filter lives only in that memo.

- [ ] **Step 1: Write the failing tests**

```js
it("offers a switch for every system, on by default", () => {
  render(<CanvasPane {...props} menu="layers" />);
  for (const s of SYSTEMS) expect(screen.getByLabelText(s)).toBeChecked();
});

it("stops drawing a system that is switched off", () => {
  const items = [recept({ id: "a", system: "Power" }), recept({ id: "b", system: "Lighting", x: 400 })];
  const layers = { ...LAYERS, systems: { ...allOn, Power: false } };
  const { container } = canvas(THREE_TWO, items, { layers });
  expect(container.querySelectorAll('[data-item-id="a"]').length).toBe(0);
  expect(container.querySelectorAll('[data-item-id="b"]').length).toBeGreaterThan(0);
});

it("buckets an unrecognised system under Unknown", () => {
  const items = [recept({ system: "Mechanical" })];
  const layers = { ...LAYERS, systems: { ...allOn, Unknown: false } };
  const { container } = canvas(THREE_TWO, items, { layers });
  expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(0);
});

it("treats a missing systems map as everything on", () => {
  const { container } = canvas(THREE_TWO, [recept({})], { layers: LAYERS });
  expect(container.querySelectorAll('[data-item-id="i1"]').length).toBeGreaterThan(0);
});
```

The last one matters because `BlueprintCanvas.test.jsx` and the other existing suites pass a `layers` object with no `systems` key.

- [ ] **Step 2: Run to verify they fail**

Run: `npm test -- src/components/CanvasPane.systems.test.jsx`
Expected: FAIL — no system switches

- [ ] **Step 3: Add the `systems` section to `CanvasPane.jsx`, seed the state in `Workspace.jsx`, filter in the `visible` memo**

- [ ] **Step 4: Run the whole suite**

Run: `npm test`
Expected: PASS — including the existing canvas and workspace suites

- [ ] **Step 5: Run the build**

Run: `npm run build`
Expected: succeeds

- [ ] **Step 6: Commit**

```bash
git add src/components/CanvasPane.jsx src/components/Workspace.jsx src/components/BlueprintCanvas.jsx src/components/CanvasPane.systems.test.jsx
git commit -m "feat: switch a system off and the dense sheet becomes readable"
```

---

### Task 7: The documents this changes

**Files:**
- Modify: `CLAUDE.md` — the marker-rendering rule
- Modify: `README.md` — "What's in the drawing"
- Modify: `DESIGN.md` — "Status and layer rules"

- [ ] **Step 1: Amend the marker rule in `CLAUDE.md`**

It currently reads "glyph = item type, ring color = review status, badge = warning. Never collapse two of these into one." It gains the fill channel, the statement that the device hue is **not load-bearing** — the glyph and the item panel carry device type too, so grayscale and a colour-vision difference lose nothing required — and the reason the palette excludes green, amber and red. Record the trade-off the way the confidence-meter amendment is recorded: option A was chosen over the recommended option C, deliberately, and the §6.3 ring treatments exist because of it.

- [ ] **Step 2: Update `README.md` and `DESIGN.md`**

`README.md`'s "What's in the drawing" describes markers as symbols on white discs; it becomes per-placement discs with the system fill, and names the system toggle row and the clustered tier. `DESIGN.md`'s status and layer rules gain the system toggles under the same never-changes-a-total rule.

- [ ] **Step 3: Run the full suite and the build**

Run: `npm test && npm run build`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add CLAUDE.md README.md DESIGN.md
git commit -m "docs: the drawing's marks carry a fourth channel, and why that was allowed"
```
