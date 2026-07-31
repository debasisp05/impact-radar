import json
import re
from pathlib import Path

import pytest

from impact_engine.impact_engine.compiler import _parse_downstream_assets
from impact_engine.impact_engine.models import DownstreamAsset, Graph, GraphEdge, GraphNode
from impact_engine.risk_engine.scoring import assess_risk, assign_node_risk_colors

FIXTURES = Path(__file__).parent.parent / "fixtures"
ROOT_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,b2fd91.order_entry_db.order_entry.orders,PROD)"


def load_downstream_assets() -> list[DownstreamAsset]:
    raw = json.loads((FIXTURES / "get_lineage_orders_downstream.json").read_text())
    return _parse_downstream_assets(raw["downstreams"]["searchResults"])


def _has_digit_or_name(reason: str, assets: list[DownstreamAsset]) -> bool:
    if re.search(r"\d", reason):
        return True
    return any(a.name in reason for a in assets)


def test_demo_scenario_produces_high_with_concrete_reasons():
    """AC1 (offline, against the recorded fixture): canonical demo scenario
    produces tier=High, with reasons naming the specific business-facing
    assets and/or ownership gaps that drove it."""
    assets = load_downstream_assets()

    result = assess_risk(assets, owners_present=False, field_name="customer_id")

    assert result.tier == "High"
    assert result.reasons
    business_facing_names = {a.name for a in assets if a.is_business_facing}
    assert any(any(name in reason for name in business_facing_names) for reason in result.reasons)
    assert any("owner" in reason.lower() for reason in result.reasons)


def test_assess_risk_emits_signal_check_events():
    """The execution-log pane's RISK stage should show which signals were
    checked, not just the final tier — see the plan."""
    assets = [
        DownstreamAsset(
            urn="urn:li:dashboard:a", name="a", entity_type="dashboard", hop_distance=1, is_business_facing=True
        ),
    ]
    events: list[str] = []

    result = assess_risk(assets, owners_present=False, field_name="customer_id", on_event=events.append)

    assert any("business-facing" in e for e in events)
    assert any("pipeline job" in e for e in events)
    assert any("ownership" in e.lower() for e in events)
    assert any("column-level lineage" in e.lower() for e in events)
    assert any(f"Risk tier computed: {result.tier}" == e for e in events)


def test_synthetic_low_impact_case():
    """AC2: 1-2 downstream datasets, owners present, no dashboards -> Low."""
    assets = [
        DownstreamAsset(
            urn="urn:li:dataset:a", name="a", entity_type="dataset", hop_distance=1, is_business_facing=False
        ),
        DownstreamAsset(
            urn="urn:li:dataset:b", name="b", entity_type="dataset", hop_distance=2, is_business_facing=False
        ),
    ]

    result = assess_risk(assets, owners_present=True)

    assert result.tier == "Low"
    assert result.reasons
    assert "2" in result.reasons[0]


@pytest.mark.parametrize(
    "downstream_count,business_facing_count,job_count,owners_present,expected_tier",
    [
        (1, 0, 0, True, "Low"),
        (2, 0, 0, True, "Low"),
        (3, 0, 0, True, "Medium"),  # crosses MEDIUM_MIN_DOWNSTREAM boundary
        (1, 0, 1, True, "Medium"),  # single job impact
        (1, 1, 0, True, "Medium"),  # single dashboard/chart, owner present
        (1, 2, 0, True, "High"),  # multiple business-facing assets
        (1, 1, 0, False, "High"),  # business-facing + no owner ("unclear ownership")
        (1, 0, 0, False, "Medium"),  # missing owner alone, no business-facing impact
    ],
)
def test_tier_boundaries_and_reasons_are_concrete(
    downstream_count, business_facing_count, job_count, owners_present, expected_tier
):
    """AC3: every produced tier includes at least one concrete, non-generic
    reason string (contains a number or a real asset name), across the
    tier-boundary cases from the plan's signal-to-tier mapping."""
    assets = []
    for i in range(business_facing_count):
        assets.append(
            DownstreamAsset(
                urn=f"urn:li:dashboard:bf{i}",
                name=f"Dashboard {i}",
                entity_type="dashboard",
                hop_distance=2,
                is_business_facing=True,
            )
        )
    for i in range(job_count):
        assets.append(
            DownstreamAsset(
                urn=f"urn:li:dataJob:job{i}",
                name=f"job_{i}",
                entity_type="job",
                hop_distance=1,
                is_business_facing=False,
            )
        )
    remaining = max(0, downstream_count - business_facing_count - job_count)
    for i in range(remaining):
        assets.append(
            DownstreamAsset(
                urn=f"urn:li:dataset:ds{i}",
                name=f"dataset_{i}",
                entity_type="dataset",
                hop_distance=1,
                is_business_facing=False,
            )
        )

    result = assess_risk(assets, owners_present=owners_present)

    assert result.tier == expected_tier
    assert result.reasons
    for reason in result.reasons:
        assert _has_digit_or_name(reason, assets) or "owner" in reason.lower()
        assert reason not in ("Low risk", "Medium risk", "High risk", "")


def test_column_level_confirmed_adds_confidence_reason_without_changing_tier():
    assets = [
        DownstreamAsset(
            urn="urn:li:dataset:a",
            name="a",
            entity_type="dataset",
            hop_distance=1,
            is_business_facing=False,
            column_level_confirmed=True,
        )
    ]

    without_field = assess_risk(assets, owners_present=True)
    with_field = assess_risk(assets, owners_present=True, field_name="customer_id")

    assert without_field.tier == with_field.tier
    assert any("column-level" in r for r in with_field.reasons)
    assert not any("column-level" in r for r in without_field.reasons)


def test_column_level_unconfirmed_is_not_read_as_unaffected():
    assets = [
        DownstreamAsset(
            urn="urn:li:dataset:a",
            name="a",
            entity_type="dataset",
            hop_distance=1,
            is_business_facing=False,
            column_level_confirmed=False,
        )
    ]

    result = assess_risk(assets, owners_present=True, field_name="customer_id")

    reason = next(r for r in result.reasons if "column-level" in r)
    assert "unconfirmed" in reason
    assert "not unaffected" in reason  # spec: absence must not be read as "unaffected"


def _asset(urn: str, entity_type: str, hop_distance: int, is_business_facing: bool) -> DownstreamAsset:
    return DownstreamAsset(
        urn=urn,
        name=urn,
        entity_type=entity_type,
        hop_distance=hop_distance,
        is_business_facing=is_business_facing,
    )


def test_assign_node_risk_colors_keeps_root_neutral_and_colors_by_entity_type():
    """Near (hop_distance <= NEAR_HOP_THRESHOLD) assets keep the original
    entity-type-only colors — this test fixes that baseline; the downgrade
    behavior for distant assets is covered separately below."""
    graph = Graph(
        nodes=[
            GraphNode(id=ROOT_URN, label="orders", entity_type="dataset", risk_color="neutral"),
            GraphNode(id="urn:li:dashboard:x", label="Dash", entity_type="dashboard", risk_color="neutral"),
            GraphNode(id="urn:li:chart:x", label="Chart", entity_type="chart", risk_color="neutral"),
            GraphNode(id="urn:li:dataJob:x", label="Job", entity_type="job", risk_color="neutral"),
            GraphNode(id="urn:li:dataset:x", label="DS", entity_type="dataset", risk_color="neutral"),
        ],
        edges=[GraphEdge(source=ROOT_URN, target="urn:li:dataset:x")],
    )
    downstream_assets = [
        _asset("urn:li:dashboard:x", "dashboard", hop_distance=1, is_business_facing=True),
        _asset("urn:li:chart:x", "chart", hop_distance=2, is_business_facing=True),
        _asset("urn:li:dataJob:x", "job", hop_distance=1, is_business_facing=False),
        _asset("urn:li:dataset:x", "dataset", hop_distance=1, is_business_facing=False),
    ]

    colored = assign_node_risk_colors(graph, root_urn=ROOT_URN, downstream_assets=downstream_assets)
    colors = {n.id: n.risk_color for n in colored.nodes}

    assert colors[ROOT_URN] == "neutral"
    assert colors["urn:li:dashboard:x"] == "high"
    assert colors["urn:li:chart:x"] == "high"
    assert colors["urn:li:dataJob:x"] == "medium"
    assert colors["urn:li:dataset:x"] == "low"
    assert colored.edges == graph.edges


def test_assign_node_risk_colors_downgrades_distant_jobs_only():
    """A pipeline job far from the changed asset (hop_distance beyond
    NEAR_HOP_THRESHOLD) is buffered by intermediate transformations that
    could absorb the change, so it's flagged one notch lower than a directly
    downstream job. Dashboards/charts stay "high" regardless of distance —
    the real seeded orders graph puts every dashboard/chart at hop 7+, so a
    distance-based downgrade there would misleadingly soften the canonical
    demo's graph despite an overall High tier. Datasets stay "low"
    regardless of distance (unchanged)."""
    graph = Graph(
        nodes=[
            GraphNode(id=ROOT_URN, label="orders", entity_type="dataset", risk_color="neutral"),
            GraphNode(id="urn:li:dashboard:far", label="Dash", entity_type="dashboard", risk_color="neutral"),
            GraphNode(id="urn:li:dataJob:far", label="Job", entity_type="job", risk_color="neutral"),
            GraphNode(id="urn:li:dataset:far", label="DS", entity_type="dataset", risk_color="neutral"),
        ],
        edges=[],
    )
    downstream_assets = [
        _asset("urn:li:dashboard:far", "dashboard", hop_distance=8, is_business_facing=True),
        _asset("urn:li:dataJob:far", "job", hop_distance=3, is_business_facing=False),
        _asset("urn:li:dataset:far", "dataset", hop_distance=6, is_business_facing=False),
    ]

    colored = assign_node_risk_colors(graph, root_urn=ROOT_URN, downstream_assets=downstream_assets)
    colors = {n.id: n.risk_color for n in colored.nodes}

    assert colors["urn:li:dashboard:far"] == "high"  # unchanged — no distance decay
    assert colors["urn:li:dataJob:far"] == "low"  # downgraded from "medium"
    assert colors["urn:li:dataset:far"] == "low"  # unchanged
