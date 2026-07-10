from impact_engine.impact_engine.models import DownstreamAsset
from impact_engine.recommendation_engine import generate_recommendations

DASHBOARD = DownstreamAsset(
    urn="urn:li:dashboard:revenue",
    name="revenue_dashboard",
    entity_type="dashboard",
    hop_distance=2,
    is_business_facing=True,
)
CHART = DownstreamAsset(
    urn="urn:li:chart:ltv",
    name="customer_ltv_chart",
    entity_type="chart",
    hop_distance=2,
    is_business_facing=True,
)
JOB = DownstreamAsset(
    urn="urn:li:dataJob:etl",
    name="etl_orders_transform",
    entity_type="job",
    hop_distance=1,
    is_business_facing=False,
)
DATASET = DownstreamAsset(
    urn="urn:li:dataset:enriched",
    name="orders_enriched",
    entity_type="dataset",
    hop_distance=1,
    is_business_facing=False,
)


def test_ac1_canonical_rename_matches_prd_expected_action_plan():
    """AC1 (docs/specs/05-recommendation-engine.md): canonical demo scenario
    (rename, High risk, business-facing assets affected) produces the PRD's
    expected action plan: alias period, owner notification, dashboard
    validation, delayed hard cutover — each with a rationale tied to the
    actual impacted assets."""
    recs = generate_recommendations(
        "rename_column",
        "High",
        [JOB, DATASET, DASHBOARD, CHART],
        "orders",
        field_name="customer_id",
        new_field_name="cust_uid",
    )
    actions = [r.action.lower() for r in recs]
    rationales = " ".join(r.rationale for r in recs)

    assert any("dual-write" in a or "alias" in a for a in actions)
    assert any("owner" in a for a in actions)
    assert any("dashboard" in a for a in actions)
    assert any("delay" in a and "cutover" in a for a in actions)
    # Rationale must be tied to the actual data, not generic boilerplate.
    assert "revenue_dashboard" in rationales or "customer_ltv_chart" in rationales


def test_ac2_drop_column_and_deprecate_dataset_are_distinct_from_rename_and_each_other():
    """AC2: a drop-column and a deprecate-dataset synthetic case each produce
    recommendations distinct from the rename case — not one templated list
    reused verbatim across change types."""
    assets = [JOB, DASHBOARD]

    rename = generate_recommendations(
        "rename_column", "Medium", assets, "orders", field_name="customer_id", new_field_name="cust_uid"
    )
    drop = generate_recommendations("drop_column", "Medium", assets, "orders", field_name="legacy_flag")
    deprecate = generate_recommendations("deprecate_dataset", "Medium", assets, "orders")

    rename_actions = {r.action for r in rename}
    drop_actions = {r.action for r in drop}
    deprecate_actions = {r.action for r in deprecate}

    assert rename_actions.isdisjoint(drop_actions)
    assert rename_actions.isdisjoint(deprecate_actions)
    assert drop_actions.isdisjoint(deprecate_actions)

    assert any("deprecation window" in a.lower() for a in drop_actions)
    assert any("sign-off" in a.lower() for a in deprecate_actions)
    assert any("migration path" in a.lower() for a in deprecate_actions)


def test_drop_column_without_business_facing_assets_skips_deprecation_window():
    recs = generate_recommendations("drop_column", "Low", [JOB, DATASET], "shipments", field_name="legacy_flag")

    assert not any("deprecation window" in r.action.lower() for r in recs)


def test_low_risk_produces_a_shorter_list_than_high_risk():
    high_recs = generate_recommendations(
        "rename_column", "High", [JOB, DASHBOARD, CHART], "orders",
        field_name="customer_id", new_field_name="cust_uid",
    )
    low_recs = generate_recommendations(
        "rename_column", "Low", [DATASET], "orders",
        field_name="customer_id", new_field_name="cust_uid",
    )

    assert len(low_recs) < len(high_recs)


def test_every_rationale_is_non_generic():
    recs = generate_recommendations("deprecate_dataset", "Medium", [DASHBOARD, DATASET], "orders")

    generic = {"", "Do the right thing.", "Best practice."}
    for r in recs:
        assert r.rationale not in generic
        assert len(r.rationale) > 15


def test_generate_recommendations_emits_a_rule_fired_event_per_conditional_rec():
    events: list[str] = []

    recs = generate_recommendations(
        "rename_column",
        "High",
        [DASHBOARD, CHART],
        "orders",
        field_name="customer_id",
        new_field_name="cust_uid",
        on_event=events.append,
    )

    assert any("Building recommendations for rename_column" in e for e in events)
    # Two conditional rules should have fired given business-facing assets + High tier.
    assert any(e.startswith("Rule:") for e in events)
    rule_events = [e for e in events if e.startswith("Rule:")]
    assert len(rule_events) == 2  # dashboard/report validation + phased cutover
    assert len(recs) >= len(rule_events)
