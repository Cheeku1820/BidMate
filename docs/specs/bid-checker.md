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

| Job | Bid | Checker verdict | Midpoint gap | Proven-only gap |
|---|---|---|---|---|
| Pulte Sagebriar Clubhouse (new build, 18,530 sf) | $827,991 | Light | +8.9% | +3.1% |
| TSC Nutrition & Technology (renovation, multi-prime, 12,000 sf) | $835,530 | Not ready (passed bid date, bond blank); number Light | +8.7% | — |

Both checks recomputed the workbook totals to the cent. Both tests produced fixes to the instructions, and those fixes are in the agent file now:
- the midpoint is now built from central estimates, not the halfway point, which had leaned every result toward Light;
- a checklist is now mandatory;
- vertical runs and control wiring are now checked as separate lines;
- some categories can now be graded down for misses that carry no dollar value;
- a table now says which category each kind of finding belongs to.

Both jobs are being rechecked on the updated instructions.

## Not built yet

- The "Check my bid" button and its result view on the estimate screen.
- Running the checker on the server after each bid, and storing its report beside the estimate.
- Enforcing the blind phase in code: the checker's first step gets the documents only, and the bid is handed over only after the spot-check is saved.
