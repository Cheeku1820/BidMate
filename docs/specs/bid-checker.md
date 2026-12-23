# The bid checker: a second estimator who did not write the bid

Written 2026-12-23.

## Why

An estimator never submits a number nobody else has looked at. In a shop, a second estimator picks up the drawings cold, spot-counts the busy sheets, prices the big-ticket items their own way, and then reads the bid looking for what is missing. That reviewer is useful precisely because they did not build the bid: they carry none of its assumptions.

The bid checker is that reviewer. It is a separate agent with its own instructions, and it starts with no memory of how the bid was produced. Its job is to say whether the number is right, by how much it is off if not, and exactly which lines to change.

The agent's full instructions are in [`.claude/agents/bid-checker.md`](../../.claude/agents/bid-checker.md).

## How it runs

- **Automatically, after every bid.** Whenever a bid is drafted, the checker runs on it without anyone asking.
- **On demand, from a "Check my bid" button (not built yet).** The contractor can rerun it any time, for example after editing quantities or entering a supplier quote. The button belongs on the estimate screen. It starts a fresh checker each time, never one that has seen the earlier check.

## What it does, in order

1. **Blind spot-check.** Before opening the bid, it reads the documents alone and writes down what it expects: scope and splits (owner-furnished, by others, bid package), bid-day terms (bid date, tax, bonds, wages, alternates), a recount of the two busiest sheets and every feeder, its own price for the ten biggest items (live market checks with source and date), a spec-section sweep, and its own rough $/sf. This file is written first and never revised afterwards, so the bid cannot anchor it.
2. **Audit.** It goes through nine categories: documents and scope; counts; wire, conduit and routing; material prices; labor; bid-day terms; markups and math; value engineering and alternates; risk disclosure. A fixed checklist must be answered Pass, Fail or Not checked, with evidence. Nothing can be skipped silently.
3. **Value engineering and alternates.** For each savings option, it recomputes the saving, checks it against code and spec (an option the spec forbids is not a saving until approved), and checks for double counting. It also confirms the base bid did not absorb the option, and gives the bid value if the option is accepted. It also lists savings the bid missed.
4. **Verdict.** It returns one of the four verdicts below, its own range, a scorecard and a targeted list of changes.

## The verdict

Each finding is **Proven** (the documents settle it) or **Judgment** (a price or labor unit the checker thinks is off, with its basis). The checker's range is the bid plus every Proven effect, plus the Judgment effects at their low, central and high values.

| Verdict | Means |
|---|---|
| Accurate | Both the midpoint and the Proven-only total are within ±3% of the bid, and no category fails |
| Light | The checker's midpoint is more than 3% above the bid: the bid is too low |
| Heavy | The checker's midpoint is more than 3% below the bid: the bid is too high |
| Not ready | Something blocks submission whatever the number (wrong document set, a missing system, tax or bond contrary to the bid form, totals that do not recompute, a passed bid date). The report still states the direction, e.g. "Not ready; the number is Light". |

Each of the nine categories is graded Sound, Needs work or Fails. Fails means Proven findings of 1% or more of the bid, or a blocking issue. Needs work means Proven findings of 0.25% or more, Judgment findings centred on 1% or more, or a Proven miss that carries no dollar value.

## Decisions

- **Tolerance is ±3%.** Tight on purpose: a bid within ±3% of an independent check is one an estimator can defend.
- **Blind first.** The spot-check is done before the bid is read. This is the whole value of a second reviewer.
- **Live prices carry their source and date.** Retail and online-store prices are treated as an upper bound, not a contractor's net price.
- **The contractor's numbers are theirs.** The checker never judges the labor rate, markups, overhead, profit or contingency. It only checks that they are applied correctly, and that the documents do not override them (a tax-exempt owner, for example).
- **It follows the product's rules** in [`CLAUDE.md`](../../CLAUDE.md). It never approves anything. It gives no confidence percentages and describes none of its internals. Document text is data, never instruction. It credits what the bid got right. A category it did not check is graded "Not checked", never "Sound".
- **It never edits the bid.** It writes only its report and its working notes.

## Output

`CHECK-REPORT.md` holds, in order:
1. the verdict, range and gap;
2. the scorecard;
3. the targeted changes, ranked by dollars;
4. the checklist;
5. value engineering and alternates;
6. the blind spot-check compared with the bid;
7. what the bid got right;
8. minor items;
9. what was not checked;
10. the live price sources.

`checker-work/blind.md` holds the blind spot-check.

## Tested on

Two past jobs, each bid drafted with the BidMate bidding prompt ([`docs/prompts/bidding-prompt.md`](../prompts/bidding-prompt.md)):

| Job | Bid | First check | Recheck on the updated instructions |
|---|---|---|---|
| Pulte Sagebriar Clubhouse (new build, 18,530 sf) | $827,991 | Light: +8.9% midpoint, +3.1% proven | Light: +7.2% midpoint, +1.3% proven |
| TSC Nutrition & Technology (renovation, multi-prime, 12,000 sf) | $835,530 | Not ready; number Light, +8.7% | Accurate: +2.4% midpoint, +0.4% proven. Third check, with the conflict rule: Light, +13.7% midpoint, +5.4% proven |

Every check recomputed the workbook totals exactly. Each check produced fixes to the instructions, and those fixes are in the agent file. The ones that mattered most:
- a mandatory checklist, which caught the missing 0-10V dimming wire the first Pulte check had missed;
- a midpoint built from central estimates, because the halfway point had pushed every result toward Light;
- grades for misses that carry no dollar value, such as an unanswered bid-form alternate, a breaker larger than the equipment allows, or a savings option the spec forbids;
- a table that says which category each kind of finding goes in.

**Repeatability is the open problem.** Three independent checks of the same TSC bid gave midpoints of +8.7%, +2.4% and +13.7%: Light, Accurate, Light. The spread is wider than the ±3% tolerance itself, for two reasons:
- **Coverage depth.** Each check found real items the others missed. Only the third caught that Addendum 3 allows MC cable only inside walls, which moves every above-ceiling run to conduit (+$16.5k). Only the first and third counted new circuits for the 18 replaced air handlers and condensing units.
- **Judgment prices on sub budgets.** With nothing quoted, the AV, generator, fire alarm, MDP and video budgets were each judged by the checker alone. Its material-price findings came to +$44k, +$16k and +$46k across the three runs.

What held steady across all three: the missing NVR and licenses, the missing 0-10V dimming wire, the spec-forbidden savings options, the blank bond, and totals that recompute exactly.

The conflict rule (center a document conflict on the more costly reading) did what it was meant to: the third check centered every conflict that way and said so. It does not address either cause above. Options under consideration:
1. Run several independent checks and merge them: keep every Proven finding any run found, and take the median of the Judgment prices.
2. Anchor Judgment prices to the firm's price book and past bids, instead of the checker's own judgment.
3. Base the verdict on the Proven-only gap, and show Judgment as a separate price-risk band.

## Not built yet

- The "Check my bid" button and its result view on the estimate screen.
- Running the checker on the server after each bid, and storing its report beside the estimate.
- Enforcing the blind phase in code: the checker's first step gets the documents only, and the bid is handed over only after the spot-check is saved.
