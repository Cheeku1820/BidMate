"""The drawn half of the legend, read off a real sheet and off traps.

Two tests run against the corpus and skip without it, the way
`test_corpus_sheets.py` guards its own. The rest are synthetic sheets
built here, because the corpus turned out not to contain the two layouts
the spec asks about -- see the comments on each.

docs/specs/every-symbol-the-legend-names.md 6.2.
"""

import os

import pymupdf
import pytest

from app.engine import documents
from app.engine.contracts import DetectedSheet
from app.engine.glyphs import MIN_GLYPH_SEGMENTS, read_glyphs
from tests.bid_set import VECTOR_SETS, corpus_path

UNALASKA = VECTOR_SETS["unalaska"]

# Counted by eye off a 1.75x render of Unalaska E0.1, column by column,
# before any of this module was written: LIGHTING 27 rows, POWER 32
# (five receptacle mountings, five receptacle types, twenty-two
# electrical devices; the three underlined sub-headers carry no glyph
# and are not rows), SPECIAL SYSTEMS 40. The GENERAL column is excluded
# from the count -- it holds drafting conventions drawn as annotated
# diagrams with leader lines, not a glyph-per-description table, and
# whatever it yields is neither a device nor predictable by eye.
#
# So this is a floor, not an equality: every device symbol the legend
# defines must come back, and GENERAL may add to it.
UNALASKA_DEVICE_ROWS = 99


def _skip_unless(rel):
    if not os.path.exists(corpus_path(rel)):
        pytest.skip(f"corpus set not present: {rel}")


@pytest.fixture(scope="module")
def unalaska_sheets():
    _skip_unless(UNALASKA)
    return corpus_path(UNALASKA), documents.detect_sheets(corpus_path(UNALASKA))


@pytest.fixture(scope="module")
def unalaska_legend(unalaska_sheets):
    path, sheets = unalaska_sheets
    return path, next(s for s in sheets if s.number == "E0.1")


def test_reads_every_symbol_row_off_a_real_legend_sheet(unalaska_legend):
    path, sheet = unalaska_legend
    assert len(read_glyphs(path, sheet)) >= UNALASKA_DEVICE_ROWS


def test_a_glyph_carries_the_description_beside_it(unalaska_legend):
    path, sheet = unalaska_legend
    descriptions = " | ".join(g.description.lower() for g in read_glyphs(path, sheet))
    # One from each of the three device columns, so a reader that finds
    # only the first block on the page cannot pass.
    assert "receptacle" in descriptions          # POWER
    assert "lighting fixture" in descriptions    # LIGHTING
    assert "smoke detector" in descriptions      # SPECIAL SYSTEMS


def test_every_glyph_is_normalized_into_the_unit_box(unalaska_legend):
    """What Task 4 scores against. A template still in page points would
    match nothing, and would do it silently."""
    for g in read_glyphs(*unalaska_legend):
        xs = [v for s in g.shape.segments for v in (s[0], s[2])]
        ys = [v for s in g.shape.segments for v in (s[1], s[3])]
        assert max(max(xs) - min(xs), max(ys) - min(ys)) == pytest.approx(1.0)


# Review Focus 1
def test_a_sheet_with_no_legend_block_returns_nothing_rather_than_noise(unalaska_sheets):
    """United Utility's E-101 would be the honest fixture -- it carries
    two prose blocks headed "LIGHTING GENERAL NOTES" and "KEYNOTES" and
    no legend -- but Unalaska's own power plan is in the same file the
    other corpus tests already open. Both are text rows with no glyph
    beside them, which is the trap: a reader that pairs any text with
    any nearby path returns a page full of wall segments."""
    path, sheets = unalaska_sheets
    plan = next(s for s in sheets if s.number == "E3.1")
    assert read_glyphs(path, plan) == []


def _sheet(width, height, kind, region=None):
    return DetectedSheet(
        page_index=0, number="E0.1", title="test", discipline="Electrical",
        scale="", width_pt=width, height_pt=height,
        region=region or (width * 0.03, height * 0.03, width * 0.97, height * 0.97),
        kind=kind,
    )


def _receptacle(page, cx, cy, r=9):
    """A circle bisected by a stem -- enough segments to clear
    MIN_GLYPH_SEGMENTS, and shaped like something a drafter would draw."""
    page.draw_circle((cx, cy), r)
    page.draw_line((cx - r, cy), (cx + r, cy))
    page.draw_line((cx, cy - r), (cx, cy + r))


def test_reads_a_legend_block_drawn_in_a_plan_sheets_margin(tmp_path):
    """Spec 6.2 expects sets that put the legend in a plan sheet's
    margin rather than on a sheet of its own. **No set in this corpus
    does** -- every "SYMBOL"/"LEGEND" hit on a plan sheet across the five
    vector sets turned out to be the word inside prose ("...ELECTRICAL
    SYMBOLS AND ADDITIONAL GENERAL NOTES", "...NOTES, LEGENDS, AND").
    So the layout is built here rather than asserted against a set that
    does not contain it; the measurement is recorded in the spec.

    The margin is everything outside `sheet.region`. A glyph inside the
    drawing area must not be read as a template -- that is the devices
    on the plan teaching the matcher to find themselves."""
    doc = pymupdf.open()
    page = doc.new_page(width=1000, height=800)
    region = (30, 30, 800, 770)
    # The legend block, in the margin strip right of the drawing area.
    for i, text in enumerate(("DUPLEX RECEPTACLE", "SINGLE POLE SWITCH")):
        y = 120 + i * 60
        _receptacle(page, 845, y)
        page.insert_text((870, y + 3), text, fontsize=7)
    # A device on the plan itself, inside the region: not a template.
    _receptacle(page, 400, 400)
    path = tmp_path / "corner.pdf"
    doc.save(path)

    glyphs = read_glyphs(str(path), _sheet(1000, 800, "plan", region))
    assert [g.description for g in glyphs] == ["DUPLEX RECEPTACLE", "SINGLE POLE SWITCH"]


# Review Focus 2
def test_a_right_hand_glyph_column_yields_no_false_templates(tmp_path):
    """A legend whose glyphs sit to the RIGHT of their text. Nothing is
    in the window left of each description except the previous row's
    words, so the reader must return nothing rather than cropping
    letter-shapes and calling them symbols."""
    doc = pymupdf.open()
    page = doc.new_page(width=1000, height=800)
    for i, text in enumerate(("DUPLEX RECEPTACLE", "SINGLE POLE SWITCH", "JUNCTION BOX")):
        y = 120 + i * 60
        page.insert_text((200, y + 3), text, fontsize=7)
        _receptacle(page, 420, y)
    path = tmp_path / "mirrored.pdf"
    doc.save(path)

    glyphs = read_glyphs(str(path), _sheet(1000, 800, "legend"))
    assert all(len(g.shape.segments) >= MIN_GLYPH_SEGMENTS for g in glyphs)
    assert glyphs == []


def test_an_unreadable_sheet_yields_no_templates(tmp_path):
    """A scan has no paths to read. Counting already returns [] for
    one; a template reader that did not would pair the page's two image
    blocks with its stamped title-block text."""
    doc = pymupdf.open()
    page = doc.new_page(width=1000, height=800)
    _receptacle(page, 845, 120)
    page.insert_text((870, 123), "DUPLEX RECEPTACLE", fontsize=7)
    path = tmp_path / "scan.pdf"
    doc.save(path)

    sheet = DetectedSheet(
        page_index=0, number="", title="Scanned sheet", discipline="Electrical",
        scale="", width_pt=1000, height_pt=800, region=(30, 30, 970, 770),
        kind="other", unreadable_reason=documents.SCANNED_REASON,
    )
    assert read_glyphs(str(path), sheet) == []
