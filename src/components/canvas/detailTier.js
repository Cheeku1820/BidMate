/* ============================================================
   detailTier.js — how much of a counted cluster the canvas draws.

   Two jobs, both pure, both deliberately outside the component so they
   can be tested without a viewport:

   1. `itemMarks` turns an item into the coordinates that may be drawn.
      This is the ONE place a stored coordinate is validated. `placements`
      is a nullable JSONB column (api/app/takeoff/models.py), rows written
      before ingest's filter can hold a malformed entry, and a companion
      allowance line has no coordinate at all. A bad coordinate drawn
      anyway lands at the sheet's top-left corner, and one visibly wrong
      marker costs the estimator's trust in every other marker on the
      page.

   2. `detailTier` decides between drawing every placement and collapsing
      each item to one mark. It keys on HOW MANY MARKS LAND IN THE
      VIEWPORT, not on the zoom factor. That is what makes the layer and
      system toggles load-bearing rather than cosmetic: switching a
      system off drops the count below the budget and buys the detailed
      view at the same zoom, and panning into an empty corner does the
      same for free.

   docs/specs/detections-on-the-drawing.md §6.4.
   ============================================================ */

import { pointToPaper } from "../../lib/sheetGeometry.js";

/* Roughly one mark per 1250 px² on a 900 x 600 viewport — about 35 px
   apart, which is where translucent discs stop being separable from
   each other. Set from the design's own ordering rather than from a
   real bid set, and expected to move once one has been through it. */
export const MARK_BUDGET = 240;

/* Collapsing happens above the budget; expanding only once the count
   has fallen well below it. Without the gap, panning along the edge of
   a dense bay crosses one threshold repeatedly and the whole sheet
   folds and unfolds several times in a single drag. */
export const EXPAND_BUDGET = Math.round(MARK_BUDGET * 0.8);

/* The zoom at which a medium mark (9 paper units) is wide enough on
   screen to hold a drafting glyph. Same provenance as MARK_BUDGET, and
   the same expectation that it moves. */
export const GLYPH_ZOOM = 1.5;

/* How far outside the viewport a mark still counts. A mark just past
   the edge is one pan away and should not flip the tier. */
const VIEWPORT_MARGIN = 30;

function validPoint(p) {
  return Array.isArray(p) && p.length >= 2 && Number.isFinite(p[0]) && Number.isFinite(p[1]);
}

/** Every sheet-space coordinate this item may draw a mark at.
 *
 *  An item's `placements` when it has usable ones; otherwise its single
 *  `x`/`y`; otherwise nothing. An empty `placements` array is not the
 *  same as "draws nothing" — it means the engine recorded no cluster
 *  coordinates, and the item's own position still stands. */
export function itemMarks(item) {
  const placements = Array.isArray(item?.placements) ? item.placements.filter(validPoint) : [];
  if (placements.length) return placements;
  if (Number.isFinite(item?.x) && Number.isFinite(item?.y)) return [[item.x, item.y]];
  return [];
}

/** Which detail tier the canvas should draw, and the count behind it.
 *
 *  `items` are the items already filtered to what is visible — the
 *  caller owns the layer and system rules, this owns density alone.
 *  `current` is the tier showing now, which gives the threshold its
 *  hysteresis; omit it and the decision is a single clean cut. */
export function detailTier({ items, sheet, view, size, current }) {
  const scale = Number(view?.scale) || 0;
  const tx = Number(view?.tx) || 0;
  const ty = Number(view?.ty) || 0;
  const w = Number(size?.w) || 0;
  const h = Number(size?.h) || 0;

  let marksInView = 0;
  for (const item of items || []) {
    for (const mark of itemMarks(item)) {
      const [px, py] = pointToPaper(mark, sheet);
      const x = px * scale + tx;
      const y = py * scale + ty;
      if (x > -VIEWPORT_MARGIN && x < w + VIEWPORT_MARGIN && y > -VIEWPORT_MARGIN && y < h + VIEWPORT_MARGIN) {
        marksInView += 1;
      }
    }
  }

  const ceiling = current === "clustered" ? EXPAND_BUDGET : MARK_BUDGET;
  if (marksInView > ceiling) return { tier: "clustered", marksInView };
  if (scale >= GLYPH_ZOOM) return { tier: "glyph", marksInView };
  return { tier: "individual", marksInView };
}
