"""Candidates: every symbol-sized drawn thing on a plan page.

A note on the count test. The plan asked for a hand-counted symbol
total on a real plan sheet. There isn't one to count: a candidate is a
symbol-*sized* cluster, and an architectural plan is full of furniture,
door swings, grid bubbles and sheet-note callouts that are exactly that
size. Unalaska E4.1 carries perhaps a dozen devices and several hundred
symbol-sized clusters, and which of those a person would call "a
symbol" is the question Classification answers later, not one this
module can be judged against. Writing down a number and calling it
hand-counted would be the fitted constant the plan's own prerequisite
forbids.

So exactness is asserted where it can be: a page whose symbols we drew
ourselves, the same way `test_engine_counting.py` does it. The real
sheets carry the properties that *are* checkable on them -- region,
span, determinism, and the two Review Focus 3 budgets.

docs/specs/every-symbol-the-legend-names.md 6.1, 6.7.
"""

import os
import time
import tracemalloc

import pymupdf
import pytest

from app.engine import documents
from app.engine.candidates import MAX_SPAN, MIN_SPAN, Candidate, vector_candidates
from app.engine.contracts import DetectedSheet
from tests.bid_set import VECTOR_SETS, corpus_path

UNALASKA = VECTOR_SETS["unalaska"]
PULTE = VECTOR_SETS["pulte_sagebriar"]


def _skip_unless(rel):
    if not os.path.exists(corpus_path(rel)):
        pytest.skip(f"corpus set not present: {rel}")


def _plan(rel, number):
    _skip_unless(rel)
    path = corpus_path(rel)
    sheet = next(s for s in documents.detect_sheets(path) if s.number == number)
    return pymupdf.open(path)[sheet.page_index], sheet


@pytest.fixture(scope="module")
def unalaska_plan():
    return _plan(UNALASKA, "E4.1")


@pytest.fixture(scope="module")
def densest_plan():
    """Pulte E-210: 1,681,411 paths, the densest plan sheet in the
    corpus by an order of magnitude. The plan's Review Focus 3 named a
    165k-path page; this one is ten times that."""
    return _plan(PULTE, "E-210")


@pytest.fixture
def drawn_sheet(tmp_path):
    """Twelve symbols we placed, plus three things that are not symbols:
    a wall far longer than MAX_SPAN, a stray dot far under MIN_SPAN, and
    a symbol outside the drawing region."""
    doc = pymupdf.open()
    page = doc.new_page(width=1000, height=800)
    for i in range(12):
        cx, cy = 120 + (i % 4) * 150, 150 + (i // 4) * 150
        page.draw_circle((cx, cy), 9)
        page.draw_line((cx - 9, cy), (cx + 9, cy))
        page.draw_line((cx, cy - 9), (cx, cy + 9))
    page.draw_line((60, 700), (940, 700))        # a wall
    page.draw_circle((500, 740), 0.3)            # a dot
    page.draw_circle((975, 400), 9)              # outside the region
    page.draw_line((966, 400), (984, 400))
    path = tmp_path / "drawn.pdf"
    doc.save(path)
    return str(path), DetectedSheet(
        page_index=0, number="E1.1", title="test", discipline="Electrical",
        scale="", width_pt=1000, height_pt=800, region=(30, 30, 950, 770), kind="plan",
    )


def test_finds_every_symbol_on_a_page_whose_symbols_we_drew(drawn_sheet):
    path, sheet = drawn_sheet
    page = pymupdf.open(path)[0]
    assert len(vector_candidates(page, sheet.region)) == 12


def test_a_wall_is_too_large_to_be_a_candidate(unalaska_plan):
    page, sheet = unalaska_plan
    cands = vector_candidates(page, sheet.region)
    assert cands, "the sheet draws something"
    for c in cands:
        assert c.bbox[2] - c.bbox[0] <= MAX_SPAN
        assert c.bbox[3] - c.bbox[1] <= MAX_SPAN
        assert max(c.bbox[2] - c.bbox[0], c.bbox[3] - c.bbox[1]) >= MIN_SPAN


def test_candidates_are_inside_the_drawing_region(unalaska_plan):
    """Title-block and border geometry is not a device."""
    page, sheet = unalaska_plan
    x0, y0, x1, y1 = sheet.region
    assert all(x0 <= c.cx <= x1 and y0 <= c.cy <= y1
               for c in vector_candidates(page, sheet.region))


def test_the_same_page_twice_gives_the_same_candidates(unalaska_plan):
    page, sheet = unalaska_plan
    a = vector_candidates(page, sheet.region)
    b = vector_candidates(page, sheet.region)
    assert [(c.cx, c.cy) for c in a] == [(c.cx, c.cy) for c in b]


# Review Focus 3
def test_a_very_dense_page_completes_within_the_sheet_job_budget(densest_plan):
    page, sheet = densest_plan
    start = time.monotonic()
    vector_candidates(page, sheet.region)
    assert time.monotonic() - start < 20.0


# Review Focus 3, the half that is a container limit rather than a clock
def test_a_very_dense_page_does_not_hold_every_path_in_memory(densest_plan):
    """`page.get_cdrawings()` materializes 1.68M path dicts for this
    sheet -- measured at +2,551 MB, on a worker `docker-compose.yml`
    caps at `mem_limit: 2g`. Reading it that way does not run slowly in
    the container; it is killed. The walk has to stream.

    The streaming walk peaks at 342 MB on this page, nearly all of it
    the retained segments rather than the paths. The ceiling is set at
    1 GB: three times what the walk needs, and a quarter of what the
    mistake costs, so it fails on the mistake and not on an allocator's
    mood.

    tracemalloc roughly quadruples the wall clock, so the budget above
    is measured in its own test rather than here."""
    page, sheet = densest_plan
    tracemalloc.start()
    try:
        vector_candidates(page, sheet.region)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 1024 * 1024 * 1024


def test_candidates_are_normalized_into_the_unit_box(unalaska_plan):
    """What Task 4 scores against a legend glyph. The candidate keeps
    its page coordinates in `cx`/`cy`/`bbox`; only `shape` is unitless."""
    page, sheet = unalaska_plan
    for c in vector_candidates(page, sheet.region)[:200]:
        xs = [v for s in c.shape.segments for v in (s[0], s[2])]
        ys = [v for s in c.shape.segments for v in (s[1], s[3])]
        assert max(max(xs) - min(xs), max(ys) - min(ys)) == pytest.approx(1.0)
