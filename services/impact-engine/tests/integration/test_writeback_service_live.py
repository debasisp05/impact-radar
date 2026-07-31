"""Live integration test against the real seeded DataHub instance.
Requires services/impact-engine/.env — see .env.example. Run:
uv run pytest tests/integration -v
"""

import json
import re

from impact_engine.asset_resolver.resolver import resolve_asset
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact
from impact_engine.intent_parser.parser import parse_intent
from impact_engine.risk_engine.scoring import assess_risk
from impact_engine.writeback_service.service import _top_downstream_targets, write_back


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
        # description (update_description) and the standalone analysis
        # document (save_document) are expected to land reliably. The
        # analysis document is ALSO related (save_document's related_assets)
        # to the top business-facing downstream assets (not a second
        # update_description call on them — live-verified that mutation only
        # supports dataset/schemaField resource types, not dashboard/chart),
        # but that specific relation is read through a DataHub view live-
        # confirmed to take minutes, not seconds, to reflect a fresh write —
        # so write_back deliberately does NOT claim "downstream document
        # link" unless it actually observes it in time, and this test
        # doesn't require it either (see the downstream-mechanism check
        # below, which verifies the mechanism works at all rather than that
        # THIS run's ref is visible yet).
        assert "description" in result.applied_as
        assert "document" in result.applied_as

        # AC2: summary is human-readable and names asset + change + risk tier.
        assert "orders" in result.summary
        assert risk.tier in result.summary

        # Independent re-query, not the write_back call's own return value.
        entities = await client.get_entities([resolved.urn])

        entity_json = json.dumps(entities[0])
        assert "Impact Radar" in entity_json
        assert "customer_id" in entity_json and "cust_uid" in entity_json

        # Extract THIS run's change_ref from the independently-fetched
        # description note, then independently search_documents for it — a
        # fresh derivation, not trusting write_back's own applied_as claim.
        # Take the LAST match: update_description appends, and prior test
        # runs may have left earlier ref:<hex> notes earlier in the string.
        ref_matches = re.findall(r"ref:([0-9a-f]{8})", entity_json)
        assert ref_matches, "expected a ref:<hex> marker in the persisted description"
        change_ref = ref_matches[-1]

        docs = await client.search_documents(query=change_ref)

        # Independently re-derive the expected downstream targets the same
        # way write_back did, then check the downstream-link mechanism
        # actually works at all — an Impact Radar analysis document related
        # to the asset, not necessarily THIS run's (live-confirmed the
        # relatedDocuments view can take minutes to reflect a fresh write,
        # so requiring this run's own ref specifically would make this test
        # flaky against something outside the code's control, not a real
        # regression check).
        downstream_targets = _top_downstream_targets(impact)
        assert downstream_targets, "canonical demo scenario should have business-facing downstream assets"
        downstream_urns = [a.urn for a in downstream_targets]
        downstream_entities = await client.get_entities(downstream_urns)

    assert docs.get("total", 0) > 0
    titles = [
        r["entity"]["info"]["title"]
        for r in docs.get("searchResults", [])
        if "info" in r.get("entity", {})
    ]
    assert any("Impact Radar" in t and change_ref in t for t in titles)

    linked_count = 0
    for entity in downstream_entities:
        related_titles = [
            (d.get("info") or {}).get("title") or ""
            for d in (entity.get("relatedDocuments") or {}).get("documents") or []
        ]
        if any("Impact Radar" in t for t in related_titles):
            linked_count += 1
    assert linked_count > 0, (
        "expected at least one downstream business-facing asset to have an "
        "Impact Radar analysis document related to it (from this run or an "
        "earlier one — the relatedDocuments view can lag by minutes)"
    )
