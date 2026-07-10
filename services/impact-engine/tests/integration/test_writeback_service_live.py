"""Live integration test against the real seeded DataHub instance.
Requires services/impact-engine/.env — see .env.example. Run:
uv run pytest tests/integration -v
"""

import json

from impact_engine.asset_resolver.resolver import resolve_asset
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact
from impact_engine.intent_parser.parser import parse_intent
from impact_engine.risk_engine.scoring import assess_risk
from impact_engine.writeback_service.service import write_back


async def test_write_back_canonical_scenario_persists_and_is_independently_verifiable(
    settings: Settings,
):
    """Acceptance criterion 1 (docs/specs/06-writeback-service.md): after
    confirming write-back for the canonical demo scenario, re-querying the
    asset's metadata (via get_entities) shows the planned rename note
    actually persisted — verified directly against a fresh call, not by
    trusting write_back's own return value."""
    intent = parse_intent("Rename customer_id to cust_uid in the orders table.")

    async with DataHubClient(settings) as client:
        resolved = await resolve_asset(intent.target_asset_text, intent.field_name, client, settings)
        impact = await compile_impact(resolved.urn, resolved.name, intent.field_name, client, settings)
        risk = assess_risk(
            impact.downstream_assets, owners_present=bool(resolved.owners), field_name=intent.field_name
        )

        result = await write_back(intent, resolved, risk, impact, client)
        assert result.success is True, result.error
        assert result.urn == resolved.urn
        # applied_as is now determined empirically by write_back's own
        # before/after diff, not hardcoded — just assert it recorded something.
        assert result.applied_as

        # AC2: summary is human-readable and names asset + change + risk tier.
        assert "orders" in result.summary
        assert risk.tier in result.summary

        # Independent re-query, not the write_back call's own return value.
        entities = await client.get_entities([resolved.urn])

    entity_json = json.dumps(entities[0])
    assert "Impact Radar" in entity_json
    assert "customer_id" in entity_json and "cust_uid" in entity_json
