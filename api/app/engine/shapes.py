"""The shape metric: how close two drawn things are to being the same thing.

One scoring function serves both sources Counting v2 reads candidates
from -- paths clustered out of a vector page, and connected components
found in a rendered scan -- which is what makes a count off a clean
Revit export and a count off a photocopy comparable at all.

The metric is deliberately crude: normalize both shapes to a unit box,
draw each into a small square grid of cells, and take the intersection
over the union of the cells they occupy. A threshold on an IoU is
something a person can be shown and argue with. A learned embedding
distance is not, and this product has to be able to say why it counted
something.

No numpy. The occupancy grid is a frozenset of occupied cells and the
IoU is `len(a & b) / len(a | b)` -- the same formula, in the standard
library. numpy is not in api/requirements.txt, and a dependency added
here would land in the API image as well as the worker's; spec 7 says
prefer none.

docs/specs/every-symbol-the-legend-names.md 6.3.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# How far apart two sampled points along a segment may be, in the
# normalized unit-box frame, before the walk can skip a cell. A grid of
# n cells has cells 1/n wide, so stepping at half a cell width cannot
# step over one. Expressed against the grid rather than as a constant so
# it stays correct at any n a caller picks.
_SUBCELL_STEPS = 2


@dataclass(frozen=True)
class Shape:
    """A drawn thing, as line segments. `(x0, y0, x1, y1)` per segment.

    Frozen because a normalized Shape is cached and compared against many
    others; a mutable one would let a caller's edit reach every holder.
    Curves are flattened to segments by whoever builds the Shape -- this
    module does not know what a bezier is, and does not need to.
    """

    segments: tuple[tuple[float, float, float, float], ...]

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) over every endpoint. (0, 0, 0, 0) when empty."""
        if not self.segments:
            return (0.0, 0.0, 0.0, 0.0)
        xs = [v for s in self.segments for v in (s[0], s[2])]
        ys = [v for s in self.segments for v in (s[1], s[3])]
        return (min(xs), min(ys), max(xs), max(ys))


def normalize(shape: Shape) -> Shape:
    """Centre on the bbox's middle and scale its longest side to 1.0.

    Scaling by the *longest* side rather than each axis independently is
    what keeps a tall rectangle from normalizing onto a square: aspect
    ratio is most of what separates one electrical glyph from another,
    and squashing it away would make every rectangular device identical.

    A shape with no extent in either axis cannot be scaled. It is
    returned unchanged rather than raising, so a degenerate candidate --
    a zero-length path, which real drawings do contain -- scores 0.0
    through the empty-union rule in `score` instead of killing the sheet.
    """
    x0, y0, x1, y1 = shape.bbox
    span = max(x1 - x0, y1 - y0)
    if span <= 0:
        return shape
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return Shape(tuple(
        ((sx0 - cx) / span, (sy0 - cy) / span, (sx1 - cx) / span, (sy1 - cy) / span)
        for sx0, sy0, sx1, sy1 in shape.segments
    ))


def occupancy(shape: Shape, n: int) -> frozenset[tuple[int, int]]:
    """The cells of an n x n grid that a normalized shape's strokes cross.

    A walk along each segment, not a fill: an electrical glyph is strokes
    on paper, and filling the region a switch's outline encloses would
    make it indistinguishable from a solid block of the same silhouette.

    The grid spans [-0.5, 0.5] in both axes, which is where `normalize`
    puts a shape's longest side.

    A point outside that range is **dropped, not clamped**. Clamping looks
    like the forgiving choice and is the dangerous one: it folds geometry
    that is nowhere near the grid onto its border, where it overlaps
    whatever the other shape happens to draw along that edge. A degenerate
    path -- which real drawings do contain -- then scores a small nonzero
    IoU against every glyph with an outline, instead of the zero it
    deserves. Dropping gives a never-normalized shape an empty grid, and
    `score`'s union rule turns that into 0.0.
    """
    cells: set[tuple[int, int]] = set()
    step = 1.0 / (n * _SUBCELL_STEPS)
    for x0, y0, x1, y1 in shape.segments:
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(length / step) + 1)
        for i in range(steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            if not (-0.5 <= x <= 0.5 and -0.5 <= y <= 0.5):
                continue
            # A coordinate at exactly +0.5 -- the normalized maximum, hit
            # by every shape's longest side -- indexes to n, one past the
            # last cell. That single boundary case is clamped; anything
            # genuinely outside was dropped above.
            cells.add((min(n - 1, int((x + 0.5) * n)), min(n - 1, int((y + 0.5) * n))))
    return frozenset(cells)


def rotations(shape: Shape) -> tuple[Shape, Shape, Shape, Shape]:
    """The shape at 0, 90, 180 and 270 degrees about the origin, in order.

    Four, not an arbitrary angle, because a drafter places a symbol
    axis-aligned: a receptacle on a north wall and the same receptacle on
    an east wall are the same block turned a right angle. Mirroring is
    deliberately absent -- a mirrored electrical glyph is usually a
    different device, not the same one seen from behind.
    """
    def turn(s: Shape) -> Shape:
        return Shape(tuple((-y0, x0, -y1, x1) for x0, y0, x1, y1 in s.segments))

    a = shape
    b = turn(a)
    c = turn(b)
    d = turn(c)
    return (a, b, c, d)


def score(a: Shape, b: Shape, n: int) -> float:
    """Best intersection-over-union of `a`'s four rotations against `b`.

    Both shapes are expected normalized; the caller does that once and
    reuses the result, because normalizing inside here would redo it on
    every comparison and there are tens of thousands per sheet.

    Returns 0.0 when the union is empty -- two shapes that occupy no
    cells between them are not "perfectly alike", they are nothing, and
    1.0 there would make every degenerate path match every glyph.
    """
    target = occupancy(b, n)
    best = 0.0
    for turned in rotations(a):
        cells = occupancy(turned, n)
        union = len(cells | target)
        if not union:
            continue
        iou = len(cells & target) / union
        if iou > best:
            best = iou
    return best
