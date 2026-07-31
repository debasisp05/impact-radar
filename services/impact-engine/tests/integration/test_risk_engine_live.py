"""Live integration test against the real seeded DataHub instance.
Requires services/impact-engine/.env (DATAHUB_GMS_URL, at minimum) — see
.env.example. Run: uv run pytest tests/integration -v
"""

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.asset_resolver.resolver import resolve_asset
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact
from impact_engine.risk_engine.scoring import assess_risk, assign_node_risk_colors


async def test_demo_scenario_end_to_end_produces_high_risk(settings: Settings):
    """AC1, chained live through the real pipeline so far: resolve_asset ->
    compile_impact -> assess_risk. Not just against the recorded fixture."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        impact = await compile_impact(resolved.urn, resolved.name, "customer_id", client)

    result = assess_risk(
        impact.downstream_assets,
        owners_present=bool(resolved.owners),
        field_name="customer_id",
    )

    assert result.tier == "High"
    assert result.reasons
    business_facing_names = {a.name for a in impact.downstream_assets if a.is_business_facing}
    assert any(any(name in reason for name in business_facing_names) for reason in result.reasons)


async def test_demo_scenario_graph_nodes_get_real_risk_colors(settings: Settings):
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        impact = await compile_impact(resolved.urn, resolved.name, "customer_id", client)

    colored = assign_node_risk_colors(
        impact.graph, root_urn=resolved.urn, downstream_assets=impact.downstream_assets
    )

    root_node = next(n for n in colored.nodes if n.id == resolved.urn)
    assert root_node.risk_color == "neutral"

    dashboard_nodes = [n for n in colored.nodes if n.entity_type == "dashboard"]
    assert dashboard_nodes
    assert all(n.risk_color == "high" for n in dashboard_nodes)
