/* itemMarks is the one place a stored coordinate is validated, so the
   render path never guards again. Everything here is a shape the
   database can really hold: placements is a nullable JSONB column, an
   older row predates ingest's filter, and a companion allowance line
   has no coordinate at all.

   detailTier keys on marks in the viewport rather than on zoom, which
   is what makes the system toggles load-bearing: filtering a system off
   drops below the budget and buys the detailed view at the same zoom.

   docs/specs/detections-on-the-drawing.md §6.4. */

import { describe, expect, it } from "vitest";
import { GLYPH_ZOOM, MARK_BUDGET, detailTier, itemMarks } from "./detailTier.js";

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
