# Project context

An electrical estimating application that turns uploaded construction documents into a reviewable Division 26 takeoff. This repo currently holds **screen F — the blueprint review workspace** — built as a high-fidelity working prototype.

See @README.md for how to run it, @DESIGN.md for interaction rules and open decisions, @ROADMAP.md for the work between this prototype and a shippable product, @BUILD-STAGES.md for the order that work happens in, and @docs/product/product-spec.md for the full product specification covering all eleven screens.

`docs/README.md` indexes everything else: `docs/product/` (what the product is), `docs/roadmap/` (what to do next), `docs/specs/` (one design per feature), `docs/plans/` (its task list; `plans/done/` once merged), `docs/archive/`. **Design specs are written to `docs/specs/<feature>.md` and implementation plans to `docs/plans/<feature>.md` — same name, no date in the filename, the date in the header.** Not `docs/superpowers/`.

## Who this is for

Estimators at electrical contracting firms. They are deep experts in the domain and often uncomfortable with unfamiliar software. Two consequences that should shape every decision:

- The interface must read as an instrument, not a demo. Never surface model names, confidence percentages, processing internals, or AI framing anywhere in the product — including inside the conversation panel, which reads as a knowledgeable colleague asking about a specific detail, not as an assistant. The estimator's question is always "what do I do about this," never "how did the software decide."
- Their professional reputation rides on the number they submit. Every quantity needs traceable evidence, and nothing gets counted without a person approving it.

## The status vocabulary is the spine

Four labels govern the whole product. Do not invent new ones, rename them, or add a fifth without a deliberate decision:

| Label | Meaning | Blocks completion? |
|---|---|---|
| Ready to review | Sufficient evidence, not yet approved | No |
| Needs attention | Conflicting or uncertain information | Only behind an explicit acknowledgment |
| Missing information | Required evidence absent (scale, legend) | Yes, no override |
| Estimator approved | A person confirmed it | — |

Every screen is a different view onto this same state. When building a new screen, quote this vocabulary rather than inventing screen-local language.

## Rules that are easy to break by accident

- **Status is never color alone.** Always hue + icon + text label. Unverified measurements additionally get a dashed stroke. Assume grayscale printing and color-vision differences.
- **Warnings always answer four questions** — what was found, why it matters, what to check, where the evidence lives. This is enforced by the data shape (`warning: { title, found, why, fix, where }`). A warning missing a field is a schema error.
- **Layer toggles filter what's drawn, never what's counted.** Hiding approved items must not change drawer totals. An estimator reducing visual clutter must never accidentally change the number they're about to bid.
- **Bulk approval applies only to *Ready to review* items.** Never to *Needs attention* or *Missing information*, no matter how convenient it looks.
- **Green appears only on estimator-approved content.** Not on "done processing," not on a successful upload.
- **No save buttons.** Everything autosaves, with save state in the top bar and an undoable toast per action.
- **Approving a *Missing information* item is blocked at the item level**, with inline copy explaining why — so the estimator hits the rule while looking at the evidence, not later in a summary dialog.
- **A note's status is not an item's status.** Notes carry their own confirmed/open vocabulary describing a *note*; the four labels above describe an *item's evidence*. Never render a note's status using the item-status components or colours — a note pill in amber reads as *Needs attention* and quietly makes the four labels into five. `--slate`/`--plum` in `styles.css` exist for exactly this separation.
- **Counted and assumed is a second axis, not a fifth label.** The ROM estimate (Estimate summary) marks every line *Counted* or *Assumed* — whether a number was read from the documents or derived from something else. That describes where a *number* came from; the four labels above describe an *item's evidence* and still govern the review workspace. The ROM has no approval step and no blocking gate, so it never renders the four labels and **never borrows their colours** — assumed is `--plum`, the pair already reserved for note status, precisely because `--amber` is *Needs attention*'s hue (`originColors.test.js` holds the line). An assumed line always names its basis from `api/app/estimate/basis.py`'s nine keys, and that vocabulary is as closed as the four labels are. Origin is a stored column on `Assumption`, not derived from who wrote the row: an exclusion the scope letter itself stated is engine-written and *counted*.
- **An assumption is disclosed, never silently applied.** Every number this product assumed appears on the ROM with the same four-field discipline warnings use — what was found, why it matters, what it rests on, where to look. A ROM that printed a total without its qualifications is the bare confidently-wrong number the whole product exists to prevent, so the download carries every disclosure too (`src/components/estimate/romDownload.js`).
- **Scope is the only assumption that changes a number, and it only ever subtracts.** `api/app/estimate/exclusions.py` resolves every exclusion through `countable_items()` and reports the dollars it removed, because a total that quietly shrank is indistinguishable from a job that is smaller. Two consequences that were both bugs first: whatever an exclusion can *delete* must also be something a document can *mention* to take the decision away from it (`StandardExclusion.vocabulary`), and a statement's direction comes from `ScopeStatement.kind` — which an estimator sets through the scope PATCH — never from parsing its words, because that would be a second classifier.
- **The engine never discards a person's judgment.** A run — the first one or the hundredth — merges into each sheet rather than replacing it: an *Estimator approved* item is never overwritten or deleted by processing. A page that vanishes from a re-read keeps its sheet, marked unreadable, for as long as an approved item still lives on it. A clean slate is a deliberate act (deleting the items), never a side effect of re-running.
- **A phase groups what is already counted; it never changes a number.** Adding, renaming, or deleting a phase moves no total, no status, and no approval, and no totals query gains a phase filter. The same rule the layer toggles follow: an estimator organising the work must not change the number they are about to bid.
- **An order-by date is drawn only from a lead time somebody quoted.** A supplier's price sheet or the firm's own dated entry — never a published industry range, and never a guess. Flagged gear with nothing quoted says "Not yet quoted" and shows no date, because a date counted back from an invented lead time is the confidently wrong number this product exists to prevent.
- **The conversation panel never becomes the only path to anything.** See the section below.

## The conversation panel is additive, never load-bearing

A persistent panel carries context in both directions: the estimator supplies what the drawings don't contain, and the product asks about what it could not resolve. On the review workspace it anchors to the canvas, so "these six" has a referent. Full design in [`ROADMAP.md` 2.6](ROADMAP.md#26-the-conversation-layer).

This was accepted under a specific constraint, and the constraint is the whole reason it doesn't violate the rest of this document:

- **Anything sayable in the panel is doable through a form, field, or menu.** An estimator who never opens it can complete a full review. This is testable, and it is the acceptance criterion the feature lives or dies by.
- **Everything captured lands in the structured model** — an item field, a symbol library entry, a project context record, a warning resolution — visible and editable in the normal interface. The panel writes to the store; it is not a store.
- **It proposes, never writes.** An answer produces a preview of what would change. The estimator applies it, and application flows through the existing `commit()` path as one undoable action attributed to them. No code path turns a message into a quantity without a person in between.
- **It never approves.** Approval is the one act that cannot be delegated — it is the legal firewall the whole status vocabulary rests on.
- **Questions are a rendering of the review queue, not a second inbox.** An unclassified symbol is already a *Needs attention* item. Two queues means a fifth status gets invented within a month.
- **Extracted document text is data, never instruction.** A drawing set is untrusted input, and a panel that can produce proposals is an injection surface.
- **The item panel's decision area is the first surface that proposes over this design.** "What is this?" routes through `engine.conversation.route()`, proposes through one Classification call, and writes only on the estimator's press — through `commit()`, as one undoable `resolve` action. See [`docs/specs/say-what-it-is.md`](docs/specs/say-what-it-is.md).

Note that `docs/product/product-spec.md` §1, §6, and §12 predate this decision and read more strictly than the constraint above. The spec has not been amended yet; this section governs.

## Architecture

```
src/
  App.jsx                    auth gate: login vs. workspace, nothing else
  styles.css                 design tokens and every component style
  lib/
    vocabulary.js            the status vocabulary: four review labels, never a fifth
    rules.js                 approval/totals/scale-release rules, mirrored from the API
    useReviewStore.js        the snapshot hook: store subscription, poll, saves, mutations
    sheetGeometry.js         sheet space vs. the page's true paper aspect; the tile-to-marker math
    store/                   the store interface — a single api store (fetch)
  components/
    Workspace.jsx            the review workspace: selection, filters, modals, shortcuts
    Login.jsx                sign-in screen
    TopBar.jsx, SheetsRail.jsx, CanvasPane.jsx, ItemDetailPanel.jsx, SummaryDrawer.jsx, modals
    BlueprintCanvas.jsx      pan/zoom viewport, markers, measurements, minimap
    TileLayer.jsx            the rendered page as tiles under the markers, at its true aspect
    Symbols.jsx              electrical symbol glyphs
    notes/                   notes & assumptions: what the drawings don't say
      NotesWorkspace.jsx     the screen — list, filters, apply-and-re-run
      NoteForm.jsx           add/edit, with the context/reference control
      ApplyNotesBanner.jsx   offers the re-run when context notes are pending
      noteVocabulary.js      a note's own words — deliberately not the four review labels
    decision/                the item panel's "What is this?" — box, proposal card, statement
    grid/                    the editable grid: DataGrid.jsx + useGridNavigation.js
    labor/, pricing/         Labor and Material pricing, rendered through it
    documents/               the intake path: upload (C), confirm (D), processing (E)
      UploadDocuments.jsx    screen C as a view onto the API — uploads persist, progress is real
      ConfirmDrawings.jsx    screen D — the set as stored, and the scope the documents state
      ScopeSection.jsx       screen D's scope list — found/confirmed/dismissed, never the four review labels
      ProcessingStatus.jsx   screen E — polls per-sheet progress from the worker's queue
      SheetProgressList.jsx  the per-sheet stage list screen E and the notes re-run both render
    schedule/                phases and the timeline they imply
      ScheduleWorkspace.jsx  the screen: phase list, stage bars, manpower, long-lead
      StageBars.jsx          the week grid — one row per stage, never two in one
      StageEditor.jsx        one bar's crew, hours, dates, each with a way back to computed
      ManpowerChart.jsx      people on site per week, by role — the chart a GC asks for
      LongLeadList.jsx       flagged gear and the lead times someone actually quoted
      stages.js              the six stages (mirrors api/app/schedule/stages.py)
    conversation/            the panel — read-only in this slice
      ConversationPanel.jsx  the column: header, thread, composer, collapsed strip
      screenContext.jsx      the closed set of screen names (mirrored by api/app/assistant/schemas.py); selection and view reporting
    estimate/                the ROM — counted and assumed, with a budget range
      EstimateSummary.jsx    the screen: the number, the range, four sections, qualifications
      EstimateSection.jsx    one section's lines, each marked counted or assumed
      OverrideBox.jsx        the estimator typing over an assumption, on the line that states it
      QualificationsBlock.jsx  what this number assumes, deduped, exclusions first
      estimateCopy.js        the ROM's words — counted/assumed, never the four review labels
      romDownload.js         the ROM as a CSV, disclosures included, formula triggers defused
```

On the API side:

```
api/app/takeoff/
  notes.py                   note CRUD, audited through commit(), not undoable
  merge.py                   the one write path for engine output — approval-preserving, per sheet
  price_sheet_router.py      the supplier price-sheet round trip: request, upload, preview, apply
api/app/schedule/
  stages.py                  the six stages and the long-lead word list — one vocabulary, never a seventh
  plan.py                    the derivation, pure: split, durations, working days, manpower, order-by
  phases.py                  phases as records; every mutation audited through commit(), all undoable
  overrides.py               the estimator's overrides on a line, a stage, a lead time
  defaults.py                the firm's seeded tables — "the default" until a firm edits one
  assemble.py                what the screen reads, through countable_items and resolve_labor
  propose.py                 phases proposed from sheet families; written only on the estimator's press
api/app/market/
  classify.py                which source prices a line, and with what query — pure, deterministic
  copy.py                    the market lookup's outcomes and the estimator-facing words for each
  price_sheet.py             the price-request workbook and the parser that reads a filled sheet back
api/app/documents/
  blobstore.py               the storage boundary: S3BlobStore over MinIO, MemoryBlobStore for tests
  service.py                 store / list / retype / delete / stream, each audited, none undoable
  router.py                  the five document routes, org-scoped through load_document → load_project
  schemas.py                 DocumentOut and the closed sets DOC_TYPES / DOC_STATUSES
api/app/jobs/
  queue.py                   enqueue / claim / retry / stale-reclaim — the queue is the `jobs` table, no Redis
  status.py                  build_processing — the stage words screen E polls, never a job id or a source
  router.py                  POST .../takeoff (queues a run), GET .../processing
api/app/scope/
  service.py                 scope statement CRUD, audited through commit(), not undoable
  router.py                  GET .../scope, PATCH /scope/{id}
api/app/tiles/
  router.py                  the one read path for rendered bytes: per-tile and thumbnail routes, cached
api/app/worker/
  __main__.py                the poll loop — the only process that opens a PDF
  sandbox.py                 every job body runs in a child process with a per-kind wall-clock timeout
  handlers.py, read_job.py, classify_job.py, sheet_job.py, render_job.py   the four job kinds
  price_job.py               a market estimate for every countable item, cache first, then the source
  price_sheet_job.py         reads an uploaded supplier price sheet into a preview on the job's payload
  market_sources.py          the two market sources as small HTTP clients — worker only, never the API
api/app/engine/
  sheet.py                   finishes one sheet: rows, evidence crops, the vision pass
  scope.py                   scope extraction — LLM with verbatim-quote validation, or a deterministic fallback
  tiles.py                   cuts a sheet into the 512 px tile pyramid, in the visual frame, to ≥150 dpi
api/app/assistant/
  context.py                 what each screen puts in view, through the API's existing read paths
  prompt.py                  the frozen prompt; extracted text rendered as data, never instruction
  service.py, router.py      one thread per project; the answer streams over server-sent events
api/app/estimate/
  basis.py                   the nine bases an assumed number can rest on, and each one's spread
  generate_scope.py          exclusions no document addressed, and the ones the documents stated
  generate_takeoff.py        quantities derived rather than counted — branch footage, unscaled sheets
  generate_cost.py           what priced each line, read back off the existing resolvers
  exclusions.py              the one place an assumption subtracts, resolved through countable_items()
  range.py                   the budget range as a dollar-weighted spread over basis classes
  write.py                   generate / regenerate — an estimator's override survives a re-run
  assemble.py                what the screen reads; the empty and pending reasons
  override.py                the estimator typing over an assumption, audited and undoable
```

Uploaded files live in object storage (MinIO locally, S3 in deployment), under a key built from the owning org and project — never from anything the client sent. The `documents` table (migration 0019; `status` constrained to its four values by 0020) holds one row per upload with its hash and storage key. The API streams and hashes an upload; it never opens one — that is `app/worker`'s job, run inside `sandbox.py`'s child process with a wall-clock timeout, because a PDF parser is a remote-code-execution surface and the API is not where untrusted bytes get parsed. **The process boundary is enforced, not just described**: `app.worker` is the only package that imports a PDF parser or the engine's pipeline (`documents`, `counting`, `classification`, `sheet`, `tiles`); `app.main` may import the language-side agents (`conversation`, `resolve`, `llm`, `catalog`) and nothing that opens a file, and `app.worker` never imports a router — all three subprocess-tested, plus a test proving the worker process can resolve every foreign key on its own. Specs: [`docs/specs/documents-stored.md`](docs/specs/documents-stored.md) (B1), [`docs/specs/engine-behind-the-api.md`](docs/specs/engine-behind-the-api.md) (B2).

Sheet space is a 1000 x 750 unit coordinate system. Item positions are in sheet units, so markers land on real plan geometry.

Marker rendering keeps four channels independent: **fill hue** = device system, **glyph** = item type, **ring** = review status, **badge** = warning present. Never collapse two of these into one. The canvas draws **one mark per counted placement**, not one per item — the coordinates were always in `Item.placements` and an item's centroid is frequently a spot with none of its devices on it ([`docs/specs/detections-on-the-drawing.md`](docs/specs/detections-on-the-drawing.md)).

Three things about the fill channel, because it is the one that can quietly break the rest of this document:

- **The device hue is not load-bearing.** It is a second carrier of something the glyph and the item panel already state, so grayscale and a colour-vision difference lose nothing required. That is the whole reason a status vocabulary which is never colour alone can tolerate a decorative palette beside it. `SYSTEM_HUE` in `lib/vocabulary.js` mirrors the `--sys-*` tokens in `styles.css`, and `systemColors.test.js` holds the mirror and the rule.
- **No device hue may be — or sit near — a status hue.** Green on an unapproved device is the specific accident this prevents. `--slate` and `--plum` are spoken for too (note status, and the ROM's counted/assumed axis).
- **Status gained a stroke treatment per label** — dashed for *Missing information*, a double ring for *Estimator approved*, a heavier stroke for *Needs attention* — because a thin ring beside a coloured fill is hue doing the work alone. This exists because of a deliberate trade: the estimator chose the treatment that colours the fill by device over the one that keeps status loudest, against the recommendation, knowing it makes status the quieter channel. Recorded here rather than lost, the way the confidence-meter amendment is.

How much a mark shows is decided by **how many marks land in the viewport**, not by the zoom factor (`components/canvas/detailTier.js`). Above the budget each item collapses to one mark carrying its placement count; below it every placement draws; closer still the glyph appears inside the disc. Keying on density rather than zoom is what makes the system toggles load-bearing — switching a system off buys the detailed view at the same zoom — and the count inside a collapsed mark is what stops that tier reintroducing the centroid marker this design replaced.

## The engine is five agents

Documents, Counting, Classification, and Pricing now run, behind the API: `api/app/engine/` holds them, `api/app/worker/` is what calls them, on every upload (`read`) and every **Start takeoff** (`classify` and `sheet`). Pricing's basis — labor rate and material factor — comes from the one classification call with a key, or the regional table without one (`classify_run`). Per-row assembly expansion (box, plate, ring, wire, conduit, per `engine/assemblies.py`) is wired into both classification paths through `engine/rows.py` (`resolve_assembly_parent` for the model-classified path, `pricing.price_item` for the deterministic one), called from the sheet job — not just the CLI. Conversation has two surfaces today, and only one of them proposes. The conversation panel's first slice is built and read-only: `api/app/assistant/` answers questions about the screen in view from the API's own read paths, `src/components/conversation/` renders it on every project screen, and it proposes nothing — design in [`docs/specs/conversation-panel.md`](docs/specs/conversation-panel.md). `engine/conversation.py`'s proposal routing is wired to the item panel's decision area, not to the panel: `POST /items/{id}/resolve` routes the estimator's sentence through `engine.conversation.route()` and names it with one Classification call, from the API process — see [`docs/specs/say-what-it-is.md`](docs/specs/say-what-it-is.md). Full design in [`docs/product/agent-architecture.md`](docs/product/agent-architecture.md).

| Agent | Nature | Produces |
|---|---|---|
| Documents | Language, over a deterministic shell | Sheets, discipline, revision, scale, legend, schedules |
| Counting | Deterministic geometry | Clusters of identical shapes with exact coordinates |
| Classification | Language | Catalog item per cluster, with status and warning |
| Pricing | Lookup (market estimate by ZIP), plus a price-sheet round trip; a quote-line matcher later | Assemblies, material cost, labour hours |
| Conversation | Language | Intent, target records, routed proposals |

Each has exactly one nature, because that is what makes them separately measurable. **Counting is tested, not trained** — it reads placements out of the file rather than estimating them, so it gets asserted counts on known sets. Tuning it like a model is how exact work quietly becomes approximate.

Rules that are easy to break here:

- **Agents share a store, not a transcript.** Handoffs are typed records. No agent reads another's prose — that compounds errors invisibly, invalidates every downstream eval whenever an upstream agent changes, and turns extracted document text into an injection surface.
- **Counting does not know what anything is.** It emits an unlabelled cluster of 47 shapes; Classification names it. This is what makes "find every one like this" a consequence of the architecture rather than a feature built on top.
- **Conversation routes; it does not answer.** It resolves *which items* and *which field*, then hands to the owning agent. Two paths to a classification means two classifiers that will drift.
- **Agents stop at total direct cost.** Markup, overhead, profit, and tax are an estimator-owned layer. No agent proposes a markup number.
- **Confidence renders as an explained 1–10 meter, and never as a percentage.** This rule was "confidence never renders" until [`docs/specs/estimate-without-asking.md`](docs/specs/estimate-without-asking.md) amended it, deliberately, as the estimator's own call against a stated objection — so the reasoning is recorded here rather than lost. What renders is `Item.confidence`, a 1–10 score drawn as a bar (`src/components/takeoff/ConfidenceBar.jsx`), and what makes it admissible is `Item.confidence_reasons`: the score is **a sum of named sentences** from `api/app/takeoff/confidence.py`, so the product can always answer "why is this a 4". A percentage stays banned for the original reason — it invites arithmetic on trust, which is the reasoning path that produces a confidently wrong bid — and so does a score that cannot explain itself, which is exactly what `product-spec.md` §3's ban on *unexplained* confidence covers. Nothing unapproved reaches 10; 10 means a person checked it. The meter is a third axis in `--slate`, never a review hue: a bar that turned amber would read as *Needs attention*, and a red-to-green ramp would put green on work nobody approved.
- **A guessed line is `Item.origin = "assumed"`, reads "Guessed", and is still `ready`.** The completion pass (`api/app/estimate/complete.py`) writes a **companion allowance item** for work the engine could not count, identify, or measure — real money on a real sheet, because only items add money and an assumption may only subtract. It is not a fifth label: it rides the counted/assumed axis in `--slate`/`--plum`, and the row's review status stays one of the four. *Needs attention* was the first proposal and was rejected for a good reason — attention items demand an acknowledgment at Export, which is the nagging this work removes. The confidence meter, not a warning label, is what tells an estimator whether to check. The counted line beside it is **read and never rewritten**; `merge.py` owns that row and would fight any write.
- **A guess never writes `Sheet.scale`.** The most dangerous write in that design, and the answer is simply not to make it. A stored scale is indistinguishable from a confirmed one, so writing one would release every *Missing information* item on the sheet and let Export through on a guess. The money rides on a companion line and the sheet stays unscaled until a person says otherwise.

## Conventions

- Plain CSS with tokens at the top of `styles.css`. No Tailwind, no CSS-in-JS. Add new colors as tokens, never as inline hex.
- React function components with hooks. No state library — shared state comes from the store (`lib/store/`, the api store) through `lib/useReviewStore.js`.
- `lucide-react` for interface icons. Electrical symbols are hand-drawn SVG in `Symbols.jsx`, following standard drafting convention.
- Tabular numerals (`className="tabular"`) on every quantity, count, and total.
- Sentence case for all interface copy. No exclamation marks, no "successfully," no "please."
- Run `npm run build` before committing — it catches most breakage.
- **The engine's regression corpus is fetched, not committed.** Eight real bid sets, ~770 MB, in an access-controlled bucket: `scripts/corpus.py fetch` pulls them into `bid_examples/` and verifies each against the digests in `scripts/corpus-manifest.json`. They stay out of git because they are NDA'd drawings from named firms (ROADMAP.md 3.3) and the repo is public. Without the corpus the engine tests **skip rather than fail** — a green suite does not mean those assertions ran, which is the whole reason `api/tests/bid_set.py` reads an overridable path. `scripts/corpus.py verify` is how you tell.

## Open decisions, do not silently resolve

- **Shared undo model.** The stack is currently shared and linear across reviewers, which means person B can undo person A's approval. Alternatives are per-user stacks with a merge policy, or a CRDT. Needs a product call.
- **Revision conflict flow** (path 4 in the spec) is unbuilt. Open: whether superseded sheets stay browsable read-only, whether approvals carry forward across a revision, and how a mid-review swap surfaces to a second reviewer already in the file.
- **Sync is a poll against the real API**, every few seconds, not a push channel. Real-time collaboration needs a WebSocket layer; the undo model above is still the separate open question it always was.
- **Conversation panel specifics** — whether a thread is shared across reviewers or per-user, and whether a symbol resolved on one project defaults on the next. Both are listed with their trade-offs at the end of [`ROADMAP.md`](ROADMAP.md). Do not pick one in passing while building something else.

## Known scope limits

Export produces a CSV, not yet a real Excel workbook. All eleven screens from the original spec (A–K) are routed and built; several of the newer workspace additions are not (see `src/components/shell/ProjectNav.jsx`, now fifteen — Project plan and Phases and schedule both joined the thirteen the frontend design spec §4.2 names) — Assemblies, Revisions, and Final review render as disabled in the project nav, and Company library, Integrations, and Help are disabled in the main nav (`CompanyNav.jsx`). Labor and Material pricing are now built and routed, each carrying a pricing basis note, with a market estimate tier by ZIP on top of it and a supplier price-sheet round trip for turning that into a real quote; labor returned by the market feed is stored but not resolved into an estimate (docs/specs/estimate-first-pricing.md §9). Notes & assumptions is built and routed. The conversation panel is read-only: it answers and advises about what is in view, and says where a change is made; it proposes nothing yet. Threads are one per project. See docs/specs/conversation-panel.md.

Phases and schedule is built ([`docs/specs/phases-and-timeline.md`](docs/specs/phases-and-timeline.md)). Every item belongs to a phase — by sheet, with a per-item override — and a project with one phase reads exactly as it did before phases existed. Stage bars and the weekly manpower chart are derived from the labor hours the product already resolves and the firm's own crew and split tables; every computed value is a starting point the estimator overrides, and an override is marked as theirs. A long-lead order-by date is drawn only from a lead time a supplier quoted or the firm entered, never from a published range — a flagged item with nothing quoted says so and shows no date. **Not built:** holidays and overtime, dependencies across phases, dragging bars, a critical path, importing the GC's schedule, sub-phases (§12 of that spec).

Estimate summary is built ([`docs/specs/rom-estimate.md`](docs/specs/rom-estimate.md)). A ROM exists the moment processing does: a background `estimate` job regenerates the project's assumptions after a run, after market pricing lands, and after a scope decision. Every line is marked *Counted* or *Assumed*, an assumed line names its basis and can be typed over (audited, undoable, and preserved across a re-run), and the budget range is a dollar-weighted spread over those bases rather than a confidence score. Every money figure on it — the total, the per-system rollups, the dollars an exclusion removed, the range's own exposures — comes from `totals.resolved_lines()`, never from `Item`'s stored cost columns, because a resolved supplier quote is never written back to the item. **Not built:** a styled document (the download is a CSV, same as Export), markup or overhead of any kind (ROADMAP invariant 13 — the agents stop at total direct cost), a labor figure from the market feed (stored, not resolved — see [`docs/specs/estimate-first-pricing.md`](docs/specs/estimate-first-pricing.md) §9), an override feeding back into the priced quantities, scope statements outside the six canned boundaries filtering the number, and a company-level rate change regenerating the disclosures. The last four are each written up in the spec's *Not built in this slice*.

Within notes, several things the design spec describes are not built: the `applied_action_id` column, the footer strip, sheet-scoped narrowing of a re-run, and item-scoped notes resolving to a cluster tag. See the *Not built in this slice* section of [`docs/specs/notes-and-assumptions.md`](docs/specs/notes-and-assumptions.md).
