# Every symbol the legend names

**Date:** December 1, 2026
**Status:** Design approved in discussion; plan not yet written
**Agent:** Counting (v2). No new agent, no new handoff shape.

---

## 1. What this is, and why now

Counting today reads **text tags**. `engine/counting.py` matches short uppercase
codes (`^[A-Z]{1,3}\d{0,2}$`) out of the PDF's text layer, keeps a tag that
appears three or more times, and emits a `DeviceCluster` at each tag's
coordinate.

That has two holes, and both are the dangerous kind:

- **An untagged symbol is invisible**, even on a perfect vector export. A
  drafter who drew ninety receptacles and labelled the type once in a general
  note gets a count of zero.
- **A scanned sheet has no text layer**, so nothing is counted at all.

In both cases the takeoff comes back *silently short*. There is no warning,
because nothing was found to warn about. That is the exact failure
`BUILD-STAGES.md` stage 1 names — silence reads as completeness — and it is
worse than a wrong number, because a wrong number is visible.

The drawing set already carries the answer key. An electrical set ships a
**symbol legend**: the drafter drew each glyph beside its name, specifically so
a human could find those glyphs on the plans. This slice uses the legend as a
per-project template library and finds every instance of each glyph, by shape,
with exact coordinates.

`engine/legend.py` deliberately did the text half only. Its docstring says so:
*"Reading the drawn symbol legend is a vision problem and stays out of the basic
version."* This is that version.

---

## 2. Goals

- Count and locate symbols the legend names, on vector **and** raster sheets.
- Coordinates precise enough that a mark lands **on** the symbol, not beside it.
- Run **beside** tag counting and merge cleanly, never double-counting.
- Every found placement says how it was found, in a reason a person can check.
- Produce labelled training data as a side effect, for the trained-detector tier
  that comes later.

## 3. Non-goals

- No trained model in this slice. No GPU, no corpus of labelled boxes, no
  per-trade weights. That is the next tier and this one bootstraps it.
- No symbol the legend does not name. If the drafter didn't put it in the
  legend, this pass does not invent it.
- Not Tier A placement-list extraction (reading a vector PDF's own symbol
  instance list). That is separately unbuilt and separately worth building.
- Nothing about conduit or wire. `BUILD-STAGES.md` rules routing out and this
  does not reopen it.

## 4. Anti-goals

Things that would make this a failure even if every test passed:

- **A mark that sits near a symbol rather than on it.** `mvp-approach.md` §1:
  one visibly misplaced marker costs the estimator's trust in every other marker
  on the page. A near-miss is worse than an absence.
- **A phantom count with no signal it is phantom.** Matching gone wrong on one
  sheet must surface as something a reviewer sees, not as forty confident
  devices in a corridor that has none.
- **Double counting.** A tagged receptacle found by both paths must be one
  device, not two.
- **Overwriting the drafter's own statement.** A tag is something a person
  wrote. A shape match is an inference. Where they disagree, the written tag
  wins and the inference yields.

---

## 5. Constraints

| Constraint | Source | Consequence |
|---|---|---|
| Worker-only | `app.worker` is the sole package permitted to import the engine and a PDF parser; subprocess-tested | The matcher lives in `engine/`, called from `sheet_job.py`. Never from `app.main`. |
| Wall-clock timeout per job | `worker/sandbox.py` | Per-sheet matching has a hard budget. See §6.6. |
| Output must be `DeviceCluster` | `engine/contracts.py`; the Counting→Classification handoff | No new record type. Classification names what this finds, exactly as it names a tag cluster. |
| Deterministic | `agent-architecture.md`: Counting is tested, not trained | Same sheet twice produces identical output. Rules out anything sampled or randomly initialised. |
| Four status labels, never a fifth | `CLAUDE.md` | A matched item is `ready` or `attention`. "Matched" is not a status. |
| Shared image with the API | `docker-compose.yml` runs one image with two commands | A heavyweight CV dependency costs image size on both. See §7. |
| `get_drawings()` is expensive | `documents.py:82` — a 165k-path page takes seconds to walk | Candidate generation may walk a page's paths **once**, cached, never per legend glyph. |

---

## 6. Approach

Three were considered.

**A — legend-conditioned matching, no training.** Crop the glyphs the legend
draws, then find each one on the plan sheets by shape. Works on vector and
raster, adapts per project because every drafter's legend differs, explainable
because the match names a legend row. Weeks.

**B — trained detector, bootstrapped off vector ground truth.** Build Tier A
extraction, use its exact placements as free labels, train a per-trade detector,
run it where Tier A fails. The competitor-class answer and the only one that
holds up on a badly scanned as-built. Needs GPU, training infrastructure, and a
corpus there is the right to train on — `ROADMAP.md` §3.3 notes NDA'd bid sets
do not become training data by arriving through an upload button. Months.

**C — A now, B bootstrapped by A.** Every vision-found placement an estimator
approves is a verified box. The per-firm symbol library the roadmap already
wants becomes B's training set as a side effect of people using the product.

**Picked: C, starting with A.** This document is A.

A fourth was dropped: hand the page to a vision-language model and ask it to
find and count. It cannot localize precisely or count reliably, which is
§4's first anti-goal and the specific failure `mvp-approach.md` §1 describes.

### 6.1 Match vector against vector, raster only when there is no choice

The important call, and the one that separates this from "render the page and do
image CV."

On a vector sheet the glyph **is geometry**, not pixels. `page.get_drawings()`
returns the actual path data for both the legend glyph and every instance on the
plan. Comparing paths is more precise than comparing renderings, costs no
rasterization, and is exactly reproducible.

So there are two sources behind one scoring function:

| Sheet | Source of a candidate | Dispatch |
|---|---|---|
| Vector | Clustered paths from `get_drawings()` | `_is_raster(page)` is false |
| Raster | Connected components of a binarized tile | `_is_raster(page)` is true |

`documents._is_raster()` already exists and already answers this per page. A set
that mixes clean new-work sheets with scanned as-builts — which real sets do —
dispatches per sheet with no extra machinery.

### 6.2 Reading the legend

Runs on sheets where `sheet_kind.classify()` returned `"legend"`. The kind
already exists in `KINDS`.

A symbol legend is laid out as a column of rows: a drawn glyph on the left, its
description to the right, same vertical band. So:

1. Find the description text rows — words sharing a consistent left edge in a
   vertical run.
2. For each row, the glyph occupies the band to its **left**, at the same `y`,
   within a bounded `x` window.
3. Clip `get_drawings()` to that rect. Those paths are the glyph.

The output is a `LegendGlyph`: the description text, the normalized path set,
and the source rect for evidence. The existing `LegendEntry` covers the
abbreviation half and is untouched.

A set may carry more than one legend sheet, and many sets draw the legend as a
**block in the corner of a plan sheet** rather than on a sheet of its own. Both
are in scope: glyph extraction runs on any sheet whose kind is `legend`, and on
the non-drawing margin of a plan sheet. Which of those the real corpus actually
does is a measurement, not an assumption — see §6.6.

**This step is the one most likely to need real-world correction.** Legends vary
— two columns, glyph on the right, a bordered table. The row-finding heuristic's
window must be measured, not guessed, and the failure must be loud: a legend
sheet that yields no glyphs reports that, rather than producing an empty
template set that silently makes the whole pass a no-op.

### 6.3 Scoring a candidate against a glyph

One metric serves both sources, which is what keeps vector and raster sheets
comparable.

Normalize each shape — translate to its centroid, scale to a unit bounding box —
then rasterize to a small fixed occupancy grid and score the intersection over
union. Crude, deterministic, cheap, and easy to reason about: a threshold on an
IoU is something a person can be shown.

Rotation: electrical symbols are placed axis-aligned almost always, occasionally
at 45°. Try the four right-angle rotations, and 45° only if measurement says the
corpus needs it. Mirroring is not tried — a mirrored electrical glyph is
usually a different device, not the same one.

Scale: a legend glyph is frequently drawn larger than its plan instance.
Normalizing to a unit box handles that, but it also means two glyphs that differ
only in size become indistinguishable. Where the legend names two such entries,
the pass must say so rather than pick one.

### 6.4 Merging with the tag counter

Both passes run. Merge by proximity:

- **A match within the merge radius of a tag placement** is the same device.
  Keep the tag's identity and the tag's coordinate. The drafter's written label
  beats an inference — §4's fourth anti-goal.
- **A match with no tag nearby** becomes a new placement on a cluster named for
  the legend row it matched.
- **A tag with no match nearby** is unchanged, exactly as today.

The merge radius is measured, not invented.

#### The partly-tagged device

The rule above, alone, splits a common case in two.

A drafter labels three of ninety receptacles and lets a general note cover the
rest. Ninety glyph matches land; three of them sit on a tag. Those three drop,
and what reaches Classification is **two clusters** — one tagged `R` with three
placements, one named "Duplex receptacle, 20A" with eighty-seven. One device,
two rows, and an estimator who now has to work out that they are the same thing.

So the merge carries a second step, run before the per-placement rule: decide
whether a tag and a glyph are **the same device type at all**.

Test it from the tag's side, not the glyph's. If most of tag `R`'s placements
have a match of glyph G sitting on them, then `R` *is* G — three out of three is
a strong signal even though three out of ninety is not. When that holds, the two
clusters become one: tag `R`'s identity, every placement from both, duplicates
within the merge radius collapsed.

The fraction that counts as "most" is measured, like everything else here, and
it fails safe in the familiar direction. Set too high, the clusters stay split —
visible, and an estimator can merge them. Set too low, two genuinely different
devices fuse into one and a count is silently wrong. **Bias high.**

This step is also where the per-firm symbol library comes from, for free: a
project's own drawings just taught us that this firm's `R` is that glyph.
Writing that anywhere beyond the current project is out of scope — `ROADMAP.md`
leaves the propagation policy open and §8 holds the line — but the fact is
derived here rather than needing a separate feature later.

#### Four details the contract forces

Settled here so a builder does not have to guess:

- **`DeviceCluster.tag` for a matched cluster** carries the legend row's
  description text. Classification consumes `tag` as the thing to name, and the
  description is what the drafter wrote to name it. A synthetic key would be a
  processing internal leaking into a record Classification reads.
- **`MIN_PLACEMENTS` does not apply to matched clusters.** The tag counter's
  three-placement floor exists because a lone uppercase token is probably not a
  device. A legend entry naming the glyph is that evidence, supplied directly,
  so a glyph matched twice is two devices rather than noise.
- **Only plan sheets are matched**, same as `count_sheet()` today. A schedule is
  read, not counted.
- **A legend sheet is never matched against itself.** Its glyphs would each
  match their own source perfectly and land as devices on a sheet that has none.
  Excluded by the plan-only rule above, and worth a test rather than a comment,
  because it is the kind of thing a later refactor re-opens.

### 6.5 What a reviewer sees

Almost nothing new, which is the point.

The canvas already draws **one mark per counted placement**
(`detections-on-the-drawing.md`), so a pass that produces more placements needs
no canvas work at all. The marks appear where the devices are.

What changes is the evidence:

- `Item.confidence_reasons` gains a named sentence — found by matching the
  legend's glyph, rather than by a tag the drafter wrote — and the score is
  **lower than a tag-found item's**, because an inference is weaker evidence
  than a written label. `api/app/takeoff/confidence.py` already holds the base
  scores and their reasoning; this is one more entry in that table.
- Status stays one of the four. Nothing here invents a fifth.

An earlier draft of this section had a cluster whose best match sat *near* the
threshold come back as `attention` with a four-field warning. Writing the plan
killed it, for a reason worth keeping: a match either clears `MATCH_THRESHOLD`
or is never emitted, so "near the threshold" would need a **second** threshold
and a band between them — and `DeviceCluster` has nowhere to carry which band a
cluster fell in without widening the one contract this slice promised not to
touch. The confidence score already says the placement was inferred rather than
read off a tag. Moved to §8.

**A clean match is `ready`, not `attention`** — even though nobody wrote the
device down and the pass inferred it. The project already settled this shape of
question once, for guessed allowance lines: *"Needs attention was the first
proposal and was rejected for a good reason — attention items demand an
acknowledgment at Export, which is the nagging this work removes. The confidence
meter, not a warning label, is what tells an estimator whether to check"*
(`CLAUDE.md`). Making every inferred placement an attention item would put a
blocking acknowledgment in front of a sheet with four hundred of them, and the
estimator would learn to tick it without reading. The lower confidence score
carries the message instead.

### 6.6 The constants get measured

`engine/counting.py` is the model for this. Read `_STAMP_RADIUS`: 100pt, chosen
because the farthest removed seal glyph sat at 71.1pt and the nearest real tag
at 212.3pt, with identical results from 75 to 150 — *"a separator between two
well-apart clusters, not a fitted number."* Each constant carries the
measurement that justified it and the direction it fails in.

This pass introduces at least five, and each gets the same treatment:

| Constant | What it decides | Safe failure direction |
|---|---|---|
| Glyph-row window | Where a legend row's glyph sits relative to its text | Too wide catches neighbouring rows; too narrow finds no glyph. Prefer finding none and **saying so**. |
| Occupancy grid resolution | How finely two shapes are compared | Too coarse merges distinct symbols; too fine rejects real instances over line-weight noise. |
| Match threshold | The IoU above which a candidate is that glyph | Too low invents devices (visible, rejectable); too high misses them (silent). Bias toward **visible**. |
| Merge radius | When a match and a tag are one device | Too small double-counts; too large swallows two real adjacent devices. |
| Min component size | What is too small to be a symbol | Too large drops small devices; too small turns hatch noise into devices. |

The bias is consistent and deliberate: **a false positive is recoverable and a
false negative is not.** A phantom device is something a reviewer sees and
rejects. A missed device is silence, and silence reads as completeness.

**The corpus is not reachable from this branch.** `scripts/corpus.py` lives on
`chore/bid-corpus-distribution` and `bid_examples/` is gitignored. The first
task of the plan is to fetch it and take these measurements against the eight
real sets. No constant in this design has a number yet, on purpose — inventing
one here and measuring later is how a fitted number gets mistaken for a
justified one.

### 6.7 Performance

`get_drawings()` on a dense architectural page takes seconds. The pass must walk
a plan page's paths **once**, cluster them into candidates once, and score that
cached candidate set against every legend glyph. Scoring is cheap; walking is
not. A design that re-walks per glyph multiplies seconds by the legend's row
count and blows the sandbox timeout on exactly the large sets that matter most.

---

## 7. Left to the builder

- **The CV dependency.** Prefer none: an occupancy-grid IoU is a few lines of
  numpy, and `pymupdf` already rasterizes. Reach for OpenCV only if raster
  connected-components genuinely needs it, and weigh the image size against both
  containers before doing so.
- **The exact shape metric**, as long as it is deterministic, bounded, and its
  threshold is measured rather than fitted.
- **Candidate clustering strategy** for vector paths — spatial proximity is the
  obvious first cut; whether it needs more is an empirical question.
- **Whether 45° rotation is tried**, decided by the corpus.

## 8. Not built in this slice

- The trained detector (approach B), and everything it needs: corpus rights,
  training infrastructure, per-trade weights.
- Tier A placement-list extraction. Separate, unbuilt, and the thing that would
  make counts exact on clean vector sheets.
- Any symbol the legend does not name.
- Cross-project symbol memory. `ROADMAP.md` leaves the propagation policy open —
  a symbol resolved wrongly once and reused silently is worse than the original
  problem — and this slice does not pick it in passing.
- Mirrored glyph matching.
- **A confidence band on the match itself** — a second threshold below
  `MATCH_THRESHOLD`, a cluster marked *Needs attention* for landing between the
  two, and the four-field warning that would go with it. See §6.5. It needs a
  field on `DeviceCluster` that does not exist, and the confidence score carries
  the message meanwhile.
- **A legend in a different PDF from the plans.** Glyphs are collected per
  document, inside the open the classify job already does, so a set whose legend
  sheet was uploaded as its own file is not matched against. Lifting this means
  extracting glyphs during the read job and storing them, which is a storage
  question this slice does not open.
- Any change to conduit, wire, or routing.

### Found while building Task 2, and deliberately left

Three things §6.2 assumed that the corpus turned out not to support. All three
are measurements rather than opinions, recorded here so the next person does
not re-derive them.

- **A legend block in a plan sheet's margin does not occur in this corpus, and
  "the margin" is the wrong place to look for one anyway.** Every `SYMBOL` and
  `LEGEND` hit on a plan sheet across the five vector sets is the word inside
  prose — "…ELECTRICAL SYMBOLS AND ADDITIONAL GENERAL NOTES", "…NOTES, LEGENDS,
  AND". And the geometry does not work: `sheet.region` is the page minus its
  border minus the title-block strip, so *outside* the region is the title block
  plus a thin frame. Reading it returned fourteen templates built from the
  engineer's address and the issue stamp. `read_glyphs` now subtracts the
  located title block from the margin before reading it, which leaves nothing on
  a real plan sheet and still finds a genuine corner block if one appears — but
  a legend drawn *inside* the drawing area, which is where one would actually
  sit, needs block detection (a bordered table with a SYMBOL/DESCRIPTION
  header), not a margin rule. The synthetic fixture in
  `test_engine_glyphs.py` holds the behaviour; no real set exercises it.

- **A legend row is not always one glyph to one description.** Kittles E-000 and
  United Utility E-001 both lay out three mounting sub-columns — CEIL, WALL, FL
  — to the left of a single description, so one row defines up to three
  symbols. The row model in §6.2 reads whichever variant falls inside
  `GLYPH_ROW_WINDOW` and silently drops the rest, which is why Kittles' template
  count never flattens as the window widens (216 → 226 → 229 → 235). Handling it
  means reading the sub-column headers, which is a second layout model.

- **Row separation by relative line gap does not generalize.** `_ROW_GAP_FACTOR`
  compares the gap between two lines against a line's own height, and on Pulte
  E-001 and United Utility E-001 separate rows are leaded more tightly than
  that, so a whole column merges into one row carrying 3,652 segments of every
  glyph beside it. `_MAX_ROW_LINES` bounds the damage and does not fix the
  cause; it is explicitly not a measured plateau, and its comment says so. The
  real repair reads the table's own rules — a legend is a drawn grid, and the
  horizontal rules between its rows are in the file alongside everything else.

The consequence to hold on to: Unalaska and Kittles read well (124 and 226
templates), Pulte and United Utility read partially (72 and 78). Task 4 must not
assume a template set is complete, and a sheet whose legend read thin should not
present as a sheet with few devices.

### Found while building Task 3, and deliberately left

- **The densest page in the corpus cannot be read into memory at all.** Pulte
  E-210 carries **1,681,411 paths**, ten times the 165k page §6.7 was written
  against. `page.get_cdrawings()` materializes that as **+2,551 MB**, and
  `docker-compose.yml` runs the worker at `mem_limit: 2g` — so a job built that
  way is not slow in the container, it is killed, and the sheet comes back
  failed for a reason nobody can read off the logs. `candidates.py` therefore
  uses the `callback=` form, which hands over one path at a time and costs 1 MB
  for the same page; a test asserts the ceiling. **Nothing else in the engine
  currently does this**, and it is worth an audit: `documents._has_drawings()`
  calls `get_cdrawings()` for its truthiness and `_is_raster()` calls
  `get_drawings()`, both of which would pay the full 2.5 GB on this page. Today
  neither fires on it — `_has_drawings` is short-circuited by the page having
  images, and `_is_raster` returns early on the text check — so this is a live
  hazard rather than a live bug, and it is one short-circuit away from biting.

- **`CLUSTER_GAP` has no stable value and is not a measured constant.** Candidate
  counts fall smoothly and steeply with cell size (5,216 → 48 on Unalaska E4.1
  across gaps of 2 to 20) because a plan's marks are not separated by any one
  distance. The value is pinned between two things the corpus *does* fix — a
  glyph's internal stroke gaps are under 2 pt, and adjacent devices are about
  10 pt apart — and set at the log midpoint. What would replace it is clustering
  that uses the drawing's own structure rather than a global distance: paths
  sharing a PDF content-stream group, or a `seqno` run, are usually one drafted
  block, and `get_cdrawings` already reports `seqno` on every path.

- **A real plan sheet has no hand-countable symbol total.** The plan's Task 3
  asked for one. A candidate is a symbol-*sized* cluster, and an architectural
  plan is full of furniture, door swings, grid bubbles and sheet-note callouts
  at exactly that size — Unalaska E4.1 yields 2,631 candidates against perhaps a
  dozen devices. Which of those is "a symbol" is the question Classification
  answers, so the exact-count test is asserted on a page whose symbols the test
  itself drew, and the real sheets carry the properties that can be checked on
  them. Writing down a number and calling it hand-counted would have been the
  fitted constant the plan's prerequisite forbids.
