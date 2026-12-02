# Accurate bid logic: why the platform does not bid, and what to restructure

**Date:** 2026-11-30
**Status:** Diagnosis complete and the three decisions in §8 are settled.
**§5a supersedes the architecture §6 was first written against** — the
estimating pass reads the documents and produces the bid; detectors feed
it rather than gate it. Phase 0 is built and tested; Phases 1–5 follow in
order.
**Reference job:** Kittle's Saxony — 50,000 sq ft single-floor furniture
store, Noblesville IN. Drawings local-only and NDA'd; nothing from
`bid_examples/` is quoted beyond sheet numbers, tag letters, and the
estimator's own summary figures.
**Reads with:** [`rom-estimate.md`](rom-estimate.md) and
[`estimate-without-asking.md`](estimate-without-asking.md) — this
document extends both rather than replacing them.

---

## 1. What was run

A fresh project through the real stack — API, worker, Postgres, MinIO —
on branch `feat/estimate-without-asking` at migration `0033`. Four
documents uploaded the way the browser uploads them: `Electrical
Plans.pdf`, `Specifications.pdf`, `Addendum #1 Electrical`, `Addendum #1
Narrative`. Then **Start takeoff**, to completion of every `read`,
`classify`, `sheet`, `price` and `estimate` job.

The language-model path was live (`pricing_source = "llm"`, HTTP 200s in
the worker log), so this is the engine's *best* configured behaviour, not
its fallback. Market lookups were off — `ONEBUILD_API_KEY` and
`SERPAPI_KEY` are unset — so no supplier or market API was contacted.

Reproduced findings are cited as file:line, a query result, or a probe of
an existing pure function. Nothing below is inferred from reading alone.

## 2. The headline

| | Platform | Manual reference | Platform as % |
|---|---|---|---|
| Material | $24,204 | $433,103 | 5.6% |
| Labor | $15,458 | $263,009 | 5.9% |
| Labor hours | 198 | 3,414 | 5.8% |
| **Total direct cost** | **$39,662** | **$741,330** | **5.4%** |
| Stated budget range | $21,540 – $57,784 | — | — |

The reference total is **12.8× the top of the range the platform itself
published**. That is the finding that matters more than the ratio: the
product is not merely low, it is low *and confident*, and its own
disclosed uncertainty does not reach the answer. A GC handed this
document would not be warned.

Counted items: 14. Companion allowances: 5. Assumptions: 41.

By system, against the reference's six sections:

| Platform system | Platform $ | Reference section | Reference material $ |
|---|---|---|---|
| Lighting | 22,155 | D. Lighting and controls | 209,440 |
| Power | 4,742 | C. Power devices and branch wiring | 71,832 |
| Low voltage | 2,217 | — | — |
| Life safety | 1,493 | — | — |
| Unassigned / Unknown | 9,056 | — | — |
| *nothing* | 0 | A. Service and distribution | 40,454 |
| *nothing* | 0 | B. Mechanical and plumbing connections | 24,182 |
| *nothing* | 0 | E. Site lighting | 58,235 |
| *nothing* | 0 | F. Fire alarm rough-in, support, general | 28,960 |

Three of the reference's six sections are **entirely absent**, not
under-counted. That shape — whole categories missing rather than every
line being light — is what points at the root cause.

## 3. Step by step

### Step 1 — Decide which documents govern ❌

The addendum does not supersede anything.

`engine/documents.py:195` — `read()` produces sheets only for
`doc_type == "Drawings"`. Every other type returns
`DocumentReading(sheets=[], ...)` and contributes `context_text` alone.
`Addendum #1 Electrical` is uploaded as `Addendum`, so it yields **zero
sheets**.

Page counts make the loss exact. `Electrical Plans.pdf` is 11 pages and
the run found 11 sheets, so **sheet detection missed nothing** — the
Documents agent is not a cause anywhere in this diagnosis.
`Addendum #1 Electrical` is **5 pages**, against the 5 sheets the
narrative names as replaced (E-501, E-502, EP101, EL101, EL201). Five
replacement sheets, one per page, none ingested.

The run's 11 sheets all came from the original `Electrical Plans.pdf`.
Every one has `revision = ''` and `superseded_at = NULL`. The column
exists and every read path honours it (`totals.py:73`,
`projects.py:106`, `siblings.py:121`, `assemble.py:360`), but
`takeoff/merge.py:295` states the reason plainly: *"nothing writes
`superseded_at`: a project holds one"*.

So the engine counted `E-501`, `E-502`, `EP101`, `EL101` and `EL201`
from the **original** drawings — the five sheets the addendum narrative
says it replaced. The information was not missed; it was read and then
dropped. The narrative's own sentence is sitting in the scope table:
*"Lighting fixtures and Sheet Plan Notes changed and (2) exit signs
added for employee exit."*

This is a correctness risk rather than a magnitude one on this set, and
it is the most dangerous kind: counting from a superseded sheet is
invisible in the output.

### Step 2 — Read structured data before pictures ❌

**This is the primary root cause.** The structured data is extracted and
then never becomes a quantity.

Sheet detection is genuinely good. All 11 sheets, correct numbers,
correct kinds, and the schedule text is captured:

| Sheet | Kind | Scale | Schedule text | Legend entries |
|---|---|---|---|---|
| E-000 | legend | 1/8" = 1 | 20,262 ch | 104 |
| E-501 | schedule | — | 7,193 ch | 59 |
| E-502 | schedule | — | 5,052 ch | 6 |
| E-401 | diagram | — | 3,228 ch | 4 |
| EP101 | plan | 1/16" = 1 | 5,134 ch | 2 |
| ES100 | plan | **(none)** | 0 | 0 |

Then it is used only as *naming context*. `classification.py:283` builds
one blob and `llm.estimate(tags, full_context, location)` is called with
**a list of tags and counts**. The result is keyed by tag. And every row's
quantity is one line, `rows.py:178`:

```python
qty = cluster.count
```

A quantity can only ever be the number of times a text tag was repeated
on a plan. Counting reinforces this — `counting.py:165` returns `[]`
unless `sheet.kind == "plan"`, with the comment *"only a plan carries
devices; a schedule is read, not counted"*. Nothing then reads it.

So everything the reference took from a schedule is missing: Panel H1,
Panel L1, transformer T-1, RTU-1 to 5, the small mechanical equipment,
the CT cabinet, every breaker, every feeder, and the 10 site poles.
That is reference sections A, B and E — **$122,871 of material** — with
no mechanism to enter the takeoff.

Plan notes have a second, separate gap. `documents.py:159`:

```python
candidates = [s for s in sheets if s.kind != "plan"]
```

Scope extraction reads only *non-plan* sheets, so a plan's general-notes
block is never read. ES100's notes are where the reference found telecom
conduit, sign power, the roundabout holiday feed and camera conduit;
none appear among the 46 scope statements captured.

### Step 3 — Label every quantity read, inferred or assumed ✅

This works, and the vocabulary is already right.

`Item.origin ∈ {counted, assumed}`, enforced in the database
(`ck_items_origin`). `Item.classification_basis == "inferred"` marks a
name read from surrounding context rather than matched to a legend row
(`classification.py:_mark_inferred`, deliberately keyed off the parsed
legend rather than a model's self-report). The run shows all 14 counted
items `inferred` and all 5 allowances `assumed`, each with a 1–10
confidence and named reasons.

One honest limit: `inferred` describes the **name**, not the quantity.
A quantity read off a schedule — which step 2 will introduce — has no
state yet. §8 decision 1.

### Step 4 — Infer what cannot be counted ⚠️

The machinery exists and is well built. It cannot reach this job.

`estimate/complete.py` writes companion allowance lines for five cases,
and the run produced five, worth about $9,100. But every case is a
**share of what this project already counted** — `_ClassAverage`,
and `_system_allowances` opens with:

```python
counted_cost = averages.total_cost
if counted_cost <= 0:
    return []
```

That is the correct design for honesty (a share of zero is zero, so a
project with nothing counted fabricates nothing) and it is exactly why
it cannot rescue a missed-scope problem: **it multiplies a broken base.**

Worse, `SYSTEM_SHARES` (`complete.py:100`) covers only three systems —
Fire alarm, Low voltage, Life safety. It has no cell for Lighting,
Power, Distribution, Mechanical connections or Site lighting. The four
sections carrying the money have no safety net at all.

The specific inference the reference relied on is also impossible today.
Track lighting was too dense to count, so heads were derived from panel
circuit loads: total VA ÷ head wattage, at ~4 ft per head → ~1,000 heads
on ~4,000 ft. That needs panel-schedule loads (step 2) and a circuit
model. `grep -rn circuit api/app/engine api/app/estimate` returns two
hits, both unrelated prose. **Nothing in the product models a circuit.**

The platform counted the same track as **29 heads** — the number of `L1`
tag placements on EL101.

### Step 5 — Expand each item into implied material ⚠️

Real and working, but a thin table.

`engine/assemblies.py` gives a receptacle its box, mud ring, plate,
conductors, conduit, connectors and wire nuts, and the expansion is
wired into both classification paths (`rows.py:resolve_assembly_parent`
for the model path, `pricing.price_item` for the deterministic one).
Gear is fed rather than branch-wired — a panel gets #4, a disconnect #10.
That is correct thinking.

It covers 13 parents against a catalog of 11 items. Missing, all of them
reference line items: track and suspension kits, pole base and trenching
and handholes, RTU disconnect-plus-sized-feeder, floor boxes, wall packs,
plug mold, CT cabinet, lighting contactor.

`expand()` returns an empty assembly for an unknown id, so the device is
priced bare — understating rather than fabricating, which is the right
direction to fail. It is disclosed, too, in the project's own words:

> 4 item types (Fire alarm device (notification/initiating), Motor
> connection, Photocell / pilot-light switch and 1 other) could not be
> matched to a standard assembly and were priced as the device alone,
> with no box, wire or conduit behind them.

### Step 6 — Estimate runs with explicit rules ❌

There are no run quantities anywhere in the product.

Across **every project in the database — 777 items — the units are only
`ea`, `ls` and `EA`. Not one `ft`.** Zero items carry a `path`.

The rule itself is a flat constant, `assemblies.py:23`:

```python
FEET_PER_DEVICE = 30.0
```

Thirty feet per device, uniformly, folded into the parent's
`material_cost`. The reference's rule is structurally different — a home
run per circuit plus a drop per device (36 circuits × 110 ft + 120
devices × 18 ft) — and cannot be expressed without a circuit.

`generate_takeoff.py`'s docstring makes the omission deliberate:

> What is deliberately NOT produced here: a total footage figure. […]
> there is no stored quantity to total, and deriving one from the rule
> would mean printing a number traceable to nothing.

The reasoning is sound and the consequence is severe. Wire and conduit —
which `ROADMAP.md` 2.1 calls the largest single threat to a defensible
total, and which the reference prices at roughly 75,000 ft of conductor
and 21,000 ft of raceway — exist only as a dollar smear inside device
rows, with no quantity an estimator can check, sort, or correct.

A second consequence: because nothing is ever measured, `_is_measured()`
never fires, so the unscaled-sheet allowance (case 2) and the "scaled
from the drawing" basis are dead in practice. ES100 genuinely has no
scale, and the product has nothing to say about it.

Labor hours *are* modelled — unit hours per catalog item × quantity,
198 hours on the run — so the hours machinery is sound and simply
inherits the quantity shortfall.

### Step 7 — Price from a source ⚠️ / ❌ severity-1 bug

The precedence chain is right, and every tier carries its source and age:
Supplier quote (supplier name + date) → Company price (stale past 180
days → *Needs attention*) → Market estimate (location + fetch date, with
a wide-range check) → Regional baseline → nothing. `resolved_lines`
deliberately re-resolves live rather than trusting `Item`'s stored
columns, so a supplier quote is never ignored.

**The defect:** three resolvers gate the engine's own stored numbers
behind one flag — `pricing.py:115`, `:141`, `:166`:

```python
if project.pricing_source == "llm" and item.quantity and item.material_cost:
```

On the deterministic path — the documented fallback when
`ANTHROPIC_API_KEY` is absent or the model call fails — every line
resolves `missing`, and `totals.py:239` substitutes `Decimal("0")`.

Probed directly on the pure functions, same item, same stored costs:

| `pricing_source` | material | labor | line total |
|---|---|---|---|
| `"llm"` | $4,315.80 | $3,182.40 | **$7,498.20** |
| `"deterministic"` | $0 | $0 | **$0** |

And it is not hypothetical. Three projects in this database:

| Project | Direct cost | Counted | Unpriced | `empty_reason` |
|---|---|---|---|---|
| Test November 16 | **$0.00** | 35 | 35 | `None` |
| Kittles Saxony (Sept, deterministic) | **$322.60** | 14 | 11 | `None` |
| Kittles Saxony PHASE1 (llm) | $39,662.17 | 18 | 1 | `None` |

A project with 35 counted items reports **$0.00 total direct cost**, and
because `empty_reason` is `None` the screen presents that as a real
number rather than an empty state. The engine's advertised degraded mode
produces a zero bid that does not say it is zero.

### Step 8 — Add non-material costs, then stop ❌ / ✅

The stopping point is honoured exactly. `RomTotals.direct_cost` is
material + labor and nothing else; no markup, overhead, profit, bond or
tax is proposed anywhere. ROADMAP invariant 13 holds.

But the costs that belong *below* that line are entirely absent.
`grep -rl "sales_tax\|dumpster\|permit_cost\|small_tools\|consumables"
api/app/` matches **no file**. The reference carries $14,900 of lifts,
dumpster, permit and tools, plus $30,317 of sales tax on material —
$45,217, about 6% of its direct cost — and beyond those, a
supports-and-hangers lot (~3% of material), roof penetrations, engraving
and directories, attic stock, testing and as-builts, and 160 hours of
project management. None has a representation.

Whether sales tax and lifts sit inside "total direct cost" or above it
with markup is a product question, not a bug. §8 decision 3.

### Step 9 — Disclose exclusions and assumptions ✅ with two defects

The disclosure discipline is the strongest part of the system.
`validate_assumption` refuses any assumption missing section, title,
found, why, basis or where, and refuses a basis outside the closed nine.
The run produced 41 assumptions and a qualifications block.

The spec rule the reference called out is read correctly. Spec 28 31 00
1.03 B makes fire alarm devices another contractor's scope, and the
exclusion fired: `excluded_value = 4890.00`, which is exactly the 30
counted fire-alarm devices ($2,550 material + $2,340 labor). The
mechanism works.

**Defect A — the ROM contradicts itself.** The same document carries
*"Fire alarm by others"* (removing $4,890) **and** *"No fire alarm work
was found on this set"* (an allowance for its absence). Two generators
that do not consult each other: the exclusion removes the counted lines,
then `_covered_systems` reads the remaining resolved lines, sees no fire
alarm, and tops it up. The document both excludes the work and pays for
missing it.

There is a third problem underneath: the exclusion is too broad. The
reference excludes fire alarm *devices* while **including** the boxes and
conduit as EC scope — $28,960 of material and 406 hours. The platform
has no way to express "devices by others, rough-in ours", so it removes
the lot.

**Defect B — basis flattening.** 24 of 41 assumptions carry
`class_average`, including *"Labor rate"* and *"Installation hours"*,
which are firm defaults, and every system allowance. `basis.py` defines
nine bases with distinct spreads precisely so `range.py` can compute a
dollar-weighted budget range from them. Collapsing most onto one basis
mis-sizes the range — and the range is what should have warned the reader
that $39,662 might be wrong by an order of magnitude. It did not.

Minor: *"Fire alarm by others"* is stored 13 times, once per vocabulary
keyword. Display dedupes it; the data is 13 rows.

### Also observed — misclassification

Not one of the nine steps, but it shapes the numbers:

- `T` × 22 on **ES100** (the *site* plan) → *"Thermostat / temperature
  sensor rough-in"*. The reference concluded no data devices were drawn
  at all and carried 15 voice/data rough-ins as an explicit allowance. A
  site plan has no thermostats.
- `M` × 7 on **EL101** (lighting) → *"Motor connection"*.
- `TOP` × 5 on EL201 → *"Note - conduit/device annotation"*, $0 — read
  correctly as not-a-device, yet still written as an item row.
- **Zero receptacles counted on EP101**, against the reference's 90
  duplex, 16 GFCI, 9 weatherproof and 70 floor boxes.

The counting vocabulary is the cause. `catalog.py:70`:

```python
FIXTURE_TYPE_TAGS = set("ABCDEFGH")
```

Single letters A–H. This set numbers its fixtures `L1`–`L13`, `X1`,
`X2`, `W1E`, `L2E`, `L5E`. So on the deterministic path **9 of 15
clusters priced $0 as "Unclassified symbol"** — including `L1` (29
placements, the track) and `X1` (7, the exit signs). `TAG_TO_CATALOG`
holds 10 keys; `X` is there but `X1` is not.

Three more layers drop real tags before classification sees them:

- `TAG = ^[A-Z]{1,3}\d{0,2}$` rejects `L5E`, `W1E`, `L1A` outright —
  letters may not follow digits, so they are never counted at all.
- `MIN_PLACEMENTS = 3` drops `L5` (2), `L9` (2), `L6` (1) — all real
  fixture types in the reference — and `H1` (1), which is **Panel H1**.
- Total placements in all clusters across the whole set: **152**.

The language-model path rescues the *naming* (it correctly produced
"Track-mounted LED head", "LED exit sign with battery backup") but it is
handed only the tags that survived counting, so it cannot recover a
dropped one.

## 4. Ranked root causes

Ranked by contribution to the $701,668 gap, with the severity-1 bug
called out separately because it does not explain this run.

**S1. Pricing silently resolves a whole project to $0.** Not a cause of
*this* gap — the model path ran — but the worst defect found. The
`pricing_source == "llm"` gate (`pricing.py:115/141/166`) makes the
documented no-key fallback produce a $0 bid with `empty_reason = None`.
Evidence: "Test November 16", $0.00 on 35 counted items; pure-function
probe above.

**1. No path from structured data to a quantity** (step 2). Roughly half
the reference scope has no symbol to count — schedules, the one-line,
panel loads, plan notes. `rows.py:178` makes every quantity a tag count;
`counting.py:165` refuses to read a schedule sheet; `documents.py:159`
refuses to read a plan's notes. Accounts for reference sections A, B and
E outright: **~$122,900 material, ~685 hours**.

**2. The counting vocabulary drops this set's real tags** (upstream of
2 and 5). `FIXTURE_TYPE_TAGS = "ABCDEFGH"`, 10 `TAG_TO_CATALOG` keys, a
regex that rejects `L5E`/`W1E`, and `MIN_PLACEMENTS = 3` that drops
`L5`/`L6`/`L9`/`H1`. 152 placements found on an entire 50,000 sq ft set.

**3. A quantity cannot exceed its placement count** (step 4). Track
heads: 29 counted against ~1,000 derived. No circuit or load model
exists to derive what is too dense to count. **~$180,000 of reference
section D.**

**4. No run-length model** (step 6). Zero `ft` items in 777. Wire and
conduit are a flat 30 ft/device dollar smear with no checkable quantity.
A large share of the reference's $433,103 material.

**5. Allowances multiply a broken base** (step 4). Share-of-counted-cost
by design, and `SYSTEM_SHARES` covers only three systems, none of which
carry the money. The one mechanism that could have flagged the shortfall
is structurally unable to.

**6. No non-material costs** (step 8). ~$45,200 of the reference,
structurally absent, plus supports, testing, attic stock and PM hours.

**7. The addendum does not supersede** (step 1). Five sheets counted
from superseded drawings. Low magnitude here, high correctness risk, and
invisible in the output.

**8. Basis flattening and the self-contradicting ROM** (step 9). The
budget range cannot cover the error it should have flagged, and the
document simultaneously excludes fire alarm and pays for its absence.

## 5. What is already right, and must not be broken

Worth stating, because the restructuring touches all of it:

- The four review labels, and counted/assumed as a separate axis.
- `validate_assumption`'s six-field refusal, and the nine-key basis set.
- `resolved_lines` as the single money path, re-resolving live so a
  supplier quote is never overwritten.
- `merge.py`'s approval preservation — a re-run never discards judgment.
- Stopping at total direct cost.
- Confidence as an explained 1–10 with named reasons, never a percentage.
- Companion allowances carrying money on `ready` rows rather than
  inventing a fifth label.
- Counting as tested-not-tuned geometry, and the Counting/Classification
  split — as *a detector*. §5a changes what it is the source of.

## 5a. The philosophy change

Decided 2026-11-30 at the estimator's direction, and it supersedes the
sequencing §6 was first written against.

**What the platform believes today.** A quantity is how many times a text
tag repeats on a plan sheet. That is not a bug anywhere; it is the
architecture. `counting.py` finds clusters, `classification.py` names
them, and `rows.py:178` is the whole quantity model:

```python
qty = cluster.count
```

Everything a detector cannot find is therefore not under-counted but
**absent**, and absence is invisible in the output. That single belief is
root causes 1 through 4 — no schedule path, no circuit, no footage, no
safety net that can exceed its own base — and patching them one at a time
would be four workarounds for one assumption.

**What it believes after this.** The estimating pass reads everything
readable and produces the bid, doing the nine steps. Deterministic
detectors — symbol counting, schedule parsing, scale detection, whatever
is built later — are **evidence handed to it**, not gates on what it is
allowed to find.

```
                 ┌─ sheet text, legends, schedules, one-line, plan notes
 documents ──────┼─ spec sections, addendum narrative
                 └─ detector output: tag clusters, counts, coordinates,
                    each labelled with what produced it
                            │
                            ▼
                    the estimating pass        ← the nine steps
                            │
                            ▼
                    a typed bid record         ← validated, never prose
                            │
                            ▼
              merge → items + assumptions → a person approves
```

**Why this is the right direction and not merely a different one.** The
failure mode inverts, and the new one is recoverable. Today a missing
detector produces a confident short number — reference sections A, B and
E read as $0 with nothing saying so. After this, a missing detector
produces a *less precise* number that says which parts rest on reading
rather than counting, and the budget range widens accordingly. A
customer can use the second and cannot use the first. That is the whole
argument.

**What this makes of the five agents.** Counting keeps its nature exactly
— deterministic geometry, tested against asserted counts, never tuned —
and stops being the quantity ceiling. Classification keeps naming, and
gains the schedule as a second source of names. The estimating pass is a
new nature and has to be named as one rather than smuggled into an
existing agent's box; [`docs/product/agent-architecture.md`](../product/agent-architecture.md)
needs amending alongside this, not quietly contradicting.

**Three problems the inversion creates, and how each is answered.**

*Injection.* Feeding the whole set to the thing that produces quantities
is a far larger surface than today's list of tags, and ROADMAP invariant
11 is the rule at stake. Prompt wording is not the defence. Three things
are:

1. **The output schema is the containment.** The pass cannot emit an
   action — only bid lines whose every field is a closed vocabulary or a
   number. A crafted sheet can at worst make a quantity wrong, which is
   the same class of risk a misread sheet already carries. It cannot make
   the system *do* anything.
2. **Bounds.** A line claiming an implausible quantity for its sheet area
   is refused at the boundary, the way `validate_assumption` refuses a
   five-field assumption. Refused, not clamped — a clamped number is a
   fabricated one.
3. **The approval gate.** Nothing counts until a person says so, and
   every line states what it rests on. This is the reason the gate exists
   and it does not weaken here.

Honest statement of the residual risk: injection can make the bid wrong.
It cannot make it act, and a wrong line arrives with its evidence
citation attached and a person in front of it.

*Measurability.* Five agents each have one nature so each can be scored
separately, and a pass that "reads everything and bids" is harder to
grade. Two answers. The nine steps are **stages with typed records
between them**, not one blob — so each stage is separately replayable,
which is also what keeps invariant 12 true. And the pass gets its own
frozen eval set: a stored evidence bundle in, an expected bid record out.
Counting's asserted counts stay as they are, independently.

*Cost and latency.* Reading a 719-page spec and 11 drawing sheets per run
is not free, and §2.5's metering exists for exactly this. Not a blocker,
but it is why the evidence bundle is **assembled once per run and
stored** rather than rebuilt per stage, and why detector output stays
valuable: a count the geometry already has is cheaper and more exact than
one read out of a picture.

**What the open third label becomes.** Your step 3 labels a quantity
read, inferred, or assumed; `Item.origin` holds two values. The gap is
real — "inferred from this project's own panel loads" is materially
stronger than "assumed from a rule of thumb" and the range should price
them differently. Resolved **without a third origin value**: `origin`
stays the two-valued money axis that drives the counted/assumed colours,
and the *basis* carries which kind of assumption it is. That needs one
new basis key for a derivation from this project's own documents,
narrower than `rule_of_thumb`'s 0.25 and wider than `firm_default`'s
0.10. Adding a key is a deliberate act and §9 permits it; adding a third
origin would touch the `--slate`/`--plum` pair and the ROM's one axis,
for information the basis already carries.

## 6. The restructuring

Ordered so each step is independently shippable and each later one
depends on an earlier being true. **The order matters more than the
contents.** Two reasons, and they are the reasons the sequence is not
negotiable: every phase from 2 on writes quantities, and quantities on a
broken pricing floor read as $0 (hence Phase 0 first); and every phase
from 2 on writes through one contract, so the contract is built before
anything writes through it (hence Phase 1).

### Phase 0 — Stop reporting $0 as a number *(fixes S1)* — **done**

Make an unpriced line visible instead of free. Two parts, both landed:

1. The engine's own catalog figure prices a line on **any** path, under a
   label that claims only what that path can claim. `"Catalog estimate"`
   sits one tier below `"Regional baseline"` rather than replacing it:
   the regional label asserts a region was priced, which only the
   classification call with a key can assert, and `pricing_note` is the
   sentence backing it. A catalog figure asserts only what
   `engine/catalog.py` is — a rough per-class price, not a quote.
2. Counted work that nothing can price now says so. `_empty_reason`
   gained the one case that keys off dollars rather than scope: lines
   present, sheets readable, nothing excluded, total still zero. A total
   of zero and an absent total are opposite claims, and the document
   could not previously tell them apart.

**Why the gate was there, since the fix had to preserve it:** deleting it
outright would have labelled a hand-set placeholder "Regional baseline"
and attached `pricing_note`'s regional sentence to it, which is a
stronger claim than the number deserves.

**Breaks if done wrong:** `supplier_quote` or `estimator_entered` as the
basis would put *zero* spread on a placeholder and **narrow** the range —
the exact inverse of the truth. Both labels map to `class_average`
(0.20), so the looseness reaches `range.py` either way. And no resolved
price is written back onto `Item`; `resolved_lines`' whole contract is
live resolution.

**Stays inside the rules:** every price carries its source, and the
catalog note states plainly that it is undated and unquoted rather than
inventing an "as of" it does not have. No new review label. Still stops
at direct cost.

**Landed:** `takeoff/pricing.py` (the two tiers and
`_labor_basis_note`), `estimate/generate_cost.py` (both basis maps),
`estimate/assemble.py` (`NOTHING_PRICED`). Tests: the deterministic path
now prices counted work and the range widens; counted work nothing can
price says so; and a guard asserting every label this module emits is a
key in both basis maps — the maps are read with `.get()`, so a new tier
would otherwise price lines while silently narrowing the range it is
meant to widen.

### Phase 1 — The evidence bundle and the bid record *(the contract)*

Nothing user-visible. This is the two typed records every later phase
reads and writes, built before anything depends on them, because
retrofitting a contract under four phases of callers is the rework the
old plan was ordered to avoid.

**The evidence bundle** — assembled once per run, stored, and the single
input to the estimating pass. It carries everything readable about the
set, each item tagged with **what produced it and how much that is
worth**:

| Contribution | Produced by | What it is worth |
|---|---|---|
| Sheet number, title, discipline, revision, scale | Documents agent | Already good; §3 step 2 found all 11 sheets correct |
| Schedule and legend text per sheet | Documents agent | Already stored and currently unread |
| Plan-sheet general notes | *new* — relax `documents.py:159` | Where the reference found telecom, sign power, camera conduit |
| Spec sections | Documents agent | Already feeding scope extraction |
| Addendum narrative | Documents agent | Names its own replaced sheets in words |
| Tag clusters: tag, count, coordinates, sheet | Counting agent | Exact where it fires — a count read out of the file, not estimated |
| Nothing found for a sheet | either | **Stated, not omitted.** A silent gap reads as "no devices here" |

The last row is the one that makes the inversion work. A detector that
found nothing must say *"no clusters resolved on ES100"*, not contribute
an empty list, because the pass has to be able to tell "the drawing has
no devices" from "nothing could read this drawing" — and so does the
estimator, through the sheet's existing unreadable state.

**The bid record** — what the pass emits, validated at the boundary and
refused rather than coerced. Every field is a number or a closed
vocabulary:

```
BidLine
  name            resolves against the catalog, or is flagged custom
  system          closed set (the systems `totals.py` already groups by)
  quantity, unit  unit from a closed set: ea | ft | ls
  origin          counted | assumed            (the existing two-value axis)
  basis           required when assumed, from the closed nine (+1, see §5a)
  derivation      the rule applied, in words: "one home run per circuit
                  (36) at 110 ft, plus one 18 ft drop per device (120)"
  evidence        sheet number, and what on it: schedule row, tag
                  cluster, note number, spec paragraph
  confidence      1–10 with named reasons (`takeoff/confidence.py`)
  sheet_number    which sheet it belongs to
```

`derivation` is the field that makes step 6's "and say so" real, and
`evidence` is what makes decision 1's counted-without-a-placement
admissible. Neither is optional.

**Breaks if done wrong:**

- **A free-text field smuggled into the schema.** Any field the pass can
  fill with arbitrary prose that something downstream then *parses* is
  invariant 11 defeated — extracted document text steering behaviour
  through a side door. `derivation` is displayed and never parsed, and
  the validator must assert that.
- **Coercing instead of refusing.** A quantity out of plausible bounds
  for its sheet is refused, like `validate_assumption` refuses five
  fields. Clamping it produces a fabricated number wearing a validated
  tag.
- **Letting the bundle become a transcript.** It carries document text
  and detector output — facts — never another agent's reasoning.
  Invariant 12.

**Stays inside the rules:** typed records between stages, so each stage
stays separately replayable and separately gradable. The frozen eval set
for the pass is a stored bundle in, an expected bid record out, which is
only possible because both are types.

### Phase 2 — The estimating pass does steps 1–5

The pass, as **stages with typed records between them** rather than one
call. The nine steps are the stage list; this phase builds the first
five. Steps 7 and 9 are largely built already and Phase 5 finishes them.

| Stage | Step | Produces |
|---|---|---|
| Govern | 1 | The sheet set, and which sheets a later document replaced |
| Read | 2 | Typed facts out of every schedule, legend, one-line and note |
| Scope | 3 | Scope statements and exclusions (mostly built) |
| Quantify | 2, 3 | `BidLine`s with quantities, each labelled read or derived |
| Expand | 5 | Implied material per line, parent-linked |

**Govern gets easy under the new architecture, which is worth noticing.**
Under the old one it was mechanical sheet-number matching with a real
risk of superseding the wrong sheet. Here the addendum narrative *states
its own replaced sheets in a sentence*, and §3 step 1 confirmed the
sentence is already sitting in the scope table unread. The pass reads it
and proposes the supersede list; a person confirms, through the same
confirm-before-write shape `propose.py` uses for phases.

**Breaks if done wrong:**

- **Double counting**, and this is the single worst outcome in the whole
  proposal. A luminaire schedule lists type `L4`; the plan also carries
  four `L4` tags. Writing both inflates, and every other failure in this
  document understates — a product whose premise is "never confidently
  wrong" cannot start being wrong in the expensive direction. The
  schedule names *what*, the count says *how many*, and they reconcile
  to **one** line. Where they disagree the line is *Needs attention*
  with both figures shown. Never summed.
- **Superseding a sheet that carries an approved item.** `merge.py`'s
  invariant. A superseded sheet keeps its items and its approvals and
  simply stops contributing to totals, exactly as a vanished re-read
  page does today.
- **A second classifier.** Reading a schedule to decide what an item *is*
  routes through Classification. `resolve_assembly_parent`'s comment
  records this trap already.
- **A marker at a fabricated coordinate.** Per decision 1 a
  schedule-derived line has `position = NULL` and is not drawn.

**Stays inside the rules:** a schedule row is read from the documents, so
it is evidence, and it lands as one of the four labels — *Ready to
review* when the table was legible, *Needs attention* when it conflicts
with the plan. Nothing approved without a person.

### Phase 3 — Runs and derived quantities *(steps 4 and 6, causes 3 and 4)*

Once panel schedules are read, a circuit exists, and both remaining
quantity gaps open at once:

- **Run lengths as real `ft` quantities** — home run per circuit plus a
  drop per device, each line carrying the rule in `derivation`, replacing
  the flat `FEET_PER_DEVICE = 30.0`. Per decision 2, and **no
  project-wide footage total is printed as a primary figure**.
- **Derived counts where density defeats counting** — the reference's
  total VA ÷ per-head watts ÷ spacing. This is a guess, so it rides the
  existing companion-allowance machinery: `origin = "assumed"`, reads
  *Guessed*, four-field disclosure, explained confidence.

**Breaks if done wrong:**

- **A derived count overwriting the counted line beside it.** `merge.py`
  owns that row. The 29 counted `L1` placements stay exactly as counted;
  the derived shortfall is a companion line. This is also what keeps the
  counting eval honest — its asserted counts are asserted against a row
  nothing else writes.
- **A guess writing `Sheet.scale`.** ES100 genuinely has no scale. A
  derived length there leaves the sheet unscaled and its measured items
  *Missing information*, so Export still blocks. The money rides the
  companion line.
- **An invented divisor.** Deriving a count from a load needs the fixture
  wattage, from the luminaire schedule. If that is unreadable the
  derivation **declines** — an assumed wattage produces a confidently
  wrong quantity dressed as a derivation from this project's own
  documents, which is the most credible-looking wrong number this design
  can produce.

**Stays inside the rules:** every derived number is `assumed` with a
basis from the closed set, four-field disclosure, confidence in
`--slate` with named reasons. No fifth label.

### Phase 4 — Sharpen the detectors *(cause 2)*

Reframed by §5a, and this is the phase the philosophy change most
changes. It is no longer "unblock the pipeline by widening the
vocabulary" — after Phase 2 the pipeline is no longer blocked on it.
It is **making the cheap exact path cover more**, so the pass leans on a
read count rather than a derivation where it can.

Widen `FIXTURE_TYPE_TAGS` past A–H to the letter-plus-number convention;
extend the `TAG` regex to admit a trailing letter (`L5E`, `W1E`);
revisit `MIN_PLACEMENTS = 3`; grow `TAG_TO_CATALOG` and the catalog
toward this set's item classes; add the missing assemblies (track and
suspension, pole base and trenching, floor box, wall pack, sized
equipment feeders).

**Breaks if done wrong:** `MIN_PLACEMENTS` and the stamp filter exist to
stop drafting noise and title-block seal glyphs becoming phantom
devices — `counting.py` documents both at length with measurements.
Lowering the threshold without a replacement guard trades a silent
undercount for phantom quantities, and `_MAX_STAMP_SHARE`'s comment
explains which direction is recoverable. **Counting is tested, not
tuned:** every widening needs asserted counts on known sheets, never a
constant fitted to this reference.

**Stays inside the rules:** Counting still emits unlabelled clusters and
Classification still names them. What changed in §5a is what the cluster
*is the source of*, not what Counting is.

### Phase 5 — Non-material costs and the disclosure defects *(steps 8 and 9)*

Add the cost classes with no representation, per decision 3: engine
scope, rates as firm settings in `schedule/defaults.py`'s shape, sales
tax computed off `resolved_lines()` rather than stored, PM hours in the
hours model rather than as a dollar line, and
`RomTotals.direct_cost` still the engine's ceiling.

Then the three disclosure defects:

- Give the exclusion vocabulary a way to say **"devices by others,
  rough-in ours"**, so fire alarm stops being all-or-nothing. The
  reference includes $28,960 of boxes and conduit the platform currently
  removes with the devices.
- Make the system-allowance generator **consult the exclusions**, so the
  ROM cannot both exclude fire alarm and pay an allowance for its
  absence — which the run's own document does today.
- **Unflatten the bases.** 24 of 41 assumptions carry `class_average`,
  including firm defaults that should be `firm_default`. `range.py`
  computes from those spreads, so the flattening mis-sizes the range —
  and the range is what should have warned a reader that $39,662 might
  be wrong by an order of magnitude.

**Breaks if done wrong:** widening an exclusion's reach without widening
its `vocabulary` breaks the rule `CLAUDE.md` states — whatever an
exclusion can delete must be something a document can mention, to take
the decision away from it. And a statement's direction keeps coming from
`ScopeStatement.kind`, never from parsing its words.

**Stays inside the rules:** no agent proposes markup, overhead, profit or
bond, and none of these five is markup.

## 7. How success is judged

Not by matching $741,330. The reference is one estimator's figures with
assumed prices, and §8's constraint is explicit.

Per the task's own standard — each step done correctly and disclosed:

1. Each of the nine steps has an implementation and a test that fails
   when it regresses.
2. Every quantity says whether it was read, derived or assumed, and an
   assumed one names a basis from the closed nine.
3. The published budget range **contains** a defensible manual estimate
   of the same job. Today it misses by 12.8×; that single property is
   the best available proxy for "the disclosure is honest".
4. No category is silently absent. A system with nothing found says so.
5. The deterministic path produces a bid that is not $0.
6. Counting's asserted counts on known sheets do not regress.

## 8. The three decisions, decided

Settled 2026-11-30 at the estimator's direction: *decide them on the same
logic the nine steps already state*. Each one turned out to be answered by
the step it belongs to rather than needing a separate product call, which
is recorded here because that is the reason to trust the answer.

### Decision 1 — A schedule-derived quantity is `counted`, with no placement

**Decided: option (a).** `origin = "counted"`, `position = NULL`, and a
new evidence kind citing the table and sheet the number came from.

Step 2 is *read structured data before pictures*, and step 3 labels a
quantity **read**, inferred, or assumed. A panel read off E-502 is read.
The reference's own words draw the line in the same place — 10 pole
lights, 5 rooftop units, 2 panels and 1 transformer were "read straight
from the schedules," while the track heads were *derived* from circuit
loads. Reading and deriving are different acts in step 2 and step 4
respectively, and the data model has to keep them different.

Option (b) would file a firm's read of its own panel schedule beside a
rule of thumb, and `range.py` would then widen the budget range on
account of a number nobody guessed — a disclosure that is wrong in the
direction of noise. Option (c) adds a third origin value to carry
information `classification_basis` and the evidence kind already carry.

Two consequences this makes binding:

- **`counted` stops implying a placement.** `Item.position` is already
  nullable and `CLAUDE.md`'s "no marker without a position" already
  covers the canvas side: a placement-less item is a table row and a
  takeoff line, and is not drawn. Nothing fabricates a coordinate.
- **Evidence is not optional.** A counted line with no placement must
  cite its table — sheet, schedule name, row. A `counted` row whose
  evidence is empty is the untraceable number this product exists to
  prevent, so the write path refuses it the way `validate_assumption`
  refuses a five-field assumption.

### Decision 2 — Yes, run lengths become real `ft` line items

**Decided.** Step 6 is *estimate runs with explicit rules — home run per
circuit plus a drop per device, **and say so***. A dollar folded into a
device's `material_cost` cannot say so: there is no quantity to show, no
rule to print beside it, and nothing an estimator can correct. The
instruction and the current shape are incompatible, so the shape changes.

`generate_takeoff.py`'s standing objection is kept, narrowed to what it
actually establishes. Its claim is that a project-wide footage figure is
"traceable to nothing," and that is true of a project-wide figure
multiplied out of `FEET_PER_DEVICE = 30.0`. It is not true of a
per-circuit length, which traces to a named circuit, its device count,
and a stated rule — the three things step 6 requires. **No project-wide
footage total is printed as a primary figure**; footage exists as
per-circuit quantities that roll up, the same way device counts do.

This is the widest blast radius in the proposal — new `ft` items reach
`resolved_lines`, the takeoff table, both pricing grids, the schedule's
stage hours, and `merge.py` — which is why it sits in Phase 3 behind the
pricing floor and the schedule ingest, not in front of them.

### Decision 3 — Non-material costs are engine scope, below an unmoved ceiling

**Decided.** Step 8 is *add non-material costs, **then** stop at total
direct cost*. The stop is the invariant; the addition is the instruction.
Sales tax, lifts, dumpster, permit, small tools, supports and hangers,
testing and as-builts, and project-management hours are all costs of
performing the work, and none is the spread between cost and bid. They go
in. ROADMAP invariant 13 is untouched — no agent proposes markup,
overhead, profit or bond, and `RomTotals.direct_cost` remains the
engine's ceiling.

Sales tax was the uncomfortable one and the discomfort does not survive
the test invariant 13 actually applies: *is this a judgment the
contractor is legally bound by?* A jurisdiction's material tax rate is a
fact to be looked up. The markup over it is the judgment. Tax is on the
cost side of that line.

Rate values are **firm settings**, in `schedule/defaults.py`'s existing
shape — the firm's seeded tables, "the default" until a firm edits one,
exactly as the labor rates and crew tables already are. That gives each
one a source and an age for free, which every price in this product
already owes.

Each cost class carries a disclosed basis from the closed nine, and a
class with no firm setting behind it says so rather than defaulting
silently. Two that need naming now:

- **PM hours are labor, not a cost class.** 160 hours belongs in the
  hours model and the manpower chart, resolved through `resolve_labor`,
  not bolted on as a dollar figure — otherwise the schedule screen and
  the ROM disagree about how long the job takes.
- **Sales tax is computed on resolved material, not stored.** It must
  come off `resolved_lines()` like every other money figure, or a
  supplier quote applied later leaves the tax stale.

### Everything else

Decided and stated as an assumption as it arises, per the task's own
standing instruction.

## 9. Not proposed

- No markup, overhead, profit, bond or tax **rate** proposal. Phase 5
  concerns cost classes, never the spread between cost and bid.
- No tuning to the reference. No constant fitted to make $741,330 appear.
- No fifth review label, and no new basis key except as decision 1 may
  require.
- No change to approval: nothing counted without a person.
- No percentage confidence, and no model name or processing internal
  reaching the interface.
- No change to Counting's nature. It stays deterministic geometry,
  tested against asserted counts.
