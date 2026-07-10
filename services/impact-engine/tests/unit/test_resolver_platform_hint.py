"""Unit coverage for resolve_asset's platform_hint tie-breaking (no live
DataHub connection — offline fixture + fake client). See
tests/integration/test_asset_resolver_live.py for the live equivalent and
tests/unit/test_scoring.py::test_order_details_is_genuinely_ambiguous for
the underlying ambiguous-fixture assertion this builds on."""

import json
from pathlib import Path

from impact_engine.asset_resolver.models import DisambiguationRequired, ResolvedAsset
from impact_engine.asset_resolver.resolver import resolve_asset

FIXTURES = Path(__file__).parent.parent / "fixtures"

DBT_ORDER_DETAILS_URN = "urn:li:dataset:(urn:li:dataPlatform:dbt,b2fd91.ORDER_ENTRY_DB.analytics.order_details,PROD)"


class FakeClient:
    def __init__(self, search_results: dict):
        self._search_results = search_results

    async def search(self, query, filter=None, num_results=10):
        return self._search_results

    async def get_entities(self, urns):
        return [{"urn": urns[0], "ownership": {"owners": []}}]

    async def list_schema_fields(self, urn, keywords=None):
        return {"matchingCount": 0}


def _client() -> FakeClient:
    return FakeClient(json.loads((FIXTURES / "search_order_details.json").read_text()))


async def test_platform_hint_breaks_tie_among_exact_matches():
    """Without a hint this name is genuinely ambiguous (5 exact-confidence
    candidates across looker/snowflake/powerbi/dbt). With platform_hint="dbt"
    exactly one of those is on dbt, so it should auto-resolve straight to it
    instead of asking the user to disambiguate."""
    result = await resolve_asset("order details", None, _client(), platform_hint="dbt")

    assert isinstance(result, ResolvedAsset), f"expected auto-resolve, got {result!r}"
    assert result.urn == DBT_ORDER_DETAILS_URN


async def test_platform_hint_with_no_match_falls_back_to_disambiguation():
    """A hint naming a platform that isn't among the exact matches must not
    hide the real candidates — falls back to normal disambiguation."""
    result = await resolve_asset("order details", None, _client(), platform_hint="redshift")

    assert isinstance(result, DisambiguationRequired)
    assert len(result.candidates) >= 2


async def test_no_platform_hint_is_unaffected():
    """Baseline: omitting platform_hint reproduces the pre-existing
    genuinely-ambiguous behavior unchanged."""
    result = await resolve_asset("order details", None, _client())

    assert isinstance(result, DisambiguationRequired)
