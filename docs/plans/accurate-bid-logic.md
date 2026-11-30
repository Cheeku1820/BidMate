# Accurate bid logic — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Status:** Ready. Phase 1 diagnosis is complete and the three decisions
in [`docs/specs/accurate-bid-logic.md`](../specs/accurate-bid-logic.md) §8
are settled (2026-11-30). Phases run in the order written — each later
one depends on an earlier one being true, and Phase 0 must land first
because every quantity Phases 2–4 write would otherwise read as $0.

**The three decisions, as they bind the tasks below:**

1. A schedule-derived quantity is `origin = "counted"` with
   `position = NULL` and a **required** evidence citation naming the
   sheet, schedule and row. A counted line with empty evidence is
   refused at the write path.
2. Run lengths become real `ft` line items, per circuit. **No
   project-wide footage total is printed as a primary figure** —
   `generate_takeoff.py`'s objection is kept, narrowed to that.
3. Non-material costs are engine scope, rates live as firm settings in
   `schedule/defaults.py`'s shape, sales tax computes off
   `resolved_lines()`, PM hours are labor not a cost class, and
   `RomTotals.direct_cost` stays the engine's ceiling.

**Goal:** Make the platform reach a defensible Division 26 estimate by
doing each of the nine steps of real bid logic and disclosing each one —
not by matching any reference number.

**Spec:** [`docs/specs/accurate-bid-logic.md`](../specs/accurate-bid-logic.md).
Read it first; every task below comes from it, and §5 lists what must
not break.

**Tech stack:** FastAPI + SQLAlchemy 2.0 + Alembic + pytest
(`cd api && ../.enginevenv/bin/python -m pytest -q`); React 18 + plain
CSS tokens + vitest (`npm test -- --run`, `npm run build`).

**Corpus:** the engine regression tests need the real bid sets.
`scripts/corpus.py fetch "Kittles Saxony"` — without it the assertions
below **skip rather than fail**, which reads as green. Run
`scripts/corpus.py verify` before trusting a passing suite.

**Baseline to beat (recorded 2026-11-30, project `78702b49`):** direct
cost $39,662.17; material $24,203.83; labor $15,458.34; 198 hours; 14
counted items; 5 allowances; range $21,540–$57,784. Reference: $741,330
direct. Re-measure after each phase and record the new figure here —
the trend is the evidence, not any single number.

---

## Phase 0 — Stop reporting $0 as a number — **done 2026-11-30**

Severity-1, and it had to land first: every phase from 2 on writes
quantities, and quantities on a broken pricing floor read as $0.

- [x] **0.1** Failing test first, from the probe in spec §3 step 7 —
  same item, same stored costs, `"llm"` resolved $7,498.20 and
  `"deterministic"` resolved $0.
- [x] **0.2** The `pricing_source == "llm"` gate is gone from
  `resolve_material_price`, `_resolve_hours` and `_resolve_rate`. The
  engine's stored figure resolves on any path.
- [x] **0.3** That tier got its own label rather than borrowing the one
  above it. `"Catalog estimate"` sits below `"Regional baseline"`,
  because the regional label asserts a region was priced — only the
  keyed classification call can assert that, and `pricing_note` is the
  sentence backing it. Both map to `class_average` (0.20) in
  `generate_cost.py`, so the looseness reaches `range.py` either way.
  `CATALOG_BASIS_NOTE` states the figure is unquoted and undated instead
  of inventing an "as of".
- [x] **0.4** `NOTHING_PRICED` in `assemble.py`: counted work that
  nothing can price now says so. The one `_empty_reason` case that keys
  off dollars rather than scope, because the lines are present, the
  sheets readable, nothing excluded, and the total still zero.
- [x] **0.5** Regression tests: a supplier quote still outranks the
  catalog figure; an item with no stored cost still resolves to nothing
  rather than to a catalog zero; `_labor_basis_note` describes whichever
  tier actually resolved, since a company standard can supply the hours
  while the catalog supplies the rate.
- [x] **0.6** Vocabulary guard: every `source_label` this module can
  emit must be a key in both basis maps. They are read with `.get()`, so
  an unrecognised label writes no disclosure and adds no exposure — a new
  tier would price lines while silently *narrowing* the range it is
  meant to widen, and nothing would fail. Adding `"Catalog estimate"` is
  exactly the change that could have done it.

**Verified:** `1883 passed, 1 skipped` on the full backend suite.

- [x] **0.7** Re-measured every project in the local database through
  `build_estimate_out`. The gate was distorting far more than the three
  projects §3 step 7 named:

  | Project | `pricing_source` | Before | After | Counted |
  |---|---|---|---|---|
  | Test November 16 | deterministic | **$0.00** | **$23,651.26** | 35 |
  | Kittles Saxony (Sept) | deterministic | $322.60 | $15,573.18 | 14 |
  | Northgate Medical — Bldg B | *null* | $0.00 | $90,400.72 | 154 |
  | Unalaska Library — LLM run | deterministic | — | $291,415.02 | 208 |
  | Kittles Saxony PHASE1 | llm | $39,662.17 | **$39,662.17** | 18 |

  The last row is the non-regression signal: the keyed path is
  bit-identical, so nothing about the model path moved. The honest empty
  states still fire — the FedEx set still says no sheet could be read,
  and a project that read sheets and counted nothing still says that
  rather than reporting a total.

**Not a fix for the headline gap, as predicted.** The Kittle's figure
the reference is measured against came off the `llm` path and is
unchanged. S1 was the worst defect found and never the cause of the 5.4%
— §4 says so explicitly. What Phase 0 bought is that every phase after
it writes quantities onto a floor that can price them.

## Phase 1 — The evidence bundle and the bid record

**The contract, built before anything writes through it.** Spec §5a and
§6 Phase 1. Nothing user-visible lands in this phase; what lands is the
two types every later phase depends on, which is the rework the old
ordering existed to avoid.

- [ ] **1.1** `EvidenceBundle` as a type: per sheet, everything readable
  — number, title, discipline, revision, scale, schedule text, legend
  entries, plan notes — plus spec sections, the addendum narrative, and
  detector output (tag, count, coordinates, sheet).
- [ ] **1.2** Every contribution tagged with **what produced it**. The
  pass has to know a deterministic count is exact and an OCR'd schedule
  may not be; a bundle that flattens them invites the model to average
  over a fact.
- [ ] **1.3** **A detector that found nothing says so.** An empty list
  and "no clusters resolved on ES100" are different claims, and the
  second is the one that keeps a silent gap from reading as "no devices
  here". Test that a sheet with no clusters produces a stated absence.
- [ ] **1.4** Assembled **once per run and stored**, not rebuilt per
  stage. A 719-page spec and 11 sheets per stage is the cost problem
  §2.5's metering exists for.
- [ ] **1.5** `BidLine` as a type: name, system, quantity, unit
  (`ea`/`ft`/`ls`), origin, basis, `derivation`, `evidence`, confidence,
  sheet number. Every field a number or a closed vocabulary.
- [ ] **1.6** `validate_bid_line` at the boundary, modelled on
  `validate_assumption`: six-field discipline, closed sets, **refuse
  rather than coerce**. A clamped quantity is a fabricated number
  wearing a validated tag.
- [ ] **1.7** **Nothing downstream parses `derivation`.** It is displayed
  and never read back. A free-text field something parses is invariant 11
  defeated through a side door — assert it with a test, not a comment.
- [ ] **1.8** Plausibility bounds, refused not clamped. A line claiming
  an implausible quantity for its sheet is rejected at the boundary.
- [ ] **1.9** The frozen eval set: a stored bundle in, an expected bid
  record out, replayable. This is the whole answer to "a broad pass is
  harder to grade", and it only works because both sides are types.
- [ ] **1.10** Decision 1's placement-less line: `origin = "counted"`,
  `position = NULL`, and a **required** evidence citation naming sheet,
  schedule and row. A `counted` row with empty evidence is refused.
  Migration if a new column is needed.
- [ ] **1.11** **Marker integrity:** a placement-less item renders in the
  table and the drawer and draws **no canvas marker**. `CLAUDE.md`'s "no
  marker without a position" already says it; test it.
- [ ] **1.12** One new basis key for a quantity derived from this
  project's own documents — narrower than `rule_of_thumb` (0.25), wider
  than `firm_default` (0.10). Spec §5a's resolution of the read /
  inferred / assumed gap without a third origin value. Update
  `rom-estimate.md`'s basis table in the same change; `basis.py`'s
  docstring requires the two stay in step.

**Verification:** `validate_bid_line` refuses a line missing evidence, a
line with an unrecognised basis, an out-of-bounds quantity, and an
instruction-shaped `derivation` that something tried to parse. The eval
harness replays a stored bundle.

## Phase 2 — The estimating pass does steps 1–5

Stages with typed records between them, never one call — that is what
keeps invariant 12 true and each stage separately gradable.

- [ ] **2.1** **Govern (step 1).** The addendum narrative names its own
  replaced sheets in a sentence, and §3 step 1 confirmed that sentence is
  already in the scope table unread. The pass reads it and *proposes* the
  supersede list; a person confirms, through the `schedule/propose.py`
  shape. Easier here than under the old architecture, which needed
  mechanical sheet-number matching.
- [ ] **2.2** Let `read()` detect sheets for `Addendum` as well as
  `Drawings` (`engine/documents.py:195`) so the five addendum pages
  become sheets at all.
- [ ] **2.3** Write `superseded_at` in `merge.py`, which owns engine
  writes. Remove the `:295` comment saying nothing does.
- [ ] **2.4** **Approval guard, non-negotiable.** A superseded sheet
  keeps every item and every approval and merely stops contributing to
  totals — the shape a vanished re-read page already has. Test that an
  *Estimator approved* item on a superseded sheet still exists and is
  still attributed.
- [ ] **2.5** **Read (step 2).** Typed facts out of every schedule,
  legend, one-line and note, over the **already-stored** `schedule_text`
  and `legend`. No new PDF pass and no parser in the API process — the
  worker owns bytes.
- [ ] **2.6** Relax `documents.py:159` so plan-sheet general notes reach
  the bundle. Test that ES100's notes produce statements — that is where
  the reference found telecom conduit, sign power and camera conduit.
- [ ] **2.7** **Injection guard.** Document text is untrusted. The
  containment is the output schema (1.6) plus the bounds (1.8), not the
  prompt wording. Test a schedule cell carrying an instruction-shaped
  string and assert it reaches the bundle as data and changes nothing
  about what the pass is permitted to emit.
- [ ] **2.8** **Quantify (steps 2–3).** `BidLine`s with quantities, each
  labelled read or derived, each citing its evidence.
- [ ] **2.9** **Reconciliation — the critical task.** A schedule row for
  type `L4` and four `L4` tag placements are **one** line: the schedule
  names what, the plan counts how many. Never summed. Where they
  disagree the line is *Needs attention* with both figures shown. Test
  the double-count case explicitly: every other failure in this document
  understates, and a product whose premise is "never confidently wrong"
  cannot start being wrong in the expensive direction.
- [ ] **2.10** Route naming through Classification. No parallel namer —
  `CLAUDE.md` and `resolve_assembly_parent`'s comment both record the
  trap.
- [ ] **2.11** **Expand (step 5).** Implied material per line,
  parent-linked, through the existing `engine/assemblies.py` path.
- [ ] **2.12** Amend [`docs/product/agent-architecture.md`](../product/agent-architecture.md).
  The pass is a new nature and has to be named as one rather than
  smuggled into an existing agent's box, or the architecture doc quietly
  contradicts the code.

**Verification:** a Kittle's run carries panels, a transformer, RTUs and
site poles as lines with a basis and an evidence citation; `E-501`,
`E-502`, `EP101`, `EL101`, `EL201` are superseded from the original set
and live from the addendum; no item is double counted against its tag
cluster; record direct cost.

## Phase 3 — Circuits, loads and derived quantities

Decision 2 is settled: run lengths become real `ft` line items, per
circuit, with **no project-wide footage total printed as a primary
figure**. Depends on Phase 2 — a circuit does not exist until panel
schedules are read.

- [ ] **3.1** A circuit as a record: panel, number, load, what it feeds.
  Read from the panel schedule, never guessed.
- [ ] **3.2** Derived counts where density defeats counting — load ÷
  per-unit draw ÷ spacing. Rides the existing companion-allowance
  machinery: `origin = "assumed"`, reads *Guessed*, four fields, named
  confidence reasons, basis `rule_of_thumb`.
- [ ] **3.3** **Decline rather than assume a divisor.** If the luminaire
  schedule's wattage is unreadable, emit nothing. An invented divisor is
  a confidently wrong quantity. Test the unreadable-schedule path.
- [ ] **3.4** **Never overwrite the counted line.** The 29 counted `L1`
  placements stay as counted; the derived shortfall is a companion line
  beside them. `merge.py` owns that row. Test a re-run preserves both.
- [ ] **3.5** Run lengths per decision 2: home run per circuit plus a
  drop per device, replacing flat `FEET_PER_DEVICE`. Keep the rule one
  named constant per component, each stating it is a firm rule, and put
  the rule as applied into the line's `derivation` — that field is what
  makes step 6's "and say so" real rather than implied.
- [ ] **3.6** **A guess never writes `Sheet.scale`.** ES100 has no
  scale; a derived length there leaves the sheet unscaled, its measured
  items *Missing information*, and Export blocked. Test that Export
  still blocks after Phase 3 runs.
- [ ] **3.7** Verify every consumer of a length unit: totals, the
  takeoff table, both pricing grids, the schedule's stage hours, and
  `merge.py`. This is the largest blast radius in the plan, which is why
  it sits behind the pricing floor and the schedule read rather than in
  front of them.
- [ ] **3.7a** **No project-wide footage total as a primary figure.**
  `generate_takeoff.py`'s objection is kept, narrowed to what it
  establishes: a figure multiplied out of a flat per-device rule traces
  to nothing, while a per-circuit length traces to that circuit, its
  devices and a stated rule. Footage rolls up the way device counts do;
  it does not headline.
- [ ] **3.8** Re-check that `_is_measured` and the unscaled-sheet
  allowance now fire, since measured items will exist for the first time.

**Verification:** track lighting carries a derived head count marked
*Guessed* with a confidence meter and a stated basis, beside an
unchanged counted line; ES100 still blocks Export; record direct cost.

## Phase 4 — Sharpen the detectors

Reframed by spec §5a, and this is the phase the philosophy change most
changes. It is no longer "unblock the pipeline by widening the
vocabulary" — after Phase 2 the pipeline is not blocked on it. It is
**making the cheap exact path cover more**, so the pass leans on a read
count where one exists rather than on a derivation. A count the geometry
already has is both cheaper and more exact than one reasoned out of a
picture.

- [ ] **4.1** Asserted counts on known sheets **first** — Counting is
  tested, not tuned. Every change below needs a count that fails when it
  regresses, and no constant may be fitted to the reference.
- [ ] **4.2** Widen `FIXTURE_TYPE_TAGS` (`catalog.py:70`) past A–H to
  the letter-plus-number convention (`L1`–`L13`, `X1`, `X2`).
- [ ] **4.3** Extend `TAG` (`counting.py:28`) to admit a trailing letter
  so `L5E`, `W1E`, `L1A` are counted at all.
- [ ] **4.4** Revisit `MIN_PLACEMENTS = 3`, which drops `L5`, `L6`, `L9`
  and `H1`. **Guard first:** the threshold and the stamp filter exist to
  stop seal glyphs and drafting noise becoming phantom devices, both
  documented with measurements in `counting.py`. Lowering it without a
  replacement guard trades a silent undercount for phantom quantities.
  Prefer a lower threshold *plus* a stronger noise test over a bare
  reduction.
- [ ] **4.5** Grow `TAG_TO_CATALOG` and `CATALOG` toward the item
  classes a real set carries. Keep the catalog's placeholder prices
  honestly labelled.
- [ ] **4.6** Add the missing assemblies: track and suspension, pole
  base and trenching and handhole, sized equipment feeder with
  disconnect, floor box, wall pack, plug mold, CT cabinet, lighting
  contactor.
- [ ] **4.7** Re-examine the misclassifications in spec §3 — `T` on a
  site plan reading as a thermostat, `M` on a lighting plan as a motor
  connection — now that schedules and legends are ingested.

**Verification:** asserted counts on the known set do not regress; the
`UNCLASSIFIED $0` share of clusters falls from 9/15; record direct cost.

## Phase 5 — Non-material costs and the disclosure defects

Decision 3 is settled: these are engine scope, below an unmoved ceiling.
The three disclosure fixes are independent of the cost classes and can go
earlier if convenient.

- [ ] **5.1** Fix the ROM contradiction: the system-allowance generator
  must consult the exclusions, so the document cannot both exclude fire
  alarm and pay for its absence. Test the exact Kittle's case.
- [ ] **5.2** Let an exclusion say "devices by others, rough-in ours" so
  fire alarm stops being all-or-nothing. **Widen its `vocabulary` in the
  same change** — whatever an exclusion can delete must be something a
  document can mention to take the decision away from it.
- [ ] **5.3** Keep a statement's direction coming from
  `ScopeStatement.kind`, never from parsing its words. No second
  classifier.
- [ ] **5.4** Unflatten the bases. 24 of 41 assumptions read
  `class_average`, including "Labor rate" and "Installation hours",
  which are firm defaults. `range.py` computes the budget range from
  these spreads, so a mislabelled basis mis-sizes the range.
- [ ] **5.5** Dedupe the 13 stored "Fire alarm by others" rows, or make
  `write._identity` collapse them.
- [ ] **5.6** Per decision 3, add the missing cost classes with a
  disclosed basis each: sales tax, lifts, dumpster, permit, small tools,
  supports and hangers, roof penetrations, engraving and directories,
  attic stock, testing and as-builts.
- [ ] **5.6a** Rates live as **firm settings**, in
  `schedule/defaults.py`'s shape — the firm's seeded tables, "the
  default" until a firm edits one, exactly as the labor rates already
  are. That gives each one a source and an age for free, which every
  price in this product already owes. A class with no firm setting
  behind it says so rather than defaulting silently.
- [ ] **5.6b** **Sales tax computes off `resolved_lines()`**, never
  stored. A supplier quote applied next week would otherwise leave stale
  tax sitting beside a fresh material figure.
- [ ] **5.6c** **PM hours are labor, not a cost class.** They go through
  the hours model and `resolve_labor` so they reach the manpower chart,
  not in as a dollar line — otherwise Phases and schedule and the ROM
  disagree about how long the job takes.
- [ ] **5.7** **No markup.** Phase 5 adds cost classes only. No agent
  proposes overhead, profit, bond, or a tax *rate* as margin.

**Verification:** the ROM no longer contradicts itself; the range is
computed from real spreads; record direct cost.

## Phase 6 — The honesty check

The property that matters, and the one the baseline fails by 12.8×.

- [ ] **6.1** Assert the published budget range **contains** a
  defensible manual estimate of the same job. Not equality — containment.
- [ ] **6.2** Assert no category is silently absent: a system with
  nothing found says so, on the document.
- [ ] **6.3** Assert the deterministic path produces a non-zero bid.
- [ ] **6.4** Re-run every set in the corpus, not just Kittle's, and
  record direct cost per set. A change that fixes one set and breaks
  three is not a fix.
- [ ] **6.5** Update `README.md` known limitations and `CLAUDE.md` where
  this work changes a stated rule. Any amendment to a `CLAUDE.md`
  invariant gets written down with its reasoning, the way the confidence
  amendment was.

## Risks

| Risk | Why it matters | Mitigation |
|---|---|---|
| Double counting schedule rows against tag clusters | Inflation — the one failure direction this product must not have | 2.9 reconciles to one line and tests the case |
| **The pass inflating generally** | The whole inversion gives quantities a path that is no longer capped by a count, so the understating failure mode is no longer structural. It was doing real safety work by accident | 1.8 bounds and refuses; 2.9 reconciles; 6.4 runs the whole corpus, not one set |
| Lowering `MIN_PLACEMENTS` | Trades silent undercount for phantom devices | 4.4 requires a replacement guard, 4.1 requires asserted counts first |
| Tuning to $741,330 | The reference is one data point with assumed prices, not an answer key | 6.1 tests containment, never equality; no constant fitted |
| A derived quantity overwriting a counted one | Destroys what was read; `merge.py` would fight it | 3.4 keeps counted and companion lines separate |
| Document text steering the pass | Injection surface, and far larger than before: the whole set now reaches the thing that produces quantities. ROADMAP invariant 11 | The output schema is the containment (1.6), not the prompt wording; 1.7 forbids parsing `derivation`; 1.8 bounds quantities; 2.7 tests an instruction-shaped cell. Residual risk stated in spec §5a: injection can make the bid wrong, not make it act |
| A broad pass being ungradable | Five agents have one nature each so each can be scored; "reads everything and bids" resists that | Typed records between stages (2.x), plus 1.9's frozen bundle-in/record-out eval |
| Writing `Sheet.scale` from a guess | Releases *Missing information* items and lets Export through on a guess | 3.6 tests Export still blocks |
| `ft` items breaking totals | Totals feed drawer, table, export, schedule | 3.7 verifies every consumer |
| Per-run cost and latency | A 719-page spec plus 11 sheets, per run | 1.4 assembles the bundle once and stores it; Phase 4 keeps the cheap exact path carrying what it can |
