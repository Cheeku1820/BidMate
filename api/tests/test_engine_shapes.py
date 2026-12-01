"""The shape metric Counting v2 scores a candidate against a legend glyph.

Pure geometry: no PDF, no corpus, no I/O. Hand-built squares and
triangles are the whole fixture set, which is what lets this module's
thresholds be reasoned about before any real drawing is involved.

docs/specs/every-symbol-the-legend-names.md 6.3.
"""

from app.engine.shapes import Shape, normalize, score


def test_normalize_is_translation_and_scale_invariant():
    small = Shape(((0, 0, 1, 0), (1, 0, 1, 1), (1, 1, 0, 1), (0, 1, 0, 0)))
    big_offset = Shape(((50, 50, 90, 50), (90, 50, 90, 90), (90, 90, 50, 90), (50, 90, 50, 50)))
    assert score(normalize(small), normalize(big_offset), 32) == 1.0


def test_score_is_one_for_a_shape_against_itself():
    tri = Shape(((0, 0, 4, 0), (4, 0, 2, 3), (2, 3, 0, 0)))
    assert score(normalize(tri), normalize(tri), 32) == 1.0


def test_score_separates_a_square_from_a_triangle():
    sq = normalize(Shape(((0, 0, 1, 0), (1, 0, 1, 1), (1, 1, 0, 1), (0, 1, 0, 0))))
    tri = normalize(Shape(((0, 0, 4, 0), (4, 0, 2, 3), (2, 3, 0, 0))))
    assert score(sq, tri, 32) < 0.6


def test_a_right_angle_rotation_still_matches():
    el = normalize(Shape(((0, 0, 2, 0), (0, 0, 0, 1))))
    turned = normalize(Shape(((0, 0, 0, 2), (0, 0, -1, 0))))
    assert score(el, turned, 32) > 0.9


def test_score_is_deterministic_across_calls():
    tri = normalize(Shape(((0, 0, 4, 0), (4, 0, 2, 3), (2, 3, 0, 0))))
    sq = normalize(Shape(((0, 0, 1, 0), (1, 0, 1, 1), (1, 1, 0, 1), (0, 1, 0, 0))))
    assert [score(tri, sq, 32) for _ in range(5)].count(score(tri, sq, 32)) == 5


def test_a_degenerate_shape_scores_zero_rather_than_dividing_by_zero():
    point = Shape(((3, 3, 3, 3),))
    sq = normalize(Shape(((0, 0, 1, 0), (1, 0, 1, 1), (1, 1, 0, 1), (0, 1, 0, 0))))
    assert score(normalize(point), sq, 32) == 0.0
