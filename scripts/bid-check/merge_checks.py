#!/usr/bin/env python3
"""Merge several independent bid checks into one range, verdict and scorecard.

The language work (deciding which findings across checks are the same
finding, and verifying Proven claims) is done by the bid-check-merger agent,
which writes merge-input.json. This script does only the arithmetic, so the
numbers come out the same every time for the same input.

Usage: merge_checks.py merge-input.json [merged-summary.json]

merge-input.json:
{
  "bid_total": 835530,
  "runs": ["check-1", "check-2", "check-3"],
  "test_run": true,
  "not_checked": {"check-2": [5]},            # categories a run did not check
  "blocking": [{"issue": "...", "category": 6, "found_by": ["check-1"], "verified": true}],
  "groups": [
    {"id": "G1", "title": "...", "category": 1,
     "kind": "proven" | "proven_scope_judgment_price" | "judgment",
     "no_dollar": false, "conflict": false,
     "not_checked_by": ["check-2"],          # checks that skipped this line
     "area": "lighting wiring and controls",  # work area, from the merger's list
     "family": "lighting-wiring",            # optional: groups on the same work
     "family_title": "...",
     "members": {"check-1": {"low": 0, "central": 0, "high": 0, "proven_low": 0,
                             "partial": false}, ...}}
  ]
}

Merge rules:
- Scope findings (proven, and proven scope with a judgment price) are a union:
  a finding any check made counts, priced at the median of the checks that made it.
- Judgment findings on a line every check looked at use the median across all
  checks, counting a check that looked and raised nothing as $0. One check's
  outlier price is damped; a price two of three checks agree on stands.
- A member marked "partial" found only part of the group: it counts toward
  "found by" but is left out of every price median, so a small piece does not
  drag down the whole finding's price.
- A check named in "not_checked_by" skipped that line: it casts no $0 vote.
- Low is the lowest low and high the highest high among the checks.
- Groups that share a "family" cover the same work, split differently by
  different checks (for example lighting circuit rework and 0-10V wire to the
  same fixtures). They are joined before pricing: each check's parts are added
  up, and the family is priced on those per-check totals. Taking a median of
  each part and then adding the medians would make the price depend on where
  each check drew the line. All groups in a family must share a category. The
  family is Proven only if every part is; Judgment only if every part is;
  otherwise it is Proven scope with a Judgment price, and its proven floor is
  the sum of the parts' proven amounts.
"""
import json
import statistics
import sys

TOL = 0.03
CATEGORIES = {
    1: "Documents and scope", 2: "Counts", 3: "Wire, conduit and routing",
    4: "Material prices", 5: "Labor", 6: "Bid-day terms", 7: "Markups and math",
    8: "Value engineering and alternates", 9: "Risk disclosure",
}


def median(values):
    return float(statistics.median(values)) if values else 0.0


FIELDS = ("low", "central", "high", "proven_low")


def part_amounts(kind, m):
    """One member's amounts, with the proven floor made explicit for each kind."""
    if kind == "proven":
        return {f: float(m["central"]) for f in FIELDS}
    out = {f: float(m.get(f, 0.0)) for f in ("low", "central", "high")}
    out["proven_low"] = float(m.get("proven_low", m["low"])) if kind == "proven_scope_judgment_price" else 0.0
    return out


def join_families(groups):
    """Join groups that share a family into one group per family, in input order."""
    families, order = {}, []
    for g in groups:
        key = g.get("family") or g["id"]
        if key not in families:
            families[key] = []
            order.append(key)
        families[key].append(g)
    joined = []
    for key in order:
        parts = families[key]
        if len(parts) == 1:
            joined.append(parts[0])
            continue
        cats = {p["category"] for p in parts}
        if len(cats) != 1:
            raise ValueError(f"family {key!r} spans categories {sorted(cats)}; a family must share one")
        kinds = {p["kind"] for p in parts}
        kind = kinds.pop() if len(kinds) == 1 else "proven_scope_judgment_price"
        members = {}
        for p in parts:
            for run, m in p["members"].items():
                a = part_amounts(p["kind"], m)
                tot = members.setdefault(run, {f: 0.0 for f in FIELDS} | {"_parts": 0, "_partial": 0})
                for f in FIELDS:
                    tot[f] += a[f]
                tot["_parts"] += 1
                tot["_partial"] += 1 if m.get("partial") else 0
        for m in members.values():
            # partial only if every part this check found was itself partial
            m["partial"] = m.pop("_partial") == m.pop("_parts")
        skipped = set.intersection(*[set(p.get("not_checked_by", [])) for p in parts])
        joined.append({
            "id": "+".join(p["id"] for p in parts),
            "title": parts[0].get("family_title") or "; ".join(p["title"] for p in parts),
            "category": cats.pop(), "kind": kind,
            "no_dollar": all(p.get("no_dollar") for p in parts),
            "conflict": any(p.get("conflict") for p in parts),
            "not_checked_by": sorted(skipped),
            "members": members,
            "parts": [p["id"] for p in parts],
        })
    return joined


def merge_group(g, runs, not_checked):
    members = g["members"]
    found_by = [r for r in runs if r in members]
    priced = [r for r in found_by if not members[r].get("partial")] or found_by
    skipped = set(g.get("not_checked_by", []))
    looked = [r for r in runs if g["category"] not in not_checked.get(r, []) and r not in skipped]
    kind = g["kind"]
    if kind == "proven":
        amt = median([members[r]["central"] for r in priced])
        low = central = high = amt
        proven = amt
    elif kind == "proven_scope_judgment_price":
        proven = median([members[r].get("proven_low", members[r]["low"]) for r in priced])
        central = median([members[r]["central"] for r in priced])
        low = proven
        high = max(members[r]["high"] for r in found_by)
    elif kind == "judgment":
        values = [members[r]["central"] if r in members else 0.0
                  for r in looked if r not in members or not members[r].get("partial")]
        central = median(values)
        lows = [members[r]["low"] for r in found_by] + ([0.0] if len(found_by) < len(looked) else [])
        highs = [members[r]["high"] for r in found_by] + ([0.0] if len(found_by) < len(looked) else [])
        low, high = min(lows), max(highs)
        proven = 0.0
    else:
        raise ValueError(f"{g['id']}: unknown kind {kind!r}")
    return {
        "id": g["id"], "title": g["title"], "category": g["category"], "kind": kind,
        "parts": g.get("parts", [g["id"]]),
        "no_dollar": bool(g.get("no_dollar")), "conflict": bool(g.get("conflict")),
        "found_by": len(found_by), "of": len(runs),
        "low": round(low), "central": round(central), "high": round(high), "proven": round(proven),
    }


def grade(cat, rows, blocking, bid, minor_threshold, not_checked_by_all):
    if not_checked_by_all:
        return "Not checked"
    in_cat = [r for r in rows if r["category"] == cat]
    proven_net = sum(r["proven"] for r in in_cat)
    judgment_mid = sum(r["central"] for r in in_cat if r["kind"] == "judgment")
    if abs(proven_net) >= 0.01 * bid or any(b["category"] == cat for b in blocking):
        return "Fails"
    if (abs(proven_net) >= 0.0025 * bid or abs(judgment_mid) >= 0.01 * bid
            or any(r["no_dollar"] and r["kind"] != "judgment" for r in in_cat)
            or any(r["kind"] != "judgment" and abs(r["proven"]) > minor_threshold for r in in_cat)):
        return "Needs work"
    return "Sound"


def main(path, out=None):
    data = json.load(open(path))
    bid = float(data["bid_total"])
    runs = data["runs"]
    not_checked = data.get("not_checked", {})
    rows = [merge_group(g, runs, not_checked) for g in join_families(data["groups"])]
    blocking = [b for b in data.get("blocking", []) if b.get("verified")]
    if data.get("test_run"):
        blocking = [b for b in blocking if not b.get("bid_date")]

    proven = sum(r["central"] for r in rows if r["kind"] == "proven") + \
        sum(r["proven"] for r in rows if r["kind"] == "proven_scope_judgment_price")
    low = bid + sum(r["low"] for r in rows)
    mid = bid + sum(r["central"] for r in rows)
    high = bid + sum(r["high"] for r in rows)
    gap, pgap = mid - bid, proven

    minor_threshold = max(500.0, 0.0005 * bid)
    scorecard = {}
    for cat, name in CATEGORIES.items():
        all_skipped = runs and all(cat in not_checked.get(r, []) for r in runs)
        scorecard[name] = {
            "grade": grade(cat, rows, blocking, bid, minor_threshold, all_skipped),
            "net_central": round(sum(r["central"] for r in rows if r["category"] == cat)),
        }

    fails = [n for n, s in scorecard.items() if s["grade"] == "Fails"]
    if gap > TOL * bid:
        direction = "Light"
    elif gap < -TOL * bid:
        direction = "Heavy"
    elif abs(pgap) <= TOL * bid and not fails:
        direction = "Accurate"
    else:
        fail_net = sum(scorecard[n]["net_central"] for n in fails) if fails else pgap
        direction = "Light" if fail_net > 0 else "Heavy"
    verdict = f"Not ready; the number is {direction}" if blocking else direction

    summary = {
        "verdict": verdict, "bid_total": round(bid), "checks_merged": len(runs),
        "low": round(low), "midpoint": round(mid), "high": round(high),
        "midpoint_gap": round(gap), "midpoint_gap_pct": round(100 * gap / bid, 2),
        "proven_only_gap": round(pgap), "proven_only_gap_pct": round(100 * pgap / bid, 2),
        "blocking": blocking, "scorecard": scorecard,
        "findings": sorted(rows, key=lambda r: -abs(r["central"])),
    }
    if out:
        json.dump(summary, open(out, "w"), indent=2)

    print(f"Verdict: {verdict}  ({len(runs)} checks merged)")
    print(f"Bid ${bid:,.0f}  range ${low:,.0f} / ${mid:,.0f} / ${high:,.0f}")
    print(f"Midpoint gap ${gap:+,.0f} ({100*gap/bid:+.2f}%)  proven-only ${pgap:+,.0f} ({100*pgap/bid:+.2f}%)")
    for name, s in scorecard.items():
        print(f"  {name}: {s['grade']} ({s['net_central']:+,})")
    print("Findings (central, found by):")
    for r in summary["findings"]:
        print(f"  {r['id']} {r['title'][:70]:70} {r['central']:+9,}  {r['found_by']} of {r['of']}  {r['kind']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
