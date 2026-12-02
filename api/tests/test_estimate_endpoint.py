"""Task 8 of docs/plans/rom-estimate.md -- the assembled document.

What this file is really asserting is that the ROM never borrows the
review workspace's vocabulary. There is no approval step on this
document, so none of the four review labels may appear in its shape or
its copy, and every line carries `counted` or `assumed` instead.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.estimate.write import regenerate
from app.takeoff.models import Assumption, Item, ProjectMaterialPrice, ReviewStatus, Sheet


def url(project):
    return f"/api/projects/{project.id}/estimate"


def _sheet(project, *, number="EL101", scale="1/8\" = 1'-0\"", **kw):
    return Sheet(project_id=project.id, number=number, title="Lighting plan",
                 discipline="Electrical", revision="Rev 2", scale=scale,
                 scale_options=[], plan="showroom", **kw)


def _item(project, sheet, *, name="20A duplex receptacle", system="Power",
          material="100", labor="40", status=ReviewStatus.READY, **kw):
    return Item(project_id=project.id, sheet_id=sheet.id, symbol="receptacle", name=name,
                system=system, category="Devices", quantity=Decimal("1"), unit="ea",
                status=status, x=100, y=100,
                material_cost=Decimal(material), labor_cost=Decimal(labor),
                labor_hours=Decimal("2"), total_cost=Decimal(material) + Decimal(labor), **kw)


@pytest.fixture
def priced_project(db, org, signed_in_user):
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Kittle's Saxony", revision_set_label="E1.1 Rev 3",
                pricing_source="llm", pricing_note="Indiana regional basis")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    db.add(_item(p, s))
    db.add(_item(p, s, name="2x4 LED troffer", system="Lighting", material="250", labor="60"))
    db.flush()
    # The worker writes these on every run (Task 9). The endpoint reads
    # rows rather than generating them -- that is what lets an
    # estimator's override survive being read back -- so a fixture that
    # skipped this would be testing a document with nothing assumed.
    regenerate(db, p)
    db.commit()
    return p


def find_line(body, needle):
    for section in body["sections"]:
        for line in section["lines"]:
            if needle.lower() in line["title"].lower():
                return line
    raise AssertionError(f"no line matching {needle!r} in {[l['title'] for s in body['sections'] for l in s['lines']]}")


# --- shape -------------------------------------------------------------


def test_endpoint_returns_four_sections_in_order(client, priced_project):
    body = client.get(url(priced_project)).json()
    assert [s["key"] for s in body["sections"]] == ["scope", "takeoff", "labor", "material"]


def test_every_line_carries_an_origin(client, priced_project):
    body = client.get(url(priced_project)).json()
    for section in body["sections"]:
        assert all(line["origin"] in ("counted", "assumed") for line in section["lines"])


def test_no_review_label_appears_anywhere_in_the_document(client, priced_project):
    """The ROM has no approval step, so the four labels that govern
    approval must not leak into it -- that is how a fifth status gets
    invented."""
    raw = client.get(url(priced_project)).text
    for label in ("Ready to review", "Needs attention", "Missing information", "Estimator approved"):
        assert label not in raw


def test_the_document_states_its_own_totals(client, priced_project):
    body = client.get(url(priced_project)).json()
    assert body["direct_cost"] == "450.00"
    assert body["counted_count"] == 2
    assert body["project_name"] == "Kittle's Saxony"
    assert body["sheet_count"] == 1


def test_every_assumed_line_carries_a_basis_and_a_where(client, priced_project):
    body = client.get(url(priced_project)).json()
    assumed = [l for s in body["sections"] for l in s["lines"] if l["origin"] == "assumed"]
    assert assumed
    for line in assumed:
        assert line["basis"]
        assert line["basis_label"]
        assert line["where"]


def test_counted_lines_carry_no_basis(client, priced_project):
    body = client.get(url(priced_project)).json()
    counted = [l for s in body["sections"] for l in s["lines"] if l["origin"] == "counted"]
    assert counted
    assert all(line["basis"] is None for line in counted)


def test_takeoff_counted_lines_are_grouped_by_system(client, priced_project):
    body = client.get(url(priced_project)).json()
    takeoff = next(s for s in body["sections"] if s["key"] == "takeoff")
    counted = [l["title"] for l in takeoff["lines"] if l["origin"] == "counted"]
    assert sorted(counted) == ["Lighting", "Power"]


def test_a_hundred_items_do_not_become_a_hundred_counted_rows(client, db, priced_project):
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    for n in range(100):
        db.add(_item(priced_project, s, name=f"Receptacle {n}"))
    db.commit()
    body = client.get(url(priced_project)).json()
    takeoff = next(s for s in body["sections"] if s["key"] == "takeoff")
    counted = [l for l in takeoff["lines"] if l["origin"] == "counted"]
    assert len(counted) == 2
    assert body["counted_count"] == 102


# --- the range ---------------------------------------------------------


def test_the_range_brackets_the_number(client, priced_project):
    body = client.get(url(priced_project)).json()
    low, high = Decimal(body["range"]["low"]), Decimal(body["range"]["high"])
    assert low <= Decimal(body["direct_cost"]) <= high


def test_the_range_is_wider_than_a_point_when_anything_was_assumed(client, priced_project):
    body = client.get(url(priced_project)).json()
    assert Decimal(body["range"]["spread"]) > 0


# --- qualifications ----------------------------------------------------


def test_one_assumption_shared_by_forty_items_is_one_qualification(client, db, priced_project):
    """Review Focus 5 -- and the same guard against a re-run writing a
    duplicate."""
    for _ in range(2):
        db.add(Assumption(
            project_id=priced_project.id, section="takeoff", basis="inferred",
            subject_kind="project", title="Showroom ceiling height",
            found="No reflected ceiling plan in the set",
            why="Fixture drop lengths depend on it", where="EL101",
            value="14", unit="ft", source="engine",
        ))
    db.commit()
    titles = [q["title"] for q in client.get(url(priced_project)).json()["qualifications"]]
    assert len([t for t in titles if "ceiling" in t.lower()]) == 1


def test_qualifications_are_generated_from_the_assumed_lines(client, priced_project):
    body = client.get(url(priced_project)).json()
    assumed = {l["title"] for s in body["sections"] for l in s["lines"] if l["origin"] == "assumed"}
    for q in body["qualifications"]:
        assert q["title"] in assumed


def test_every_qualification_answers_the_four_questions(client, priced_project):
    for q in client.get(url(priced_project)).json()["qualifications"]:
        assert q["title"] and q["found"] and q["why"] and q["where"]
        assert q["basis_label"]


def test_scope_exclusions_lead_the_qualifications_block(client, priced_project):
    """An exclusion changes what the number covers rather than how
    precise it is, so a reader who stops after three lines should have
    read the ones that moved money."""
    quals = client.get(url(priced_project)).json()["qualifications"]
    exclusions = [i for i, q in enumerate(quals) if q["basis_label"] == "Standard exclusion"]
    others = [i for i, q in enumerate(quals) if q["basis_label"] != "Standard exclusion"]
    assert exclusions
    assert others
    assert max(exclusions) < min(others)


# --- exclusions --------------------------------------------------------


def test_an_exclusion_states_the_dollars_it_removed(client, db, priced_project):
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    db.add(_item(priced_project, s, name="FA device", system="Fire alarm", material="500", labor="0"))
    db.add(Assumption(
        project_id=priced_project.id, section="scope", basis="standard_exclusion",
        subject_kind="system", subject_ref="Fire alarm", title="Fire alarm by others",
        found="Not addressed", why="It changes the number", where="Scope documents",
        source="engine",
    ))
    db.commit()
    body = client.get(url(priced_project)).json()
    assert body["excluded_value"] == "500.00"
    # Several "Fire alarm by others" lines exist -- one per subject the
    # exclusion names (a system plus the equipment keywords), so the
    # assertion is that the dollars land on the one that removed them,
    # not on whichever matched first.
    fire = [l for s in body["sections"] for l in s["lines"] if "fire alarm by others" in l["title"].lower()]
    assert fire
    assert "500.00" in {l["amount"] for l in fire}
    # And the money is out of the total.
    assert body["direct_cost"] == "450.00"


def test_an_exclusion_that_removed_nothing_states_no_dollars(client, db, priced_project):
    db.add(Assumption(
        project_id=priced_project.id, section="scope", basis="standard_exclusion",
        subject_kind="project", title="Temporary power excluded",
        found="Not addressed", why="It is commonly the GC's", where="Scope documents",
        source="engine",
    ))
    db.commit()
    body = client.get(url(priced_project)).json()
    assert body["excluded_value"] == "0"
    assert find_line(body, "Temporary power")["amount"] is None


# --- unpriced ----------------------------------------------------------


def test_an_unpriced_line_is_counted_and_reported(client, db, priced_project):
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    db.add(_item(priced_project, s, name="Unclassified symbol", material="0", labor="0"))
    db.commit()
    assert client.get(url(priced_project)).json()["unpriced_count"] == 1


def test_the_rom_carries_the_projects_pricing_basis_note(client, priced_project):
    """Labor pricing and Material pricing both state what priced the job
    (`pricing_router.get_labor` / `get_material_pricing` return
    `pricing_note`). The ROM is the one of the three a GC actually sees,
    and it was the only one not saying it.

    This is the sentence that distinguishes "this bid is thin" from
    "nothing is connected to price it" -- on a run where automated
    pricing was unavailable the note says so, and without it an
    estimator reads a short number with no cause attached.
    """
    body = client.get(url(priced_project)).json()
    assert body["pricing_note"] == "Indiana regional basis"


# --- empty -------------------------------------------------------------


def test_empty_project_renders_with_a_reason(client, db, org, signed_in_user):
    """Review Focus 1."""
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Fresh job", revision_set_label="")
    db.add(p)
    db.commit()
    body = client.get(url(p)).json()
    assert body["direct_cost"] == "0"
    assert body["range"]["low"] == body["range"]["high"] == "0"
    assert body["empty_reason"]
    assert "nothing to estimate" in body["empty_reason"]


def test_a_set_nothing_could_read_says_so(client, db, org, signed_in_user):
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Scanned job", revision_set_label="")
    db.add(p)
    db.flush()
    db.add(_sheet(p, unreadable_reason="The page is a scanned image with no readable text."))
    db.commit()
    assert "could be read" in client.get(url(p)).json()["empty_reason"]


def test_a_set_that_read_but_counted_nothing_says_so(client, db, org, signed_in_user):
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Empty job", revision_set_label="")
    db.add(p)
    db.flush()
    db.add(_sheet(p))
    db.commit()
    assert "no Division 26 items" in client.get(url(p)).json()["empty_reason"]


def test_everything_excluded_is_not_a_bare_zero(client, db, org, signed_in_user):
    """Review Focus 3 -- $0 because scope removed it all is a different
    document from $0 because nothing was counted.

    The project carries a pricing basis because `excluded_value` reports
    RESOLVED dollars: without one nothing resolves, the figure is zero,
    and the test would be asserting against an unpriced project rather
    than the one it means to describe. `empty_reason` itself keys off
    what was excluded rather than what it cost, so the banner is right
    either way -- this asserts the dollars as well.
    """
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="All excluded", revision_set_label="",
                pricing_source="llm", pricing_note="Indiana regional basis")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    db.add(_item(p, s, name="FA device", system="Fire alarm", material="500", labor="0"))
    db.add(Assumption(
        project_id=p.id, section="scope", basis="standard_exclusion",
        subject_kind="system", subject_ref="Fire alarm", title="Fire alarm by others",
        found="Not addressed", why="It changes the number", where="Scope documents",
        source="engine",
    ))
    db.commit()
    body = client.get(url(p)).json()
    assert body["direct_cost"] == "0"
    assert "excluded by the scope assumptions" in body["empty_reason"]
    assert body["excluded_value"] == "500.00"


def test_a_project_with_items_has_no_empty_reason(client, priced_project):
    assert client.get(url(priced_project)).json()["empty_reason"] is None


def test_the_deterministic_path_prices_counted_work(client, db, org, signed_in_user):
    """docs/specs/accurate-bid-logic.md S1 -- the severity-1 defect.

    `pricing_source = "deterministic"` is the documented fallback when
    `ANTHROPIC_API_KEY` is absent or a classification call fails. Three
    resolvers gated the engine's own stored costs on the flag reading
    "llm", so on that path every line resolved `missing`,
    `resolved_lines` substituted zero, and the ROM published $0.00 over
    counted work. A real project in a real database read that way: 35
    counted items, $0.00 direct cost, `empty_reason` null.
    """
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="No key available", revision_set_label="",
                pricing_source="deterministic", pricing_note="")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    db.add(_item(p, s))
    db.add(_item(p, s, name="2x4 LED troffer", system="Lighting", material="250", labor="60"))
    regenerate(db, p)
    db.commit()

    body = client.get(url(p)).json()
    assert Decimal(body["direct_cost"]) == Decimal("450")   # 100 + 40 + 250 + 60
    assert body["empty_reason"] is None
    assert body["unpriced_count"] == 0

    # The counted roll-up carries its dollars and does not warn that
    # part of the cost is missing -- that sentence is what a reader got
    # on this path before, on every system, over a zero.
    lighting = find_line(body, "Lighting")
    assert lighting["origin"] == "counted"
    assert "missing part of" not in lighting["found"]

    # And the price is disclosed as a class figure, not as a priced
    # region: the deterministic path cannot claim a region, and
    # `pricing_note` is empty here precisely because nothing set one.
    disclosure = next(
        l for s in body["sections"] for l in s["lines"]
        if l["origin"] == "assumed" and "troffer" in l["title"].lower()
    )
    assert disclosure["basis"] == "class_average"

    # And the looseness reaches the range rather than being lost: a
    # catalog figure maps to `class_average`, whose spread is 0.20.
    assert Decimal(body["range"]["high"]) > Decimal(body["direct_cost"])
    assert Decimal(body["range"]["low"]) < Decimal(body["direct_cost"])


def test_counted_work_nothing_can_price_says_so_instead_of_reporting_zero(
    client, db, org, signed_in_user
):
    """The other half of S1: a total of zero and an absent total are
    opposite claims, and the document has to be able to tell them apart.

    Items with no stored cost and no price tier behind them resolve to
    nothing. Previously that published $0.00 with `empty_reason` null,
    which reads as a real number.
    """
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Unpriceable", revision_set_label="",
                pricing_source="deterministic", pricing_note="")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    # Real hours with no cost behind them: the rate resolves to nothing
    # rather than to $0/hr, which is the guard `_resolve_rate` already
    # documents. Material is zero, so no tier resolves either.
    db.add(_item(p, s, material="0", labor="0"))
    regenerate(db, p)
    db.commit()

    body = client.get(url(p)).json()
    assert Decimal(body["direct_cost"]) == 0
    assert body["counted_count"] == 1          # the work is there
    assert body["empty_reason"] is not None    # and the document says it has no total
    assert "no price could be resolved" in body["empty_reason"]


# --- superseded --------------------------------------------------------


def test_a_superseded_sheet_contributes_nothing(client, db, priced_project):
    dead = _sheet(priced_project, number="E1.0", superseded_at=datetime.now(timezone.utc))
    db.add(dead)
    db.flush()
    db.add(_item(priced_project, dead, name="On a dead sheet", material="9999"))
    db.commit()
    body = client.get(url(priced_project)).json()
    assert body["direct_cost"] == "450.00"
    assert body["sheet_count"] == 1


# --- tenancy -----------------------------------------------------------


def test_estimate_is_org_scoped(client, other_org_project):
    assert client.get(url(other_org_project)).status_code == 404


def test_estimate_requires_a_signed_in_user(client, db, org):
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="Private job", revision_set_label="")
    db.add(p)
    db.commit()
    assert client.get(url(p)).status_code == 401


def test_a_missing_project_is_the_same_404(client, signed_in_user):
    import uuid as _uuid

    class _Fake:
        id = _uuid.uuid4()

    assert client.get(url(_Fake())).status_code == 404


# --- the review's findings, pinned -------------------------------------


def test_the_number_follows_a_supplier_quote(client, db, priced_project):
    """Codex review, finding 1. The ROM used to sum the engine's stored
    cost columns, so a quote nobody disputed never reached the document
    an estimator hands a GC."""
    item = db.query(Item).filter(Item.name == "20A duplex receptacle").one()
    db.add(ProjectMaterialPrice(item_id=item.id, price_override=Decimal("500"),
                                source="supplier_quote", supplier_name="Codale"))
    db.commit()
    body = client.get(url(priced_project)).json()
    # 500 quoted + 40 labor on that line, plus the 250/60 troffer line.
    assert body["direct_cost"] == "850.00"


def test_an_unpriced_line_says_so_on_the_system_it_sits_in(client, db, priced_project):
    """Codex review, finding 4. An unpriced item used to add zero to its
    system's rolled-up total and vanish -- a figure that looked complete
    and was not."""
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    db.add(_item(priced_project, s, name="Unclassified symbol", material="0", labor="0"))
    db.commit()
    body = client.get(url(priced_project)).json()
    takeoff = next(sec for sec in body["sections"] if sec["key"] == "takeoff")
    power = next(l for l in takeoff["lines"] if l["title"] == "Power")
    assert "missing part of" in power["found"]
    assert "lower than the work" in power["found"]
    assert body["unpriced_count"] == 1


def test_a_project_with_no_generated_disclosures_is_not_presented_as_ready(
        client, db, org, signed_in_user):
    """Codex review, finding 6. Costs with an empty qualifications block
    read as fully counted, which is the one way this document can
    overstate what it knows. Reachable by a project that predates the
    feature, a queued job, or a failed one."""
    from app.takeoff.models import Project

    p = Project(org_id=org.id, name="No disclosures yet", revision_set_label="",
                pricing_source="llm", pricing_note="Indiana regional basis")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    db.add(_item(p, s))
    db.commit()

    body = client.get(url(p)).json()
    assert body["pending_reason"]
    assert "not ready to hand over" in body["pending_reason"]
    assert body["qualifications"] == []


def test_a_failed_generation_says_so_rather_than_saying_pending(client, db, org, signed_in_user):
    from app.takeoff.models import Job, Project

    p = Project(org_id=org.id, name="Failed generation", revision_set_label="",
                pricing_source="llm", pricing_note="Indiana regional basis")
    db.add(p)
    db.flush()
    s = _sheet(p)
    db.add(s)
    db.flush()
    db.add(_item(p, s))
    db.add(Job(org_id=org.id, project_id=p.id, kind="estimate", status="failed",
               max_attempts=3, attempts=3))
    db.commit()
    assert "Start the takeoff again" in client.get(url(p)).json()["pending_reason"]


def test_a_generated_project_carries_no_pending_reason(client, priced_project):
    assert client.get(url(priced_project)).json()["pending_reason"] is None


# --- second Codex review -----------------------------------------------


def test_a_multi_subject_exclusion_reports_all_the_money_it_removed(
        client, db, priced_project):
    """Finding 10. One exclusion covers several subjects -- "Fire alarm
    by others" is a system row plus eleven equipment-name rows -- and
    the qualifications block deduped them on (basis, title) while
    keeping only the FIRST row's dollars. So a $200 pull station plus a
    $300 smoke detector correctly left $500 out of the total, and the
    qualification beside it reported $200, $300, or nothing, depending
    on which subject happened to sort first.

    A qualification whose stated amount disagrees with the total it
    caused is the one kind of arithmetic a reader checks.
    """
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    db.add(_item(priced_project, s, name="Manual pull station", system="Life safety",
                 material="200", labor="0"))
    db.add(_item(priced_project, s, name="Smoke detector", system="Life safety",
                 material="300", labor="0"))
    db.commit()
    regenerate(db, priced_project)
    db.commit()

    body = client.get(url(priced_project)).json()
    fire = next(q for q in body["qualifications"] if "Fire alarm" in q["title"])
    assert fire["excluded_value"] == "500.00"
    assert body["excluded_value"] == "500.00"


def test_the_range_widens_around_the_resolved_price_of_a_measured_run(
        client, db, priced_project):
    """Finding 8. The measured-length exposure summed `Item.total_cost`,
    the engine's figure from ingest, so a run stored at $1,000 and
    supplier-quoted at $5,000 got a +/- 20% band around the wrong
    $1,000 -- $4,800 to $5,200 on a line whose own basis says it could
    be a fifth out. Same mismatch `resolved_lines` exists to close,
    applied to the spread.
    """
    s = db.query(Sheet).filter(Sheet.project_id == priced_project.id).first()
    run = _item(priced_project, s, name="Panel SB-1 feeder",
                system="Service and distribution", material="1000", labor="0")
    run.unit = "ft"
    run.quantity = Decimal("1")
    run.path = [[10, 10], [90, 90]]
    db.add(run)
    db.flush()
    db.add(ProjectMaterialPrice(item_id=run.id, price_override=Decimal("5000"),
                                source="supplier_quote"))
    db.commit()
    regenerate(db, priced_project)
    db.commit()

    body = client.get(url(priced_project)).json()
    spread = Decimal(body["range"]["spread"])
    # 20% of the resolved $5,000 is $1,000; 20% of the stored $1,000 is
    # $200. The assertion is on the floor rather than the exact figure
    # because other bases contribute to the same range.
    assert spread >= Decimal("1000")
