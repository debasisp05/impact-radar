"""Unit tests for the catalog browse parsing (api/catalog.py), driven by the
recorded MCP fixtures so the assertions track the real seeded DataHub shapes."""

import json
from pathlib import Path

from impact_engine.api.catalog import get_asset_detail, search_assets

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text())


class FixtureClient:
    """Returns recorded MCP payloads verbatim (see tests/fixtures/*.json)."""

    def __init__(self, search_fixture: str, entities_fixture: str | None = None):
        self._search = _load(search_fixture)
        self._entities = _load(entities_fixture) if entities_fixture else []

    async def search(self, query, filter=None, num_results=10):
        return self._search

    async def get_entities(self, urns):
        return self._entities


async def test_search_assets_groups_orders_by_platform():
    client = FixtureClient("search_orders.json")
    result = await search_assets("orders", client)

    platforms = {g.platform for g in result.groups}
    # The seeded "orders" search spans several ingestion + BI platforms.
    assert {"postgres", "snowflake", "dbt"}.issubset(platforms)

    postgres = next(g for g in result.groups if g.platform == "postgres")
    assert any(a.name == "orders" for a in postgres.assets)
    assert all(a.platform == "postgres" for a in postgres.assets)


async def test_search_assets_skips_results_without_urns():
    client = FixtureClient("search_orders.json")
    # Inject a malformed result; it must be ignored, not crash.
    client._search["searchResults"].append({"entity": {}})
    result = await search_assets("orders", client)
    assert all(a.urn for g in result.groups for a in g.assets)


async def test_get_asset_detail_extracts_columns_docs_and_glossary():
    client = FixtureClient("search_orders.json", "get_entities_order_details.json")
    detail = await get_asset_detail("urn:li:dataset:whatever", client)

    assert detail is not None
    assert detail.platform == "snowflake"
    assert detail.description == "Details of orders."
    assert len(detail.columns) == 55

    cust_email = next(c for c in detail.columns if c.field_path == "cust_email")
    assert cust_email.native_type == "VARCHAR(16777216)"
    # glossaryTerms + editedGlossaryTerms merged, de-duped, order preserved.
    assert cust_email.glossary_terms == ["Email Address", "PII"]

    assert [d.title for d in detail.documentation_links] == [
        "Analytics Layer",
        "Key Metrics Reference",
        "Order Details View",
    ]


async def test_get_asset_detail_returns_none_when_entity_missing():
    client = FixtureClient("search_orders.json")  # get_entities -> []
    assert await get_asset_detail("urn:li:dataset:nope", client) is None
