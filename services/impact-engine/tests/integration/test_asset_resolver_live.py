"""Live integration tests against the real seeded DataHub instance.
Requires services/impact-engine/.env (DATAHUB_GMS_URL, at minimum) — see
.env.example. Run: uv run pytest tests/integration -v
"""

import json
from pathlib import Path

from impact_engine.asset_resolver.models import DisambiguationRequired, ResolvedAsset
from impact_engine.asset_resolver.resolver import _owners_from_entity, resolve_asset
from impact_engine.asset_resolver.scoring import platform_of
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient

FIXTURES = Path(__file__).parent.parent / "fixtures"


async def test_demo_scenario_orders_resolves_uniquely(settings: Settings):
    """Acceptance criterion 1 (docs/specs/02-asset-resolver.md): target_asset_text="orders"
    resolves to exactly one candidate with field_name="customer_id" confirmed present."""
    async with DataHubClient(settings) as client:
        result = await resolve_asset("orders", "customer_id", client)

    assert isinstance(result, ResolvedAsset), f"expected auto-resolve, got {result!r}"
    assert platform_of(result.urn) == "postgres"
    assert result.name.lower() == "orders"
    assert result.match_confidence >= 0.9


async def test_ambiguous_name_returns_disambiguation(settings: Settings):
    """Acceptance criterion 2: a genuinely ambiguous seeded name returns
    DisambiguationRequired with 2+ candidates. Uses "order_details" — a real
    (not fabricated) ambiguous case: search returns the Snowflake/dbt
    warehouse table (siblings), a distinct PowerBI dataset, and a distinct
    Looker view, all named "order_details". See
    tests/unit/test_scoring.py::test_order_details_is_genuinely_ambiguous
    for the offline version of this same assertion against a recorded
    fixture."""
    async with DataHubClient(settings) as client:
        result = await resolve_asset("order_details", None, client)

    assert isinstance(result, DisambiguationRequired), f"expected disambiguation, got {result!r}"
    assert len(result.candidates) >= 2
    platforms = {platform_of(c.urn) for c in result.candidates if c.match_confidence == 1.0}
    assert "powerbi" in platforms
    assert "looker" in platforms


async def test_owners_populated_from_seed_data(settings: Settings):
    """Acceptance criterion 3: resolved_asset.owners is populated from real
    seeded ownership metadata, not hardcoded.

    Note: the demo scenario's own winner (postgres.orders) has no
    `ownership` aspect populated in this seed data (confirmed live) — an
    honest result, not a bug. So this is proven two ways:
    1. Cross-check: resolve_asset("orders", ...)'s owners exactly matches
       an independent, fresh get_entities call for the same urn made
       directly in this test — proving the value tracks live source data
       rather than being a fixed/hardcoded list.
    2. A case with real non-empty owners (Snowflake `ORDER_DETAILS`,
       captured in tests/fixtures/get_entities_order_details.json) is
       checked directly against the extraction helper to prove the
       mechanism does surface real owner URNs when present.
    """
    async with DataHubClient(settings) as client:
        resolved = await resolve_asset("orders", "customer_id", client)
        assert isinstance(resolved, ResolvedAsset)

        independent = await client.get_entities([resolved.urn])

    expected_owners = _owners_from_entity(independent[0])
    assert resolved.owners == expected_owners

    fixture_entity = json.loads((FIXTURES / "get_entities_order_details.json").read_text())[0]
    owners = _owners_from_entity(fixture_entity)
    assert owners == [
        "urn:li:corpGroup:b2fd91.1e0398a3-113f-475e-b6fc-32ab72a634d2",
        "urn:li:corpuser:b2fd91.brock1@example.com",
        "urn:li:corpuser:b2fd91.jonny1@example.com",
    ]
