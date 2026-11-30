"""Precedence resolution for Labor and Material Pricing (Task 3 of the
labor-material-pricing plan). Pure functions, no database access, so the
resolution logic is testable without Postgres -- the same reasoning
ingest.py's own docstring gives for staying a pure mapper.

Nothing here is pre-computed and stored: both resolve functions run
fresh against whatever the caller already loaded, matching ROADMAP.md
invariant 1 (totals computed in exactly one place).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

# A company price older than this reads as Needs attention ("Stale
# price") rather than Ready to review -- a fixed constant for this plan,
# not a company setting (design doc's Known limitations).
STALE_PRICE_DAYS = 180

# A market estimate whose sellers disagree by more than half of the
# median reads Needs attention ("Wide price range"): a person looks
# before it stands. (high - low) / median, strictly greater.
WIDE_RANGE_RATIO = Decimal("0.5")

# The basis note for the engine's own catalog figure -- the last tier
# before nothing at all. `engine/catalog.py`'s own docstring is the
# honest description and this says the same thing in the estimator's
# words: a per-class figure, deliberately not a quote. It has no date
# because the figures are hand-set in the file rather than fetched, and
# a note that invented an "as of" would be claiming an age it does not
# have. What stands in for the age is the claim itself -- nobody quoted
# this -- which is the fact a reader needs.
CATALOG_BASIS_NOTE = "Standard figure for this class of item. Not a quoted price."


@dataclass
class MaterialResolution:
    unit_price: Decimal | None
    source_label: str | None  # "Project price" | "Allowance" | "Supplier quote" | "Company price" | "Market estimate" | "Regional baseline" | "Catalog estimate" | None
    status: str  # "ready" | "attention" | "missing" | "approved"
    basis_note: str = ""
    price_low: Decimal | None = None
    price_high: Decimal | None = None
    market_outcome: str | None = None


@dataclass
class LaborResolution:
    hours_per_unit: Decimal | None
    hours_source_label: str | None
    rate: Decimal | None
    rate_source_label: str | None
    adjusted_hours: Decimal | None
    labor_cost: Decimal | None
    status: str
    basis_note: str = ""


def _short_date(d) -> str:
    return f"{d:%b} {d.day}"


def _supplier_quote_basis_note(supplier_name, quote_date) -> str:
    """Format the basis note for a supplier quote.
    Both present -> 'Codale, Sep 18, 2026'
    Only name -> the name
    Only date -> 'Sep 18, 2026'
    Neither -> ''
    """
    if supplier_name and quote_date:
        return f"{supplier_name}, {quote_date:%b} {quote_date.day}, {quote_date.year}"
    elif supplier_name:
        return supplier_name
    elif quote_date:
        return f"{quote_date:%b} {quote_date.day}, {quote_date.year}"
    else:
        return ""


def resolve_material_price(item, project, override, company_price, market=None) -> MaterialResolution:
    """`override` is a ProjectMaterialPrice row or None. `company_price`
    is a CompanyMaterialPrice row (already looked up by item.name by the
    caller) or None. `market` is the item's ItemMarketPrice row or None;
    only outcome "priced" resolves, every other outcome is carried on
    the result so the row can say what happened."""
    outcome = market.outcome if market is not None else None

    if override is not None:
        if override.source == "supplier_quote":
            note = _supplier_quote_basis_note(
                getattr(override, "supplier_name", None),
                getattr(override, "quote_date", None)
            )
            return MaterialResolution(
                unit_price=override.price_override, source_label="Supplier quote",
                status="approved", basis_note=note, market_outcome=outcome
            )
        label = "Allowance" if override.source == "allowance" else "Project price"
        return MaterialResolution(
            unit_price=override.price_override, source_label=label, status="approved",
            market_outcome=outcome
        )

    if company_price is not None:
        stale = (date.today() - company_price.effective_date) > timedelta(days=STALE_PRICE_DAYS)
        status = "attention" if stale else "ready"
        return MaterialResolution(
            unit_price=company_price.unit_price, source_label="Company price", status=status,
            market_outcome=outcome
        )

    if market is not None and market.outcome == "priced" and market.unit_price:
        low, high, mid = market.price_low, market.price_high, market.unit_price
        wide = low is not None and high is not None and (high - low) / mid > WIDE_RANGE_RATIO
        note = market.location_label
        if market.fetched_at is not None:
            note = f"{note}, {_short_date(market.fetched_at)}" if note else _short_date(market.fetched_at)
        return MaterialResolution(
            unit_price=mid, source_label="Market estimate",
            status="attention" if wide else "ready", basis_note=note,
            price_low=low, price_high=high, market_outcome="priced"
        )

    # The engine's own stored figure, on whichever path produced it.
    #
    # This used to be gated on `pricing_source == "llm"`, which made the
    # documented deterministic fallback publish a $0 bid: the cost was
    # sitting on the item and the resolver refused to read it, so
    # `totals.resolved_lines` substituted zero and the ROM reported
    # $0.00 over thirty-five counted lines without saying it was empty
    # (docs/specs/accurate-bid-logic.md S1). An absent price and a free
    # line are opposite claims and the gate collapsed them.
    #
    # Two labels rather than one, because they claim different things.
    # "Regional baseline" asserts a region was priced, which only the
    # classification call with a key can assert, and `pricing_note` is
    # the sentence backing it. A catalog figure asserts only what
    # `engine/catalog.py` is. Both map to `class_average` in
    # `estimate/generate_cost.py`, so the budget range widens either way
    # -- what changes is that the number exists to widen.
    if item.quantity and item.material_cost:
        unit_price = item.material_cost / item.quantity
        if project.pricing_source == "llm":
            return MaterialResolution(
                unit_price=unit_price, source_label="Regional baseline", status="ready",
                basis_note=project.pricing_note, market_outcome=outcome,
            )
        return MaterialResolution(
            unit_price=unit_price, source_label="Catalog estimate", status="ready",
            basis_note=CATALOG_BASIS_NOTE, market_outcome=outcome,
        )

    return MaterialResolution(unit_price=None, source_label=None, status="missing", market_outcome=outcome)


def _labor_override_has_any_field(override) -> bool:
    return any([
        override.hours_override is not None,
        override.rate_override is not None,
        override.crew_journeyman is not None,
        override.crew_foreman is not None,
        override.crew_apprentice is not None,
        override.adjustment_percent is not None,
    ])


def _resolve_hours(item, project, override, company_hours) -> tuple[Decimal | None, str | None]:
    if override is not None and override.hours_override is not None:
        return override.hours_override, "Estimator entered"
    if company_hours is not None:
        return company_hours.hours_per_unit, "Company standard"
    if item.quantity and item.labor_hours:
        label = "Estimated basis" if project.pricing_source == "llm" else "Catalog estimate"
        return item.labor_hours / item.quantity, label
    return None, None


def _resolve_rate(item, project, override, company_rates) -> tuple[Decimal | None, str | None]:
    if override is not None and override.rate_override is not None:
        return override.rate_override, "Estimator entered"

    if override is not None and company_rates is not None:
        roles = [
            (override.crew_journeyman, company_rates.journeyman_rate),
            (override.crew_foreman, company_rates.foreman_rate),
            (override.crew_apprentice, company_rates.apprentice_rate),
        ]
        total_count = sum(count for count, _ in roles if count)
        if total_count:
            weighted = sum(Decimal(count) * rate for count, rate in roles if count)
            return weighted / Decimal(total_count), "Company crew rate"

    # Both halves of the division are guarded, the same way _resolve_hours
    # guards its own -- a labor_cost of 0 or None against real hours would
    # otherwise crash, or worse, hand back $0/hr wearing an "Estimated
    # basis" tag, which is a confidently wrong number rather than an
    # honest absence of one.
    if item.labor_hours and item.labor_cost:
        label = "Estimated basis" if project.pricing_source == "llm" else "Catalog estimate"
        return item.labor_cost / item.labor_hours, label

    return None, None


def _labor_basis_note(project, hours_label: str | None, rate_label: str | None) -> str:
    """The note belongs to whichever engine tier actually resolved.

    Checked in precedence order rather than by membership, because the
    two tiers can disagree -- a company standard can supply the hours
    while the engine's own figure supplies the rate -- and the note has
    to describe the number that is there, not the first match in a list.
    A firm or estimator tier carries no note; it names itself.
    """
    labels = (hours_label, rate_label)
    if "Estimated basis" in labels:
        return project.pricing_note or ""
    if "Catalog estimate" in labels:
        return CATALOG_BASIS_NOTE
    return ""


def resolve_labor(item, project, override, *, company_rates, company_hours) -> LaborResolution:
    """`override` is a ProjectLaborLine row or None. `company_rates` is
    the org's singleton CompanyLaborRate row or None. `company_hours` is
    a CompanyLaborHoursOverride row (already looked up by item.name) or
    None.

    An estimator entry makes a row "approved" only once both hours and
    rate resolve. An override with only an adjustment, a rate but no
    hours, or hours but no rate does not resolve to a cost, so the row
    stays "missing" -- the tier tags still show what was entered, but a
    green row beside no number is what the status vocabulary exists to
    prevent."""
    hours_per_unit, hours_label = _resolve_hours(item, project, override, company_hours)
    rate, rate_label = _resolve_rate(item, project, override, company_rates)

    if hours_per_unit is None or rate is None:
        return LaborResolution(
            hours_per_unit=hours_per_unit, hours_source_label=hours_label,
            rate=rate, rate_source_label=rate_label,
            adjusted_hours=None, labor_cost=None, status="missing",
        )

    adjustment_percent = override.adjustment_percent if override is not None and override.adjustment_percent is not None else Decimal("0")
    productivity_factor = company_rates.productivity_factor if company_rates is not None else Decimal("1")
    adjusted_hours = hours_per_unit * item.quantity * (1 + adjustment_percent / 100) * productivity_factor
    labor_cost = adjusted_hours * rate

    if override is not None and _labor_override_has_any_field(override):
        status = "approved"
    else:
        status = "ready"

    return LaborResolution(
        hours_per_unit=hours_per_unit, hours_source_label=hours_label,
        rate=rate, rate_source_label=rate_label,
        adjusted_hours=adjusted_hours, labor_cost=labor_cost, status=status,
        basis_note=_labor_basis_note(project, hours_label, rate_label),
    )
