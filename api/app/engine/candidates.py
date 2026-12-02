"""Every symbol-sized drawn thing on a plan page, found in one walk.

The other half of the match. `glyphs.py` reads what the legend defines;
this reads what the plan actually draws, as clusters of nearby paths
that are about the size of a symbol. Neither knows what anything is --
Task 4 scores one against the other, and Classification names the
result.

Two properties shape the whole module, and both come from the corpus
rather than from taste:

**The walk streams.** `page.get_cdrawings()` returns a list, and on
Pulte E-210 -- 1,681,411 paths, the densest plan sheet in the corpus --
that list costs 2,551 MB. `docker-compose.yml` runs the worker at
`mem_limit: 2g`, so building it does not make the job slow, it makes
the job killed. The same call takes a `callback`, which hands over one
path at a time and costs 1 MB for the same page. Everything here is
built around consuming a path and letting it go.

**A cluster is found by grid, not by comparison.** Bucketing each path
into a `CLUSTER_GAP`-sized cell and merging touching cells is linear in
path count. Comparing paths pairwise is not, and at 1.68M paths the
difference is the sheet job's whole budget.

docs/specs/every-symbol-the-legend-names.md 6.1, 6.7.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pymupdf

from .shapes import Shape, normalize

log = logging.getLogger(__name__)

# Paths whose cells are this close belong to one drawn thing, in points.
#
# A symbol is several strokes that a drafter sees as one mark -- a
# circle plus its bisecting line, a box plus the letter inside it -- and
# the gap between those strokes is what this has to span without also
# spanning the gap to the next symbol.
#
# Measured on Unalaska E4.1, E2.1 and E3.1 and on Kittles EL101, as
# candidates returned at each cell size:
#
#      gap   E4.1   E2.1   E3.1  EL101
#        2   5216   4783   5115   2275
#        3   3617   3279   3544   1719
#        4   2631   2443   2554   1179
#        6   1337   1284   1247    409
#        8    588    638    534    287
#       12    234    260    235     88
#       20     48     53     56     35
#
# **There is no plateau here, and this is not a measured constant in the
# sense the other two are.** Every increase merges more neighbours, and
# the fall is smooth and steep because a plan's marks are not separated
# by any one distance -- furniture, hatching and devices all sit at
# different spacings. By 12 the page has collapsed into a few hundred
# blobs, each welded from several unrelated things.
#
# What the corpus does fix is the scale to work at. A legend glyph's own
# internal stroke gaps are under 2 pt, so the value must exceed that or
# a circle and its bisecting line become two candidates; and it must
# stay well under the ~10 pt that separates a device from its
# neighbouring device, or the two weld together.
#
# 4 is the midpoint of that window in log terms. It fails toward
# splitting one symbol into two candidates -- both of which still score
# against the legend, at worst producing a double count a reviewer can
# see -- rather than toward welding two symbols into one shape that
# matches neither, which is silent. Spec section 8 carries what would
# replace a single global gap.
CLUSTER_GAP = 4.0

# A cluster smaller than this is a dot, a hatch tick, or the join
# between two wall segments; larger than this is a wall, a room, or a
# furniture run. Both in points, measured on the same four sheets.
#
# The legend is what says how big a symbol is, and it is the right
# authority: a device is drawn on the plan at roughly the size it is
# drawn in the legend. Across the 500 templates Task 2 reads from the
# four legend sheets, the glyph rect's longest side runs
#
#     min 5.2    5th pct 10.8    median 31.6    95th pct 126.0
#
# Candidates returned at each bound, on the same four plan sheets:
#
#   MIN_SPAN   E4.1   E2.1   E3.1  EL101
#          1   2661   2467   2590   1225
#          2   2645   2457   2564   1201
#          3   2631   2443   2554   1179
#          4   2602   2334   2520   1160
#          6   2526   2242   2433   1108
#
#   MAX_SPAN   E4.1   E2.1   E3.1  EL101
#         30   2250   2039   2201   1108
#         40   2535   2345   2462   1140
#         60   2608   2416   2529   1155
#         80   2631   2443   2554   1179
#        120   2647   2457   2565   1185
#        240   2664   2473   2570   1181
#
# MIN_SPAN barely moves anything -- 5% across its whole range -- because
# the sub-3 pt marks it removes are mostly swallowed into a neighbouring
# cluster rather than standing alone. It is set at 3 because the
# smallest thing the legend defines is 5.2 pt, so 3 is comfortably below
# any real symbol while still discarding a lone hatch tick.
#
# MAX_SPAN climbs steeply to 60 and is flat from there: the climb is
# real symbols being admitted, the flat is nothing left to admit. It is
# set at 120 rather than at the knee because 120 is the legend's own
# 95th percentile -- the widest things it defines, like the
# site-lighting pole run -- and because 80 to 240 costs under 1% more
# candidates, so erring high is nearly free.
#
# The two fail in opposite directions, which is why they are not set the
# same way. MIN_SPAN too high silently drops a real small device.
# MAX_SPAN too high admits furniture, which is visible and gets rejected
# by scoring against the legend. Both therefore err toward keeping more.
MIN_SPAN = 3.0
MAX_SPAN = 120.0

# The most segments one candidate may carry. A cluster denser than any
# legend glyph is hatching or a furniture block that happened to fall
# inside MAX_SPAN, and scoring it against every template is work spent
# to reject it. `glyphs.MAX_GLYPH_SEGMENTS` is 200 for the same reason
# from the other side; this is deliberately the same number, because a
# candidate that could never resemble any template is not worth keeping.
MAX_SEGMENTS = 200

# A cubic bezier, flattened. Matches glyphs.py: the scoring grid's cells
# are a thirty-second of the shape's longest side, and a finer
# flattening moves none of them.
_BEZIER_STEPS = 4

# Above this many paths on one page, say so. Not a cap -- every path is
# still walked -- but a page an order of magnitude past the rest of the
# corpus is worth a line in the log when a sheet later reads oddly.
_BUSY_PAGE = 500_000


@dataclass(frozen=True)
class Candidate:
    """One drawn thing on a plan page that is about the size of a symbol.

    `shape` is normalized into the unit box, ready to score against a
    legend glyph. `cx`/`cy`/`bbox` stay in visual-frame page points,
    because that is where the mark goes if this turns out to be a device.
    """

    shape: Shape
    cx: float
    cy: float
    bbox: tuple[float, float, float, float]


class _Cells:
    """Union-find over occupied grid cells.

    Keyed by cell rather than by path: a page has far fewer occupied
    cells than paths, and merging whole cells is what keeps the walk
    linear. Two cells are joined when they touch, including diagonally,
    so a stroke crossing a cell boundary does not split its symbol.
    """

    def __init__(self):
        self.parent: dict[tuple[int, int], tuple[int, int]] = {}
        self.segments: dict[tuple[int, int], list] = {}

    def find(self, c):
        root = c
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[c] != root:          # path compression, iterative
            self.parent[c], c = root, self.parent[c]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # Smaller key adopts, so the result does not depend on the
            # order paths arrived in. Determinism is a test, not a hope.
            lo, hi = (ra, rb) if ra < rb else (rb, ra)
            self.parent[hi] = lo

    def add(self, cell, segs):
        if cell not in self.parent:
            self.parent[cell] = cell
            self.segments[cell] = []
        self.segments[cell].extend(segs)


def _path_segments(items, xf) -> list[tuple[float, float, float, float]]:
    """One path's items as visual-frame segments.

    `get_cdrawings` reports in the unrotated mediabox frame, as plain
    tuples rather than Points. Everything the engine reasons about is
    visual, so the rotation is applied here -- the correction
    `page_frame.py` exists to centralize.

    `xf` is the matrix as six floats, applied inline, rather than a
    `pymupdf.Matrix` applied to `pymupdf.Point` objects. The arithmetic
    is identical; the difference is two object allocations per segment,
    which on a 1.68M-path page is 3.4 million of them. That alone was
    most of the gap between this walk and the sheet job's budget.
    """
    a, b, c, d, e, f = xf
    out = []

    def add(ax, ay, bx, by):
        out.append((a*ax + c*ay + e, b*ax + d*ay + f,
                    a*bx + c*by + e, b*bx + d*by + f))

    for item in items:
        op = item[0]
        if op == "l":
            add(item[1][0], item[1][1], item[2][0], item[2][1])
        elif op == "re":
            x0, y0, x1, y1 = item[1]
            pts = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
            for i in range(4):
                add(*pts[i], *pts[(i + 1) % 4])
        elif op == "qu":
            q = item[1]
            pts = (tuple(q[0]), tuple(q[1]), tuple(q[3]), tuple(q[2]))
            for i in range(4):
                add(*pts[i], *pts[(i + 1) % 4])
        elif op == "c":
            (px, py), p1, p2, p3 = item[1], item[2], item[3], item[4]
            for i in range(1, _BEZIER_STEPS + 1):
                t = i / _BEZIER_STEPS
                u = 1 - t
                x = u*u*u*px + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t*t*t*p3[0]
                y = u*u*u*py + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t*t*t*p3[1]
                add(px, py, x, y)
                px, py = x, y
    return out


def vector_candidates(page: pymupdf.Page, region: tuple[float, float, float, float]) -> list[Candidate]:
    """Every symbol-sized cluster of paths inside `region`, ordered.

    One streaming walk of the page, then one pass over the occupied
    cells. Ordered by `(cy, cx)` so the same page twice gives the same
    list -- Counting is tested, not trained, and a count that moves
    between runs cannot be asserted against.
    """
    m = page.rotation_matrix
    xf = (m.a, m.b, m.c, m.d, m.e, m.f)
    rx0, ry0, rx1, ry1 = region
    cells = _Cells()
    walked = 0

    def consume(path):
        nonlocal walked
        walked += 1
        rect = path.get("rect")
        if not rect:
            return
        # The path's own bbox, in the visual frame. A single path wider
        # than MAX_SPAN is a wall or a furniture run; it is dropped here
        # rather than after clustering, which is what stops one wall
        # from chaining a whole elevation of cells together.
        #
        # Transformed as four floats rather than through a
        # `pymupdf.Rect`: a rotation by a right angle can swap the
        # corners' order, so the min/max is taken after rotating rather
        # than assuming x0 < x1 still holds.
        ax = xf[0]*rect[0] + xf[2]*rect[1] + xf[4]
        ay = xf[1]*rect[0] + xf[3]*rect[1] + xf[5]
        bx = xf[0]*rect[2] + xf[2]*rect[3] + xf[4]
        by = xf[1]*rect[2] + xf[3]*rect[3] + xf[5]
        if ax > bx:
            ax, bx = bx, ax
        if ay > by:
            ay, by = by, ay
        if bx - ax > MAX_SPAN or by - ay > MAX_SPAN:
            return
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        if not (rx0 <= cx <= rx1 and ry0 <= cy <= ry1):
            return
        segs = _path_segments(path.get("items") or (), xf)
        if segs:
            cells.add((int(cx // CLUSTER_GAP), int(cy // CLUSTER_GAP)), segs)

    page.get_cdrawings(callback=consume)

    if walked >= _BUSY_PAGE:
        log.info("dense plan page: %d paths walked, %d occupied cells", walked, len(cells.parent))

    # Join touching cells. Only the four already-seen neighbours are
    # tested -- the other four get the same edge from the other side, so
    # testing eight would do each join twice for the same result.
    for cell in cells.parent:
        cx, cy = cell
        for dx, dy in ((-1, 0), (-1, -1), (0, -1), (1, -1)):
            other = (cx + dx, cy + dy)
            if other in cells.parent:
                cells.union(cell, other)

    grouped: dict[tuple[int, int], list] = {}
    for cell in cells.parent:
        grouped.setdefault(cells.find(cell), []).extend(cells.segments[cell])

    out = []
    for segs in grouped.values():
        if len(segs) > MAX_SEGMENTS:
            continue
        xs = [v for s in segs for v in (s[0], s[2])]
        ys = [v for s in segs for v in (s[1], s[3])]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        span = max(x1 - x0, y1 - y0)
        if not MIN_SPAN <= span <= MAX_SPAN:
            continue
        out.append(Candidate(
            shape=normalize(Shape(tuple(segs))),
            cx=(x0 + x1) / 2, cy=(y0 + y1) / 2, bbox=(x0, y0, x1, y1),
        ))

    out.sort(key=lambda c: (c.cy, c.cx))
    return out
