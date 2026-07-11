"""Coverage for resolve_asset/resolve_from_candidate's on_event granular
logging (the execution-log pane's RESOLVE-stage detail) — see the plan.
Offline, no live DataHub connection; fixtures + a hand-written fake client,
matching this repo's no-mock-library convention."""

import json
from pathlib import Path

from impact_engine.asset_resolver.models import DisambiguationRequired
from impact_engine.asset_resolver.resolver import resolve_asset, resolve_from_candidate
from impact_engine.config import Settings

FIXTURES = Path(__file__).parent.parent / "fixtures"
PLATFORM_PRIORITY = ["postgres", "snowflake", "s3"]


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class FakeClient:
    def __init__(self, search_results: dict):
        self._search_results = search_results

    async def search(self, query, filter=None, num_results=10):
        return self._search_results

    async def get_entities(self, urns):
        return [{"urn": urns[0], "ownership": {"owners": []}, "schemaMetadata": {"fields": []}}]

    async def list_schema_fields(self, urn, keywords=None):
        return {"matchingCount": 1}


def _settings() -> Settings:
    return Settings(platform_priority=PLATFORM_PRIORITY)


async def test_resolve_asset_emits_search_and_platform_resolution_events():
    client = FakeClient(load_fixture("search_orders.json"))
    events: list[str] = []

    result = await resolve_asset("orders", None, client, _settings(), on_event=events.append)

    assert any('Calling search("orders")' in e for e in events)
    assert any("candidate(s) scored" in e for e in events)
    assert any("Resolving platform…" in e for e in events)
    assert any(e == "Platform resolved: postgres" for e in events)
    assert result.name == "orders"


async def test_resolve_asset_with_platform_hint_announces_hinted_resolution():
    client = FakeClient(load_fixture("search_order_details.json"))
    events: list[str] = []

    result = await resolve_asset("order details", None, client, _settings(), platform_hint="dbt", on_event=events.append)

    assert any("Resolving platform… (hint: dbt)" in e for e in events)
    assert any("Platform resolved via hint: dbt" in e for e in events)
    assert "dbt" in result.urn


async def test_no_close_match_produces_not_found_style_message():
    # None of search_orders.json's names (orders/order_details/order_history/
    # order_items) share a substring relationship with "customer_profile", so
    # every candidate falls into score_candidates' flat 0.4 bucket — this
    # reproduces the reported bug at the unit level.
    client = FakeClient(load_fixture("search_orders.json"))

    result = await resolve_asset("customer_profile", None, client, _settings())

    assert isinstance(result, DisambiguationRequired)
    assert result.message.startswith("No close match found for 'customer_profile'")


async def test_genuine_ambiguity_produces_multiple_matches_message():
    # search_order_details.json's dbt + looker "order_details" entries both
    # score a full 1.0 exact match and aren't collapsible together (looker
    # isn't in COLLAPSIBLE_PLATFORMS) — a real tie, not a fallback guess.
    client = FakeClient(load_fixture("search_order_details.json"))

    result = await resolve_asset("order details", None, client, _settings())

    assert isinstance(result, DisambiguationRequired)
    assert result.message.startswith("Multiple assets match 'order details'")


async def test_resolve_from_candidate_emits_get_entities_event():
    from impact_engine.asset_resolver.models import Candidate

    candidate = Candidate(
        urn="urn:li:dataset:(urn:li:dataPlatform:postgres,orders,PROD)",
        name="orders",
        entity_type="dataset",
        match_confidence=1.0,
    )
    client = FakeClient({})
    events: list[str] = []

    await resolve_from_candidate(candidate, None, client, on_event=events.append)

    assert any("Calling get_entities([orders])" in e for e in events)
    assert any("get_entities →" in e for e in events)
