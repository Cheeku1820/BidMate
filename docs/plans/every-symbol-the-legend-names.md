# Every symbol the legend names — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Count and locate electrical symbols by matching the shapes the drawing set's own legend defines, so an untagged symbol stops being invisible and a scanned sheet stops counting zero.

**Architecture:** Counting v2 runs beside the existing tag pass, not instead of it. Glyphs are cropped from the legend into templates; each plan page's paths are walked **once** into candidates; one occupancy-grid IoU scores both vector candidates and raster components against those templates; matches merge into the tag clusters with the drafter's written tag always winning. Output is the unchanged `DeviceCluster` contract, so Classification never learns which pass found what.

**Tech Stack:** Python 3, `pymupdf` (already a dependency), `numpy` for the occupancy grid. **No new dependency may be added without raising it first** — the API and worker share one image.

**Spec:** [`docs/specs/every-symbol-the-legend-names.md`](../specs/every-symbol-the-legend-names.md)

## Prerequisite: the corpus

Tasks 2–7 measure their constants against the eight real bid sets. `api/tests/bid_set.py` already reads `BIDMATE_CORPUS` (default `bid_examples/`) and names five vector sets and three raster ones; the **files** are absent from this branch — `scripts/corpus.py` lives on `chore/bid-corpus-distribution` and `bid_examples/` is gitignored.

Fetch it, or set `BIDMATE_CORPUS`, before starting Task 2. **Task 1 needs no corpus** and can be done immediately.

If the corpus cannot be obtained, stop after Task 1 and say so. Do not invent a constant and measure it later — a fitted number that reads like a justified one is exactly what §6.6 exists to prevent.

## Global Constraints

- **Worker-only.** `app.worker` is the sole package permitted to import the engine or a PDF parser, subprocess-tested in `api/tests/test_api_import_boundary.py`. Every module here lives in `api/app/engine/` and is reached from `worker/classify_job.py`. Never from `app.main`.
- **Deterministic.** Same sheet twice produces byte-identical output. No sampling, no random initialisation, no iteration over an unordered set where order reaches the output.
- **Output is `DeviceCluster`** (`engine/contracts.py:52`). No new record type crosses the Counting→Classification boundary.
- **Four review labels, never a fifth.** "Matched" is not a status.
- **Every constant is measured, with its band in the comment**, in the style of `engine/counting.py`'s `_STAMP_RADIUS`. State the measured values and the direction the constant fails in.
- **Bias every threshold toward a visible false positive over a silent false negative.** A phantom device is seen and rejected; a missed device is silence, and silence reads as completeness.
- **Copy rule:** no model names, no percentages, no processing internals in any estimator-facing string. Sentence case.
- Run `python -m pytest` from `api/` (or inside the `api` container) for every verification step.

## Review Focus

Five conditions the spec implies that no task's happy path exercises. Each has a test pinned to the task that owns the code.

1. **A set with no legend at all.** Glyph extraction yields nothing and the whole pass silently becomes a no-op, indistinguishable from a sheet with no devices. Must report that it found no templates. → Task 2.
2. **A legend laid out the other way round** — glyph to the *right* of its description, or two columns. Row extraction returns garbage rects and every template is noise. → Task 2.
3. **A 165k-path architectural page.** `documents.py:82` already warns this takes seconds to walk. Candidate clustering must stay inside the sandbox timeout and must not hold every path in memory at once. → Task 3.
4. **Two legend entries whose glyphs differ only in size.** Normalizing to a unit box makes them identical, so every instance of both matches both. Must refuse to pick rather than silently choosing one. → Task 4.
5. **A scanned sheet carrying an OCR text layer.** `_is_raster()` returns False when a page has images *and* text below its cover threshold, so a scanned-and-OCR'd sheet takes the vector path and finds no paths to cluster. → Task 6.

---

### Task 1: The shape metric

Pure geometry and scoring. No `pymupdf`, no I/O, no corpus — this is the one task that is not blocked.

**Files:**
- Create: `api/app/engine/shapes.py`
- Test: `api/tests/test_engine_shapes.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `Shape` — a frozen dataclass holding `segments: tuple[tuple[float, float, float, float], ...]` (x0, y0, x1, y1 per segment).
  - `normalize(shape: Shape) -> Shape` — translate to centroid, scale longest bbox side to 1.0.
  - `occupancy(shape: Shape, n: int) -> numpy.ndarray` — an `n`×`n` bool grid of a normalized shape.
  - `rotations(shape: Shape) -> tuple[Shape, Shape, Shape, Shape]` — 0/90/180/270 about the centroid, in that order.
  - `score(a: Shape, b: Shape, n: int) -> float` — best IoU of `a`'s four rotations against `b`, in `[0.0, 1.0]`.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_shapes.py -v`
Expected: FAIL, `ModuleNotFoundError: app.engine.shapes`

- [ ] **Step 3: Implement `shapes.py`**

`occupancy` rasterizes by walking each segment with a fixed step and setting the cells it crosses — a line-drawing walk, not a fill, because an electrical glyph is strokes rather than a filled region. `score` is `(a & b).sum() / (a | b).sum()`, returning `0.0` when the union is empty.

A `Shape` whose bbox has zero extent in both axes cannot be normalized; `normalize` returns it unchanged and `occupancy` yields an empty grid, which makes `score` return `0.0` by the union rule above rather than raising.

- [ ] **Step 4: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_shapes.py -v`
Expected: PASS, 6 tests

- [ ] **Step 5: Commit**

```bash
git add api/app/engine/shapes.py api/tests/test_engine_shapes.py
git commit -m "feat: one shape metric, for pixels and paths alike"
```

---

### Task 2: Glyphs out of the legend

**Files:**
- Create: `api/app/engine/glyphs.py`
- Test: `api/tests/test_engine_glyphs.py`

**Interfaces:**
- Consumes: `shapes.Shape`, `shapes.normalize` (Task 1).
- Produces:
  - `LegendGlyph` — dataclass: `description: str`, `shape: Shape` (normalized), `rect: tuple[float, float, float, float]`, `page_index: int`.
  - `read_glyphs(path: str, sheet: DetectedSheet) -> list[LegendGlyph]`
  - `GLYPH_ROW_WINDOW: float` — how far left of a description's text the glyph may sit, in points. **Measure it.**
  - `MIN_GLYPH_SEGMENTS: int` — below this a rect holds a stray rule, not a symbol. **Measure it.**

- [ ] **Step 1: Write the failing tests**

Two use the corpus through `bid_set.VECTOR_SETS`, guarded the way `test_engine_counting.py` guards its own. Replace `EXPECTED` with the number you count by eye on that legend sheet before writing code.

```python
def test_reads_every_symbol_row_off_a_real_legend_sheet():
    # unalaska's legend sheet, counted by hand: EXPECTED rows
    glyphs = read_glyphs(path, legend_sheet)
    assert len(glyphs) == EXPECTED

def test_a_glyph_carries_the_description_beside_it():
    glyphs = read_glyphs(path, legend_sheet)
    assert any("receptacle" in g.description.lower() for g in glyphs)

# Review Focus 1
def test_a_sheet_with_no_legend_block_returns_nothing_rather_than_noise():
    assert read_glyphs(path, plan_sheet) == []

def test_reads_a_legend_block_drawn_in_a_plan_sheets_margin():
    # spec 6.2: many sets put the legend in the corner of E0.1 rather
    # than on a sheet of its own. The margin is everything outside
    # sheet.region, which documents.py already computes.
    assert len(read_glyphs(path, plan_sheet_with_corner_legend)) > 0

# Review Focus 2
def test_a_right_hand_glyph_column_yields_no_false_templates():
    # A legend whose glyphs sit right of their text must return [] --
    # never rects cropped from the neighbouring description's words.
    glyphs = read_glyphs(path, mirrored_legend_sheet)
    assert all(len(g.shape.segments) >= MIN_GLYPH_SEGMENTS for g in glyphs)
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_glyphs.py -v`
Expected: FAIL, `ModuleNotFoundError: app.engine.glyphs`

- [ ] **Step 3: Implement `read_glyphs`**

Group `page_frame.visual_words(page)` into rows by shared left edge and `y` band. For each row, clip `page.get_drawings()` to the rect spanning `GLYPH_ROW_WINDOW` points left of the text's left edge, at the row's `y` band. Convert the clipped paths' `items` to `Shape` segments, normalize, and keep rows with at least `MIN_GLYPH_SEGMENTS`.

Which area is scanned depends on the sheet's kind: a `"legend"` sheet is scanned whole, and a `"plan"` sheet is scanned **outside `sheet.region` only** — the margin, where a corner legend block sits. Scanning a plan sheet's drawing area would read its devices as templates, which is the self-match failure in a second disguise.

Use `page_frame`'s visual frame throughout, as `counting.py` does, so a rotated page's rects land where a viewer sees them.

- [ ] **Step 4: Measure and document both constants**

Run `read_glyphs` across all five `VECTOR_SETS` legend sheets at a range of window widths. Record in each constant's comment: the values tried, the range over which the glyph count is stable, and which direction it fails in. A constant whose result changes at every value tried is not measured — say so rather than picking the middle.

- [ ] **Step 5: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_glyphs.py -v`
Expected: PASS, 4 tests

- [ ] **Step 6: Commit**

```bash
git add api/app/engine/glyphs.py api/tests/test_engine_glyphs.py
git commit -m "feat: the drawn half of the legend, as templates"
```

---

### Task 3: Candidates out of a plan page's paths

**Files:**
- Create: `api/app/engine/candidates.py`
- Test: `api/tests/test_engine_candidates.py`

**Interfaces:**
- Consumes: `shapes.Shape`, `shapes.normalize` (Task 1).
- Produces:
  - `Candidate` — dataclass: `shape: Shape` (normalized), `cx: float`, `cy: float`, `bbox: tuple[float, float, float, float]`.
  - `vector_candidates(page, region: tuple[float, float, float, float]) -> list[Candidate]`
  - `CLUSTER_GAP: float` — paths closer than this belong to one drawn thing. **Measure it.**
  - `MIN_SPAN: float`, `MAX_SPAN: float` — bbox bounds for something symbol-sized. **Measure both.**

- [ ] **Step 1: Write the failing tests**

```python
def test_finds_about_as_many_candidates_as_a_plan_sheet_has_symbols():
    # unalaska E-series plan, hand-counted symbol total: EXPECTED (+/- 10%)
    cands = vector_candidates(page, sheet.region)
    assert EXPECTED * 0.9 <= len(cands) <= EXPECTED * 1.1

def test_a_wall_is_too_large_to_be_a_candidate():
    assert all(c.bbox[2] - c.bbox[0] <= MAX_SPAN for c in vector_candidates(page, sheet.region))

def test_candidates_are_inside_the_drawing_region():
    # title-block and border geometry is not a device
    x0, y0, x1, y1 = sheet.region
    assert all(x0 <= c.cx <= x1 and y0 <= c.cy <= y1 for c in vector_candidates(page, sheet.region))

def test_the_same_page_twice_gives_the_same_candidates():
    a = vector_candidates(page, sheet.region)
    b = vector_candidates(page, sheet.region)
    assert [(c.cx, c.cy) for c in a] == [(c.cx, c.cy) for c in b]

# Review Focus 3
def test_a_very_dense_page_completes_within_the_sheet_job_budget():
    # the densest page in VECTOR_SETS, walked once
    start = time.monotonic()
    vector_candidates(dense_page, dense_sheet.region)
    assert time.monotonic() - start < 20.0
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_candidates.py -v`
Expected: FAIL, `ModuleNotFoundError: app.engine.candidates`

- [ ] **Step 3: Implement `vector_candidates`**

Walk `page.get_drawings()` **exactly once**. Bucket each path by its bbox centre into a grid of `CLUSTER_GAP`-sized cells, then union-find paths in touching cells — this keeps the clustering linear in path count rather than quadratic, which is what makes Review Focus 3 pass on a 165k-path page. Drop clusters outside `region` or outside `[MIN_SPAN, MAX_SPAN]`. Sort the output by `(cy, cx)` so the determinism test holds.

- [ ] **Step 4: Measure and document the three constants**

Same discipline as Task 2: values tried, stable band, failure direction. `MIN_SPAN` and `MAX_SPAN` fail in opposite directions and both should be stated.

- [ ] **Step 5: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_candidates.py -v`
Expected: PASS, 5 tests

- [ ] **Step 6: Commit**

```bash
git add api/app/engine/candidates.py api/tests/test_engine_candidates.py
git commit -m "feat: one walk of the page, every candidate shape"
```

---

### Task 4: Match, and merge with the tag pass

**Files:**
- Modify: `api/app/engine/counting.py` — add `match_sheet`, extend `count_sheet`
- Test: `api/tests/test_engine_matching.py`

**Interfaces:**
- Consumes: `glyphs.LegendGlyph` (Task 2), `candidates.vector_candidates`, `candidates.Candidate` (Task 3), `shapes.score` (Task 1).
- Produces:
  - `match_sheet(path: str, sheet: DetectedSheet, glyphs: list[LegendGlyph]) -> list[DeviceCluster]`
  - `count_sheet(path: str, sheet: DetectedSheet, glyphs: list[LegendGlyph] | None = None) -> list[DeviceCluster]` — the existing signature plus an optional third argument, so `pipeline.py:21` keeps working unchanged.
  - `MATCH_THRESHOLD: float`, `GRID_N: int`, `MERGE_RADIUS: float`, `AMBIGUOUS_MARGIN: float` — **all measured.**

- [ ] **Step 1: Write the failing tests**

```python
def test_counts_an_untagged_symbol_the_tag_pass_misses():
    tags_only = count_sheet(path, sheet)
    with_glyphs = count_sheet(path, sheet, glyphs)
    assert _total(with_glyphs) > _total(tags_only)

def test_a_tagged_device_is_not_counted_twice():
    # every tag placement from the tag pass survives exactly once
    merged = count_sheet(path, sheet, glyphs)
    assert _total(merged) < _total(count_sheet(path, sheet)) + len(match_sheet(path, sheet, glyphs))

def test_a_tag_placement_keeps_its_own_coordinate_and_tag():
    tags_only = count_sheet(path, sheet)
    merged = count_sheet(path, sheet, glyphs)
    for c in tags_only:
        m = next(x for x in merged if x.tag == c.tag)
        assert {(p.x, p.y) for p in c.placements} <= {(p.x, p.y) for p in m.placements}

def test_a_matched_cluster_is_tagged_with_the_legend_description():
    clusters = match_sheet(path, sheet, glyphs)
    assert all(any(c.tag == g.description for g in glyphs) for c in clusters)

def test_no_glyphs_means_the_tag_result_unchanged():
    assert count_sheet(path, sheet, []) == count_sheet(path, sheet)

def test_a_legend_sheet_is_never_matched_against_itself():
    assert match_sheet(path, legend_sheet, glyphs) == []

def test_two_placements_are_enough_for_a_matched_cluster():
    # MIN_PLACEMENTS is the tag pass's floor, not this one's
    clusters = match_sheet(path, sheet_with_a_pair, glyphs)
    assert any(c.count == 2 for c in clusters)

# Review Focus 4
def test_two_glyphs_differing_only_in_size_produce_no_cluster_for_either():
    # normalization makes them identical; picking one silently is the failure
    big = LegendGlyph("Large junction box", square(4), (0, 0, 4, 4), 0)
    small = LegendGlyph("Small junction box", square(1), (0, 0, 1, 1), 0)
    assert match_sheet(path, sheet, [big, small]) == []
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_matching.py -v`
Expected: FAIL, `TypeError: count_sheet() takes 2 positional arguments but 3 were given`

- [ ] **Step 3: Implement `match_sheet` and extend `count_sheet`**

`match_sheet` returns `[]` for any sheet whose `kind` is not `"plan"` — that is what makes the legend-against-itself test pass, and it is the same guard `count_sheet` already applies at line 165.

Before scoring, reject ambiguous templates: any two glyphs scoring above `1.0 - AMBIGUOUS_MARGIN` against each other are indistinguishable after normalization, and **both** are dropped from the template set for that sheet. Dropping both is the point — picking one is Review Focus 4's failure.

Score each candidate against every surviving glyph; a candidate takes its single best glyph if that score clears `MATCH_THRESHOLD`, and nothing otherwise. Group by glyph into `DeviceCluster(tag=glyph.description, ...)` with no `MIN_PLACEMENTS` floor.

`count_sheet` then merges: run the tag pass as today, and drop any match within `MERGE_RADIUS` of a tag placement.

- [ ] **Step 4: Measure and document the four constants**

`MATCH_THRESHOLD` is the one that matters most. Sweep it against the hand-counted symbol totals on all five `VECTOR_SETS` and record where counts stabilise. State the direction it fails: too low invents devices a reviewer can see and reject, too high misses them silently — **bias low**.

- [ ] **Step 5: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_matching.py tests/test_engine_counting.py -v`
Expected: PASS — and the existing counting tests still pass, since `glyphs` defaults to `None`.

- [ ] **Step 6: Commit**

```bash
git add api/app/engine/counting.py api/tests/test_engine_matching.py
git commit -m "feat: find every one like it, by shape rather than by label"
```

---

### Task 5: The partly-tagged device

Spec §6.4, "The partly-tagged device". Separately rejectable from Task 4: that one merges placements, this one decides whether a tag and a glyph are the same device type at all.

**Files:**
- Modify: `api/app/engine/counting.py`
- Test: `api/tests/test_engine_matching.py` (extend)

**Interfaces:**
- Produces: `IDENTIFY_FRACTION: float` — the share of a tag's placements that must carry a glyph match before the two are one device. **Measured, and biased high.**

- [ ] **Step 1: Write the failing tests**

```python
def test_a_device_tagged_three_times_in_ninety_is_one_cluster_not_two():
    merged = count_sheet(path, partly_tagged_sheet, glyphs)
    assert len([c for c in merged if "receptacle" in c.tag.lower()]) == 1

def test_the_merged_cluster_keeps_the_drafters_tag_as_its_name():
    merged = count_sheet(path, partly_tagged_sheet, glyphs)
    assert any(c.tag == "R" for c in merged)

def test_the_merged_cluster_carries_placements_from_both_passes():
    merged = count_sheet(path, partly_tagged_sheet, glyphs)
    assert next(c for c in merged if c.tag == "R").count > 3

def test_two_unrelated_device_types_are_not_fused():
    # a glyph that coincidentally sits near one placement of another tag
    merged = count_sheet(path, sheet, glyphs)
    assert len(merged) == len({c.tag for c in merged})
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_matching.py -v -k partly or drafters or both or fused`
Expected: FAIL — two clusters where one is asserted

- [ ] **Step 3: Implement the identification step**

Before the per-placement merge of Task 4: for each tag cluster T and each glyph cluster G, compute the share of **T's** placements that have a G match within `MERGE_RADIUS`. Measure from the tag's side, not the glyph's — three of three is the signal, three of ninety is not. Above `IDENTIFY_FRACTION`, fold G into T: keep T's tag, take the union of placements, collapse duplicates within `MERGE_RADIUS`.

A glyph cluster folds into at most one tag cluster — the highest-scoring — so two tags cannot both claim it.

- [ ] **Step 4: Measure and document `IDENTIFY_FRACTION`**

State the band and the failure direction: set too high the clusters stay split, which an estimator can see and merge; set too low two different devices fuse and a count is silently wrong. **Bias high.**

- [ ] **Step 5: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_matching.py -v`
Expected: PASS, 12 tests

- [ ] **Step 6: Commit**

```bash
git add api/app/engine/counting.py api/tests/test_engine_matching.py
git commit -m "feat: three tagged out of ninety is still one device"
```

---

### Task 6: Scanned sheets

**Files:**
- Modify: `api/app/engine/candidates.py` — add `raster_candidates`
- Modify: `api/app/engine/counting.py` — dispatch on `_is_raster`
- Test: `api/tests/test_engine_candidates.py` (extend)

**Interfaces:**
- Consumes: `documents._is_raster`, `engine/tiles.py`'s rendering.
- Produces:
  - `raster_candidates(page, region, dpi: int) -> list[Candidate]`
  - `RASTER_DPI: int`, `MIN_COMPONENT_PX: int` — **measured.**

- [ ] **Step 1: Write the failing tests**

```python
def test_a_scanned_sheet_yields_candidates_where_the_tag_pass_yields_none():
    # RASTER_SETS: no text layer, so count_sheet alone returns []
    assert len(raster_candidates(scanned_page, sheet.region, RASTER_DPI)) > 0

def test_raster_candidates_score_against_the_same_glyphs():
    # the one scoring function serves both sources
    cands = raster_candidates(scanned_page, sheet.region, RASTER_DPI)
    assert any(score(c.shape, g.shape, GRID_N) > MATCH_THRESHOLD for c in cands for g in glyphs)

# Review Focus 5
def test_a_scanned_sheet_carrying_an_ocr_text_layer_still_takes_the_raster_path():
    # _is_raster() returns False for images + text below its cover
    # threshold; dispatch must not strand such a page on the vector path
    # with no paths to cluster.
    assert len(count_sheet(ocr_scanned_path, ocr_scanned_sheet, glyphs)) > 0
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_engine_candidates.py -v -k raster or ocr`
Expected: FAIL, `AttributeError: module has no attribute 'raster_candidates'`

- [ ] **Step 3: Implement `raster_candidates` and the dispatch**

Render the page at `RASTER_DPI` with `pymupdf`, binarize on a mid-grey cut, label connected components with numpy, and convert each component above `MIN_COMPONENT_PX` into a `Candidate` whose `shape` is its occupancy outline — so Task 1's `score` consumes it unchanged.

For Review Focus 5, dispatch on `_is_raster(page) or not page.get_cdrawings()` rather than `_is_raster` alone: a page with no vector paths has nothing for the vector path to cluster regardless of what the text layer says. `get_cdrawings()` is the cheap emptiness check (`documents.py:73`).

- [ ] **Step 4: Measure and document both constants**

`RASTER_DPI` trades accuracy against time and memory on a large scanned sheet; state the sheet size it was measured at.

- [ ] **Step 5: Run them and confirm they pass**

Run: `python -m pytest tests/test_engine_candidates.py tests/test_engine_matching.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add api/app/engine/candidates.py api/app/engine/counting.py api/tests/test_engine_candidates.py
git commit -m "feat: a scanned sheet stops counting zero"
```

---

### Task 7: Say how it was found, and run it

**Files:**
- Modify: `api/app/takeoff/confidence.py` — one `BASE_SCORES` and one `BASE_REASONS` entry
- Modify: `api/app/worker/classify_job.py:92-102` — collect glyphs, pass them in
- Test: `api/tests/test_confidence.py` (extend), `api/tests/test_engine_matching.py` (extend)

**Interfaces:**
- Consumes: `glyphs.read_glyphs` (Task 2), `counting.count_sheet` (Tasks 4–6).
- Produces: `"counted_glyph_match"` as a `BASE_SCORES` key.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_glyph_matched_line_scores_below_a_tag_matched_one():
    assert BASE_SCORES["counted_glyph_match"] < BASE_SCORES["counted_matched"]

def test_a_glyph_matched_line_scores_above_an_unidentified_one():
    assert BASE_SCORES["counted_glyph_match"] > BASE_SCORES["counted_unidentified"]

def test_every_base_score_has_a_reason():
    assert set(BASE_SCORES) == set(BASE_REASONS)

def test_the_reason_names_no_processing_internal():
    r = BASE_REASONS["counted_glyph_match"].lower()
    assert "%" not in r and "model" not in r and "match score" not in r

def test_the_classify_job_passes_a_documents_glyphs_to_its_plan_sheets():
    # a run over a set whose legend and plans share one PDF counts more
    # than the same run with glyph collection disabled
    assert _total(run_with_glyphs) > _total(run_without)
```

- [ ] **Step 2: Run them and confirm they fail**

Run: `python -m pytest tests/test_confidence.py -v -k glyph`
Expected: FAIL, `KeyError: 'counted_glyph_match'`

- [ ] **Step 3: Add the confidence entry**

`"counted_glyph_match": 7` — below `counted_matched` (9), where a drafter's written tag was cross-checked against a legend row, and below `counted_high` (8), where a tag was written at all. Above `counted_uncertain` (6): the legend named this shape, so what it is was never in doubt; only whether this particular mark is one of them.

Reason: `"Counted off the drawing by matching the legend's symbol"`.

The existing `not_in_legend` adjustment never applies to a glyph match — by construction it came from the legend. Assert that rather than leaving it to chance.

- [ ] **Step 4: Wire `classify_job`**

In the `with blob_to_tempfile(...)` block, before the plan loop, collect glyphs from that document's `kind == "legend"` sheets **and from the margins of its plan sheets** (Task 2 decides which area each kind scans), then pass the combined set to each `count_sheet` call. Wrap in the same per-sheet `try/except` the loop already uses: a legend that will not parse must not fail the run, it must leave the tag pass working exactly as today.

**Known limitation to record in spec §8:** glyphs are collected per document, so a legend living in a *different* PDF from the plans is not used. Collecting at read time and storing them would lift this, and is the natural follow-up.

- [ ] **Step 5: Run the full suite**

Run: `python -m pytest` from `api/`, and `npm test` from the repo root.
Expected: PASS, no regressions. `npm run build` clean.

- [ ] **Step 6: Commit**

```bash
git add api/app/takeoff/confidence.py api/app/worker/classify_job.py api/tests/test_confidence.py api/tests/test_engine_matching.py docs/specs/every-symbol-the-legend-names.md
git commit -m "feat: a matched symbol says it was matched, and the run uses it"
```
