# Detections on the drawing

**Design spec — 30 November 2026**

How counted items render on the blueprint canvas. Replaces the one-marker-per-cluster
treatment in `src/components/BlueprintCanvas.jsx` with one mark per *placement*,
filled in a device-system hue and ringed in the review-status hue.

---

## 1. Intent

Two complaints, both from looking at the workspace next to a competitor's marketing
slide:

- **You cannot see where anything is.** An item is a cluster — forty-seven
  receptacles are one row in the table and one marker on the page, drawn at the
  cluster's centroid. The centroid of a receptacle run that wraps a corridor is a
  circle sitting in the middle of a room with no receptacles in it. The individual
  coordinates already exist in the data (`Item.placements`, `models.py:414`) and are
  drawn today only as thin hollow rings, only for the selected item
  (`BlueprintCanvas.jsx:306`).
- **The page reads sparse and clinical.** Eight to twenty markers on a sheet that
  holds hundreds of devices looks like the engine found almost nothing. Silence
  reads as completeness — the same failure mode `BUILD-STAGES.md` names for
  per-sheet coverage, here in visual form.

The fix is the same fix for both: draw every placement, and give the page enough
colour that a populated sheet looks populated.

## 2. Goals

- Every counted placement is visible on the page, at its own coordinate.
- A full sheet looks full. Density, not decoration, is what carries that.
- Device family is readable from the drawing without opening an item.
- Review status stays readable — on a colour screen, in grayscale, and with a
  colour-vision difference.
- No change to what is counted, totalled, or approved. This is a rendering change.

## 3. Non-goals

- Changing `Item`, `placements`, or any API shape. Nothing server-side moves.
- Measured runs (`item.path`). Polylines keep exactly the treatment they have.
- Sorting the takeoff table by device family, or any filter outside the canvas.
- A per-firm or per-project colour scheme. One palette, shipped.

## 4. Anti-goals

Things that would make this a failure even if it looked right:

- **A reviewer stops noticing red.** If the page gets colourful enough that
  *Missing information* blends into the field, this change has cost more than it
  bought. The whole status vocabulary exists to make that item impossible to miss.
- **Green appearing on unapproved work.** `CLAUDE.md` reserves green for
  estimator-approved content, full stop. A device-family palette that includes a
  green would break it the first time a lighting fixture rendered.
- **A marker that no longer sits on its symbol.** Position accuracy is the thing
  trust rests on; drawing more marks multiplies any error by the placement count.

## 5. Constraints this change runs into

| Rule (`CLAUDE.md`) | Effect here |
|---|---|
| Marker rendering keeps three channels independent: glyph = type, ring = status, badge = warning | Survives. Fill hue and glyph both carry type; ring carries status; badge carries warning. Each channel still carries exactly one thing. What changes is which one is loudest. |
| Status is never colour alone — hue + icon + text | **Requires new work.** Today a marker's status is hue plus a warning badge, with the text label in the tooltip and the panel. Demoting status to a thin ring makes hue thinner still, so status gains a redundant stroke treatment (§6.3). |
| Green only on estimator-approved content | The device palette excludes green, amber and red families entirely (§6.1). |
| Layer toggles filter what's drawn, never what's counted | Unchanged. Toggles continue to hide marks only. |
| `--slate` / `--plum` are spoken for | Note status and the ROM's counted/assumed axis own those pairs. The device palette gets its own `--sys-*` tokens rather than borrowing. |

## 6. Approaches

Four were drawn against the same mock sheet and compared side by side.

**Today — one marker per cluster.** Status reads instantly, position barely at all.
This is the thing being replaced.

**A — device hue fills the disc, status rings it.** Closest to the reference. The
page fills with colour and every device is visible. Cost: two colour systems share
one shape, and the status ring is the thinner of the two, so on a dense sheet status
becomes the channel a reviewer stops scanning.

**B — one hue, the review status, with density doing the work.** Four hues on the
drawing, same as today, every placement drawn. Status stays unmistakable; device
family is only available from the glyph and the item panel.

**C — status fills the disc, device family is a small saturated core.** As dense as
A, with status still the loudest thing on the page.

**A fifth was tried and dropped:** device hue on the dots, status as a soft hull
drawn around each cluster — the grey canopy shapes in the reference. It fails on real
plan geometry. A receptacle cluster spans offices, corridor and open area, so its
convex hull sprawls into bands across the whole sheet. Local sub-clustering was
considered and rejected: every distance threshold that groups a room's devices also
joins that room to the corridor outside it.

**Chosen: A**, by the estimator, against the recommendation above. C was recommended
for the reason in §4 — status is the channel the product's liability structure rests
on, and A is the option that weakens it. The objection is recorded here rather than
re-argued; §6.3 is the mitigation that makes A defensible, and it exists because of
this trade-off rather than as a general improvement.

### 6.1 The device palette

Hue is assigned **by `Item.system`, not by `Item.symbol`.** Two reasons:

- The usable hue space is small. Blue, green, amber and red are spoken for by status,
  and so are their near neighbours. What is left — violets, magentas, teals, cyans,
  indigos, a warm brown — supports roughly six distinguishable fills at the 0.3-ish
  opacity these are drawn at. The symbol vocabulary has eleven values
  (`Symbols.jsx:23–100`); the system vocabulary has six, plus the bucket an
  unrecognised value falls into.
- `system` is what an estimator thinks in. Within a system, the glyph already
  separates a switch from a receptacle once you are zoomed in enough to care.

New tokens in `styles.css`, named for the axis rather than the colour:

| System | Token | Hue | Fill |
|---|---|---|---|
| Lighting | `--sys-lighting` | indigo-violet | 0.30 |
| Power | `--sys-power` | teal | 0.30 |
| Low voltage | `--sys-lowvolt` | cyan | 0.30 |
| Distribution | `--sys-distribution` | magenta | 0.30 |
| Life safety | `--sys-lifesafety` | warm brown | 0.30 |
| Unknown / unrecognised | `--sys-unknown` | neutral grey | 0.22 |

`system` is a free-text `String(100)` on the model and the language path can emit a
value outside this set, so the map is a lookup with `--sys-unknown` as the fallback —
never a thrown error and never an invented hue.

**The device hue is not load-bearing.** It is a second, decorative carrier of
something the glyph and the item panel already state. Losing it to grayscale or to a
colour-vision difference loses nothing required. This is what keeps the change inside
the "never colour alone" rule, and it is the reason the palette is allowed to be
pretty.

### 6.2 Size

Not the device's true footprint. At 1/8" = 1'-0" on a 34" sheet, one sheet unit is
about three inches of building, so a real receptacle is roughly one unit across and a
panelboard eleven — the small devices would be invisible and the comparison would be
meaningless.

Instead a three-step ladder, by symbol kind, in paper units:

- **Large (r 14)** — `panel`, `disconnect`
- **Medium (r 9)** — `highbay`, `troffer`, `exit`, `unknown`
- **Small (r 6)** — `receptacle`, `switch`, `data`, `junction`, `generic`

It reads as scale without claiming to be scale. The ladder lives next to the glyph
vocabulary in `Symbols.jsx`, because both are keyed on the same value and splitting
them guarantees they drift.

### 6.3 Status, made redundant

Because A makes the status ring thin, status gains a stroke treatment so it survives
a grayscale print and does not depend on the ring's hue:

| Status | Ring |
|---|---|
| Ready to review | 1.6 solid |
| Needs attention | 2.6 solid, plus the `!` badge it already carries |
| Missing information | 2.2 dashed — the same dash the unverified measurement polylines use |
| Estimator approved | 2.2 solid, double ring (a second concentric stroke) |

The double ring for approved is new. It is the only one of the four with no existing
non-colour channel, and approved is the state whose colour a reviewer most needs to
trust.

### 6.4 Level of detail

Three tiers, and the thing that selects between them is **how many marks would land
in the viewport**, not the zoom factor on its own.

| Tier | When | What draws |
|---|---|---|
| Clustered | marks in viewport > budget | One mark per item at its centroid, in the system fill and status ring, with the placement count inside it |
| Individual | marks in viewport ≤ budget | Every placement at its own coordinate |
| Individual + glyph | as above, and zoom ≥ glyph threshold | The drafting glyph draws inside the disc |

Density rather than zoom matters because it makes the toggles load-bearing. An
estimator sitting at whole-sheet zoom who switches Lighting off drops below the budget
and gets individual marks *at the same zoom* — the filter buys the detail. Panning into
an empty corner does the same thing for free; panning into a dense warehouse bay
collapses it again.

The clustered mark is **not** today's marker. It keeps the system fill and the status
ring and carries the placement count, so a collapsed item reads as "60 high bays
here", not as "a high bay here". That was the original complaint and the collapsed
tier must not reintroduce it.

The budget and the glyph threshold are two named constants with their reasoning
beside them, in the same spirit as `confidence.py`'s base scores — set from the
design's own ordering, expected to move once a real bid set has been through them.

### 6.4.1 The system toggle row

The canvas layer toggles gain a second row: **Lighting, Power, Low voltage,
Distribution, Life safety, Unknown**. Same contract as the existing toggles —
`CLAUDE.md`'s rule that layer toggles filter what is drawn and never what is counted
holds unchanged, and drawer totals do not move when one is switched off.

Two details that follow from §6.4: a toggle's effect on the detail tier is immediate
and visible, and the tier indicator has to say which tier is active, or an estimator
cannot tell a filtered-away device from a collapsed one. Reuse the status filter
control's existing pattern rather than inventing a second kind of toggle.

### 6.5 Interaction

- **Clicking any placement selects its item.** The item is still the unit of
  selection, approval and undo. Nothing about the review model changes.
- **One tab stop per item, not per placement.** The first placement carries
  `tabIndex`, `role` and the `aria-label`; the rest are `aria-hidden` and
  pointer-only. A sheet must not become four thousand tab stops.
- **Selection highlights every placement of the item** — thicker ring plus a white
  outer halo on each, so "which forty-seven" is answerable at a glance. This replaces
  the hollow-ring block at `BlueprintCanvas.jsx:306`, which is deleted.
- **The warning badge draws once per item**, on the first placement, not on all of
  them. Forty-seven exclamation marks is noise, not a warning.
- **Remote selection** draws its dashed reviewer-colour ring on every placement, at a
  lighter weight than local selection. What a colleague is looking at is a cluster.
- **Hover** keeps the existing tooltip, anchored to the hovered placement.
- An item with no `placements` (the column is nullable) draws one mark at `x`/`y`.
  This is the normal case for companion allowance lines and for anything a re-run
  wrote without cluster coordinates.
- **Find-on-sheet dimming and the layer toggles stay per item**, applied to all of an
  item's marks together. An item is dim or it is not; its placements never disagree.
- **A small mark still needs a reachable target.** The pointer target is the drawn
  circle widened to an effective radius of 10 paper units by a transparent stroke
  with `pointer-events: stroke`, so a six-unit receptacle stays clickable without a
  second element per placement.

### 6.5.1 Overlap

Marks are translucent, so two placements that overlap render darker than one, and a
tight run of receptacles reads as a solid bar. That is partly honest — it is in fact
where the devices are dense — but it also shifts the apparent hue. Keep fills at a
single opacity per system and do not stack a halo under them; if a dense run still
reads as a different colour than an isolated device of the same system, lower the
fill opacity rather than adding a blend mode.

### 6.6 Performance

Today the canvas draws roughly eight to twenty `<g>` elements per sheet. This draws
one per placement — a 400-item sheet with ten placements each is four thousand.

- Each mark is **one `<circle>`** carrying both fill and stroke, not a `<g>` of two.
- Marks are **memoised per item**, so a status change on one item re-renders that
  item's marks and nothing else.
- Pan and zoom stay a CSS transform on the parent, as they are now, so neither
  re-renders anything.
- The LOD collapse in §6.4 is the ceiling: below the threshold the element count is
  one per item regardless of placement count.

If that is not enough on a real hospital set, the fallback is a `<canvas>` layer for
the bulk with SVG retained for the selected item and the hover target, plus a grid
spatial index for hit-testing. **That fallback is explicitly out of this slice** — it
should be built against a measured problem, not a predicted one.

## 7. What a builder decides

- The exact hex values behind the `--sys-*` tokens, subject to the §4 and §6.1
  constraints and a contrast check against both `--sheet` and a rendered tile.
- The starting values for the viewport mark budget and the glyph zoom threshold.
- Where the system toggle row sits in the canvas toolbar, which is already full.
- Whether the memoisation lands as `useMemo` per item or a small child component.
- Test shape, following the suite's existing conventions. At minimum: the palette
  contains none of the four status hues, an unrecognised `system` resolves to
  `--sys-unknown`, an item with null `placements` draws exactly one mark, and the tab
  stop count equals the item count rather than the placement count.

## 8. Calls made here rather than asked

Flagged so they can be overturned on reading:

- **Hue by `system`, not by `symbol`** (§6.1). The mock that was approved coloured at
  symbol level; the palette will not stretch that far without reaching into the status
  hues. Six system hues plus the glyph is the nearest honest version.
- **Size is a three-step ladder, not true footprint** (§6.2).
- **The approved double ring** (§6.3), which is new vocabulary — small, but it is a
  visual the product did not have before.
- **The detail tier keys on viewport mark count, not zoom** (§6.4). A plain zoom
  threshold is simpler, but it makes the toggles cosmetic; this makes them the way an
  estimator gets detail back on a dense sheet.
- **The clustered mark carries its placement count** (§6.4), so the collapsed tier
  does not reintroduce the problem this change exists to fix.

## 9. Documents to amend

- `CLAUDE.md` — the marker rendering rule gains the fill channel and the statement
  that the device hue is not load-bearing. The reasoning in §6 is recorded there the
  way the confidence-meter amendment was, so the trade-off is not rediscovered.
- `README.md` — the "What's in the drawing" section describes markers as symbols on
  white discs.
- `DESIGN.md` — the status and layer rules section.

## 10. Not built in this slice

- The `<canvas>` fallback (§6.6).
- Any legend on the canvas naming the system hues. The palette needs one; where it
  lives is a layout question on an already-full canvas toolbar. The system toggle row
  (§6.4.1) carries swatches and is a partial stand-in, not a legend.
- Device-family columns, sorting, or filtering anywhere but the canvas.
- Any change to measured runs.
- Clicking a clustered mark to expand just that item. It selects the item, same as
  any other mark; expanding one cluster inside a collapsed view is a second tier
  rule and was not worth the complexity in this slice.
