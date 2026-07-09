"""Live integration tests against the real seeded DataHub instance.
Requires services/impact-engine/.env (DATAHUB_GMS_URL, at minimum) — see
.env.example. Run: uv run pytest tests/integration -v
"""

import time

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.asset_resolver.resolver import resolve_asset
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact


async def test_demo_scenario_downstream_includes_order_details_and_dashboards(
    settings: Settings,
):
    """AC1: for the seeded orders dataset / customer_id demo scenario,
    returns the known downstream pipelines, dashboards, and derivative
    datasets from the seed data — not an empty or truncated list."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        result = await compile_impact(resolved.urn, resolved.name, "customer_id", client, settings)

    assert result.total_downstream_count > 0
    names = {a.name.lower() for a in result.downstream_assets}
    assert any("order_details" in n for n in names)
    assert any(a.entity_type == "dashboard" for a in result.downstream_assets)


async def test_total_downstream_count_matches_list_length_live(settings: Settings):
    """AC2, against live data (not just the recorded fixture)."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        result = await compile_impact(resolved.urn, resolved.name, "customer_id", client, settings)

    assert result.total_downstream_count == len(result.downstream_assets)


async def test_graph_round_trips_with_no_orphan_edges_live(settings: Settings):
    """AC3, against live data."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        result = await compile_impact(resolved.urn, resolved.name, "customer_id", client, settings)

    node_ids = {n.id for n in result.graph.nodes}
    for edge in result.graph.edges:
        assert edge.source in node_ids
        assert edge.target in node_ids


async def test_compile_impact_runs_within_per_component_time_budget(settings: Settings):
    """AC4 canary: the shared 10s budget applies to the whole chained
    pipeline (intent parse -> resolve -> impact -> risk -> recommend), not
    this component alone. compile_impact typically takes ~1.3s (measured
    live 2026-07-09: two sequential get_lineage calls); 8s leaves headroom
    for network jitter while still catching a real regression (e.g. an
    accidental N+1 loop), without eating the whole shared budget itself."""
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        start = time.monotonic()
        await compile_impact(resolved.urn, resolved.name, "customer_id", client, settings)
        elapsed = time.monotonic() - start

    assert elapsed < 8.0
