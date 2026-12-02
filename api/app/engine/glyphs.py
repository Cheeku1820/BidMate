"""The drawn half of the legend, as templates.

`legend.py` reads the abbreviations -- a key on one line, its expansion
on the next, all text. This module reads the other half: the drawn glyph
beside its description, which is what a drafter actually places on the
plan. Together they are the whole legend; apart, the drawn half was the
part spec 11.6 deferred as "a vision problem", and it is not one. The
glyph is paths in the file, at known coordinates, same as everything
else Counting reads.

A symbol legend is a column of rows: a glyph on the left, its
description to the right, sharing a vertical band. So find the
description rows, take the band to their left, and keep the paths in it.

What this module does NOT do is decide what a glyph means. It returns a
normalized path set and the words next to it. Naming is Classification's
job, and the Counting/Classification boundary is what makes "find every
one like this" a property of the architecture rather than a feature.

docs/specs/every-symbol-the-legend-names.md 6.2.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass

import pymupdf

from . import title_block
from .contracts import DetectedSheet
from .page_frame import Word, visual_words
from .shapes import Shape, normalize

log = logging.getLogger(__name__)

# How far left of a description's first character the glyph may sit, in
# points.
#
# Measured across the four vector sets that have a legend sheet of their
# own -- Unalaska E0.1, Kittles E-000, Pulte E-001, United Utility E-001
# -- by running read_glyphs at each width and counting the templates:
#
#     width   unalaska  kittles  pulte  uus
#        40         14       28      5    73
#        60         98      116     56    76
#        80        119      207     71    76
#       100        124      216     71    77
#       120        124      226     72    78
#       160        124      229     72    78
#       200        124      235     72    78
#       260        127      246     73    89
#
# Three of the four are flat from 100 to 200, and United Utility from
# 60. Below 80 the far side of a wide glyph falls outside the window and
# real symbols go missing silently. At 260 every set climbs again: the
# window has reached past its own symbol column into the neighbouring
# block, and those extra rows are a description paired with another
# column's glyph -- a wrong template, which is worse than a missing one
# because it goes on to match things on the plan.
#
# Kittles never fully flattens (216, 226, 229, 235) because its legend
# puts three mounting sub-columns -- CEIL, WALL, FL -- left of one
# description, so a wider window keeps reaching another variant. That is
# a layout this row model does not describe, not a constant to tune; see
# the spec's section 8.
#
# 120 sits inside the flat stretch on all four rather than at its edge.
GLYPH_ROW_WINDOW = 120.0

# A gap left between the window's right edge and the description's first
# character, so a descender or an italic overhang on the text itself is
# never read as part of the glyph.
_TEXT_GAP = 2.0

# Below this many segments a rect holds a stray rule, not a symbol.
#
# Measured on the same four legend sheets. A leader line -- the thing
# this exists to reject -- is one segment, and an arrowhead on one is
# three. Templates returned at each threshold:
#
#       min   unalaska  kittles  pulte  uus
#         2        132      237     77    82
#         3        127      230     73    81
#         4        124      226     72    78
#         5        106      187     71    72
#         6        103      181     71    71
#         8         96      154     70    63
#
# The shallow fall from 2 to 4 is leader lines and rule fragments going
# out. The step from 4 to 5 is eighteen rows on Unalaska and thirty-nine
# on Kittles -- real four-segment symbols, among them the plain square
# devices (duct detector, flow switch, door contact) that are drawn as
# nothing but a box.
#
# 4 is the last value that keeps them. It fails toward a visible false
# positive -- a four-segment rule becomes a template that matches little
# and is rejected in review -- rather than toward the silent loss of a
# real device, which is the direction that reads as completeness.
MIN_GLYPH_SEGMENTS = 4

# A cubic bezier, flattened. Four chords is enough for a scoring grid
# whose cells are a thirty-second of the shape's longest side: a finer
# flattening moves no cell, and these pages carry tens of thousands of
# curves.
_BEZIER_STEPS = 4

# Two text lines belong to one description when their left edges agree
# within this many points and the vertical gap between them is no more
# than _ROW_GAP_FACTOR times the taller line's height. A legend
# description wraps to a second line often ("LIGHTING FIXTURE WITH /
# EMERGENCY BATTERY PACK"), and reading those as two rows would ask for
# a glyph beside the second one, find the lower half of the real glyph,
# and emit a cropped template.
_ROW_X_TOL = 3.0
_ROW_GAP_FACTOR = 0.8

# The most lines one description may be built from.
#
# **This one is not a measured plateau, and should not be read as one.**
# It is a hard stop on a rule that does not generalize. `_ROW_GAP_FACTOR`
# is a relative test, and a legend leaded tightly enough defeats it: on
# Pulte E-001 and United Utility E-001 the gap between two separate rows
# is smaller than a line's own height, so a whole column zips into one
# row -- 3,652 segments of every glyph beside it, under one description.
#
# Templates returned at caps 2, 3, 4, 6 and unbounded:
#
#     cap    unalaska  kittles  pulte  uus
#       2         125      228    102   95
#       3         124      226     72   78
#       4         125      224     57   60
#       6         124      222     39   52
#      no         124      223     24   43
#
# Unalaska and Kittles are flat; Pulte and United Utility climb all the
# way down. That is not a constant with a stable range -- it is two
# sheets whose rows this module cannot separate, with the cap bounding
# how much damage each failure does. Lowering it further would keep
# raising their counts and would start truncating the wrapped
# descriptions that Unalaska's legend genuinely has.
#
# 3 keeps a two-line description whole, which is the common wrap, and
# holds a runaway to three rows' worth of glyph instead of forty. The
# real repair is row separation that reads the table's own rules, which
# is written up as not built -- see the spec's section 8.
_MAX_ROW_LINES = 3

# Two words are on the same line when their centres sit within
# _BAND_FACTOR of the page's median word height of each other, and the
# horizontal gap between them is at most _WORD_GAP points. The gap is
# what keeps a line from running across a column boundary: inside a
# legend description the gaps between words are 1-4 pt, while the gutter
# between two legend columns on these four sheets is never under 40 pt.
_BAND_FACTOR = 0.6
_BAND_MIN = 1.0
_WORD_GAP = 12.0

# A description is words. The same test `legend.py` applies to an
# abbreviation's expansion, and for the same reason: without it the
# letters drawn *inside* a symbol become rows of their own -- the H in
# the heat detector's circle, the S in the speaker's -- each pairing
# with whatever paths sit left of it and becoming a template named "H".
_WORDY = re.compile(r"[A-Za-z]{3,}")

# The thin frame taken off a legend sheet's every edge, matching
# documents.BORDER. A legend sheet is read to its border rather than to
# `sheet.region`, and the difference matters: region also subtracts the
# title-block strip, and that strip is a flat 18% of the page
# (title_block.STRIP) rather than a located edge. On Unalaska E0.1 the
# flat 18% starts at x=2007 while the SPECIAL SYSTEMS column runs to
# x=2234, so cropping to region kept only the first word of all forty of
# that column's descriptions -- "FIRE", "DOOR", "CCTV" -- and paired each
# with a fragment of its glyph. Widening the crop back to the border is
# what makes the rightmost column readable; _MAX_STROKE_FACTOR below is
# what keeps the title block it re-admits from becoming templates.
_BORDER = 0.03

# Above this many segments a rect does not hold a symbol. It holds the
# professional engineer's seal, which is the one thing inside a legend
# sheet's border that is drawn like a glyph, sits beside words, and is
# not a device. counting.py already carries a seal filter for the tag
# pass (`_STAMP_RADIUS`); this is the same hazard reached from the other
# side, and a seal is separated from a symbol by sheer density.
#
# Measured on all four legend sheets:
#
#       cap   unalaska  kittles  pulte  uus
#        60        124      218     46    48
#       100        124      225     57    69
#       120        124      226     62    72
#       200        124      226     72    78
#       400        124      226     78    88
#       600        124      226     78    91
#        no        125      226     78    96
#
# Unalaska and Kittles are flat from 100 up, and Unalaska's single
# difference between 600 and unbounded is the seal itself: the largest
# real glyph on E0.1 is 51 segments, the seal is 637, and nothing of
# that sheet lies between.
#
# Pulte and United Utility keep climbing, and that is NOT a seal gap --
# their long tail is the over-merged rows `_MAX_ROW_LINES` describes,
# each carrying several glyphs at once. Raising the cap for them would
# admit those, which is the wrong trade: one template built from four
# stacked symbols matches none of them.
#
# 200 clears every real glyph these four sheets contain (largest 118, on
# Kittles) with room to spare, and sits well below the seal.
#
# A cap on stroke *length* was measured first and discarded. Counts on
# Unalaska at factors 2, 3, 4, 6, 10, 40 and unbounded were 120, 123,
# 124, 125, 125, 125, 125 -- it separated almost nothing, because the
# title block this re-admits is not made of long rules. It is made of
# small dense marks, which only a density test catches.
MAX_GLYPH_SEGMENTS = 200

# How far above and below a description's own box the glyph may extend.
# A glyph is drawn taller than the text it labels; without this the band
# clips the top and bottom off every circle on the sheet. As a fraction
# of the row's height.
_ROW_Y_PAD = 0.75


@dataclass(frozen=True)
class LegendGlyph:
    """One legend row: what was drawn, and the words beside it.

    `shape` is normalized into the unit box, so it can be scored against
    a candidate directly. `rect` is where it was found on the page, in
    visual-frame points, kept for the evidence crop -- an estimator
    asking "where did this come from" gets the legend row itself.
    """

    description: str
    shape: Shape
    rect: tuple[float, float, float, float]
    page_index: int


def _lines(words: list[Word]) -> list[tuple[float, float, float, float, str]]:
    """Words grouped into text lines, visual frame, ordered down the page.

    Grouped by vertical band and horizontal adjacency rather than by the
    `block`/`line` indices `get_text("words")` reports. Those indices
    split mid-line on these sheets -- Unalaska E0.1 returned "(X",
    "FIRE" and "TYPE XA)" as lines of their own, each of which then
    collected a glyph and became a template with a meaningless
    description, and in two cases a second copy of a template already
    read. The geometry is what the layout actually is; the indices are
    how one writer happened to emit it.
    """
    if not words:
        return []
    heights = sorted(w.y1 - w.y0 for w in words)
    band = max(heights[len(heights) // 2] * _BAND_FACTOR, _BAND_MIN)

    out = []
    for word in sorted(words, key=lambda w: (w.cy, w.x0)):
        for line in reversed(out):
            if abs(word.cy - line[-1].cy) <= band and 0 <= word.x0 - line[-1].x1 <= _WORD_GAP:
                line.append(word)
                break
        else:
            out.append([word])

    rows = [(
        min(w.x0 for w in g), min(w.y0 for w in g),
        max(w.x1 for w in g), max(w.y1 for w in g),
        " ".join(w.text for w in g),
    ) for g in out]
    rows.sort(key=lambda r: (r[1], r[0]))
    return rows


def _rows(lines) -> list[tuple[float, float, float, float, str]]:
    """Lines merged into descriptions: a wrapped description is one row.

    Merging is done **within a left-edge group**, not against whichever
    line happens to precede in page order. A legend sheet is columns,
    so the line before "TYPE XA)" in top-to-bottom order belongs to
    another column three hundred points away; comparing against it left
    every wrapped description split, and each fragment then collected
    its own copy of the glyph beside it.
    """
    groups: dict[int, list] = {}
    for line in lines:
        key = round(line[0] / _ROW_X_TOL)
        groups.setdefault(key, []).append(line)

    rows: list[list] = []
    for key in sorted(groups):
        merged: list[list] = []
        run = 0
        for x0, y0, x1, y1, text in sorted(groups[key], key=lambda r: r[1]):
            if merged and run < _MAX_ROW_LINES:
                px0, py0, px1, py1, ptext = merged[-1]
                # The incoming LINE's height is the yardstick, never the
                # row's accumulated height. Measuring against the row
                # makes each merge raise the bar for the next one, and a
                # column of evenly spaced rows then zips itself into a
                # single row: on Unalaska's LIGHTING column that turned
                # twenty-seven descriptions into one, carrying 507
                # segments of every glyph below it.
                if (y0 - py1) <= _ROW_GAP_FACTOR * (y1 - y0):
                    merged[-1] = [min(x0, px0), py0, max(x1, px1), y1, f"{ptext} {text}"]
                    run += 1
                    continue
            merged.append([x0, y0, x1, y1, text])
            run = 1
        rows.extend(merged)

    rows.sort(key=lambda r: (r[1], r[0]))
    return [tuple(r) for r in rows if _WORDY.search(r[4])]


def _segments(page: pymupdf.Page) -> list[tuple[tuple[float, float, float, float], tuple]]:
    """Every drawn segment on the page as (bbox, (x0, y0, x1, y1)), in the
    VISUAL frame.

    `get_drawings()` reports in the unrotated mediabox frame while
    everything this engine reasons about is visual, so each point is put
    through the page's rotation matrix here -- the same correction
    page_frame.py exists to centralize. A clip built in one frame and
    applied in the other is how the counting region came to exclude the
    right third of every Unalaska sheet.
    """
    m = page.rotation_matrix
    out = []

    def add(ax, ay, bx, by):
        a = pymupdf.Point(ax, ay) * m
        b = pymupdf.Point(bx, by) * m
        out.append((
            (min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)),
            (a.x, a.y, b.x, b.y),
        ))

    for path in page.get_drawings():
        for item in path["items"]:
            op = item[0]
            if op == "l":
                add(item[1].x, item[1].y, item[2].x, item[2].y)
            elif op == "re":
                r = item[1]
                corners = ((r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1))
                for i in range(4):
                    (ax, ay), (bx, by) = corners[i], corners[(i + 1) % 4]
                    add(ax, ay, bx, by)
            elif op == "qu":
                q = item[1]
                corners = ((q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y))
                for i in range(4):
                    (ax, ay), (bx, by) = corners[i], corners[(i + 1) % 4]
                    add(ax, ay, bx, by)
            elif op == "c":
                p0, p1, p2, p3 = item[1], item[2], item[3], item[4]
                prev = (p0.x, p0.y)
                for i in range(1, _BEZIER_STEPS + 1):
                    t = i / _BEZIER_STEPS
                    u = 1 - t
                    x = u*u*u*p0.x + 3*u*u*t*p1.x + 3*u*t*t*p2.x + t*t*t*p3.x
                    y = u*u*u*p0.y + 3*u*u*t*p1.y + 3*u*t*t*p2.y + t*t*t*p3.y
                    add(prev[0], prev[1], x, y)
                    prev = (x, y)
    return out


def _outside(rect, region) -> bool:
    """True when a box lies wholly outside the sheet's drawing region."""
    x0, y0, x1, y1 = rect
    rx0, ry0, rx1, ry1 = region
    return x1 <= rx0 or x0 >= rx1 or y1 <= ry0 or y0 >= ry1


def _inside(rect, region) -> bool:
    x0, y0, x1, y1 = rect
    rx0, ry0, rx1, ry1 = region
    return x0 >= rx0 and x1 <= rx1 and y0 >= ry0 and y1 <= ry1


def read_glyphs(path: str, sheet: DetectedSheet) -> list[LegendGlyph]:
    """The symbol legend on one sheet, as normalized templates.

    A `legend` sheet is read **inside** its drawing region; a `plan`
    sheet is read **outside** its drawing region.

    Both exclusions are the same one: `sheet.region` is the page minus
    its border and minus the located title-block strip, and the title
    block is never legend content. Scanning a legend sheet whole reads
    the strip's own stacked labels -- "PROJECT NO.", the sheet number,
    the issue stamp -- as descriptions and pairs each with whatever
    border rules sit left of it; on Unalaska E0.1 that was 23 templates
    built out of the title block, one of them 1,185 segments of drawing
    border. The margin is where a set with no legend sheet of its own
    puts the block, which is why a plan sheet is read there and nowhere
    else: taking a plan's own devices as templates would match them
    against themselves and confidently count nothing new.

    Any other kind, and any sheet nobody could read, yields nothing.
    """
    if sheet.unreadable_reason or sheet.kind not in ("legend", "plan"):
        return []

    doc = pymupdf.open(path)
    try:
        page = doc[sheet.page_index]
        w, h = sheet.width_pt, sheet.height_pt
        all_words = visual_words(page)

        if sheet.kind == "legend":
            area = (w * _BORDER, h * _BORDER, w * (1 - _BORDER), h * (1 - _BORDER))
            keep, reject = _inside, None
        else:
            # The margin, minus the title block that occupies most of
            # it. Without the second cut this path reads the strip's own
            # stacked labels -- the engineer's address, "PROJECT NO.",
            # the issue stamp -- as fourteen legend rows on a sheet that
            # has no legend at all.
            area = sheet.region
            keep = _outside
            located = title_block.locate(all_words, w, h)
            reject = located.strip if located else None

        def wanted(rect):
            return keep(rect, area) and not (reject and not _outside(rect, reject))

        words = [x for x in all_words if wanted((x.x0, x.y0, x.x1, x.y1))]
        rows = _rows(_lines(words))
        if not rows:
            return []

        segments = [s for s in _segments(page) if wanted(s[0])]

        glyphs: list[LegendGlyph] = []
        for x0, y0, x1, y1, text in rows:
            height = y1 - y0
            pad = height * _ROW_Y_PAD
            bx0, bx1 = x0 - GLYPH_ROW_WINDOW, x0 - _TEXT_GAP
            by0, by1 = y0 - pad, y1 + pad
            picked = [
                seg for (sx0, sy0, sx1, sy1), seg in segments
                if sx0 >= bx0 and sx1 <= bx1 and sy0 >= by0 and sy1 <= by1
            ]
            if not MIN_GLYPH_SEGMENTS <= len(picked) <= MAX_GLYPH_SEGMENTS:
                continue
            xs = [v for s in picked for v in (s[0], s[2])]
            ys = [v for s in picked for v in (s[1], s[3])]
            glyphs.append(LegendGlyph(
                description=text.strip(),
                shape=normalize(Shape(tuple(picked))),
                rect=(min(xs), min(ys), max(xs), max(ys)),
                page_index=sheet.page_index,
            ))

        if sheet.kind == "legend" and not glyphs:
            # Loud, because the alternative is a pass that matches
            # nothing and reports a clean sheet (spec 6.2). Internal:
            # never rendered to an estimator.
            log.warning(
                "legend sheet %s yielded no glyph templates (%d text rows read)",
                sheet.number or f"page {sheet.page_index}", len(rows),
            )
        return glyphs
    finally:
        doc.close()
