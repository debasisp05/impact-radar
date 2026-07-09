"""Live integration test against the real seeded DataHub instance.
Requires services/impact-engine/.env (DATAHUB_GMS_URL, at minimum) — see
.env.example. Run: uv run pytest tests/integration -v

tests/integration/test_api_live.py already exercises the full HTTP pipeline
end-to-end and asserts `recommendations` is non-empty; this test is more
targeted — it proves AC1's *specific* expected content (the PRD's 4-item
action plan), not just that some recommendations came back.
"""

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.asset_resolver.resolver import resolve_asset
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact
from impact_engine.recommendation_engine import generate_recommendations
from impact_engine.risk_engine.scoring import assess_risk


async def test_demo_scenario_produces_the_four_prd_recommendations_live(settings: Settings):
    """AC1, chained live through the real pipeline so far: resolve_asset ->
    compile_impact -> assess_risk -> generate_recommendations, for the
    literal canonical demo phrase."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        impact = await compile_impact(resolved.urn, resolved.name, "customer_id", client)
        risk = assess_risk(
            impact.downstream_assets, owners_present=bool(resolved.owners), field_name="customer_id"
        )

    assert risk.tier == "High"

    recs = generate_recommendations(
        "rename_column",
        risk.tier,
        impact.downstream_assets,
        resolved.name,
        field_name="customer_id",
        new_field_name="cust_uid",
    )

    assert len(recs) == 4
    actions = [r.action.lower() for r in recs]
    assert any("dual-write" in a or "alias" in a for a in actions)
    assert any("notify" in a and "owner" in a for a in actions)
    assert any("dashboard" in a for a in actions)
    assert any("delay" in a and "cutover" in a for a in actions)

    business_facing_names = {a.name for a in impact.downstream_assets if a.is_business_facing}
    assert any(any(name in r.rationale for name in business_facing_names) for r in recs)
