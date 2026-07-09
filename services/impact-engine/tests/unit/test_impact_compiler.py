import json
from pathlib import Path

from impact_engine.impact_engine.compiler import (
    _build_graph,
    _fetch_all_downstreams,
    _parse_downstream_assets,
)
from impact_engine.impact_engine.models import DownstreamAsset

FIXTURES = Path(__file__).parent.parent / "fixtures"

ROOT_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,b2fd91.order_entry_db.order_entry.orders,PROD)"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def raw_downstream_results() -> list[dict]:
    return load_fixture("get_lineage_orders_downstream.json")["downstreams"]["searchResults"]


def test_demo_scenario_includes_order_details_and_dashboard():
    """Offline version of AC1: table-level lineage on the seeded orders
    dataset surfaces ORDER_DETAILS and at least one dashboard, not an empty
    or truncated list. Captured live 2026-07-09 ->
    tests/fixtures/get_lineage_orders_downstream.json."""
    assets = _parse_downstream_assets(raw_downstream_results())

    assert len(assets) > 0
    names = {a.name.lower() for a in assets}
    assert any("order_details" in n for n in names)
    assert any(a.entity_type == "dashboard" for a in assets)
    assert any(a.entity_type == "chart" for a in assets)


def test_total_downstream_count_matches_list_length():
    """AC2."""
    assets = _parse_downstream_assets(raw_downstream_results())
    assert len(assets) == len({a.urn for a in assets})


def test_entity_type_mapping_and_business_facing():
    assets = _parse_downstream_assets(raw_downstream_results())
    by_type = {a.entity_type for a in assets}
    assert by_type <= {"dataset", "job", "dashboard", "chart"}

    for asset in assets:
        assert asset.is_business_facing == (asset.entity_type in {"dashboard", "chart"})


def test_unmapped_entity_type_is_dropped():
    raw = [
        {"entity": {"urn": "urn:li:mlModel:x", "type": "MLMODEL", "name": "some-model"}, "degree": 1}
    ]
    assets = _parse_downstream_assets(raw)
    assert assets == []


def test_dedup_keeps_minimum_hop_distance():
    raw = [
        {"entity": {"urn": "urn:li:dataset:x", "type": "DATASET", "name": "x"}, "degree": 5},
        {"entity": {"urn": "urn:li:dataset:x", "type": "DATASET", "name": "x"}, "degree": 2},
    ]
    assets = _parse_downstream_assets(raw)
    assert len(assets) == 1
    assert assets[0].hop_distance == 2


def test_job_and_dashboard_name_falls_back_to_properties_name():
    """Top-level `name` is null for DATA_JOB/DASHBOARD/CHART in the real
    payload (confirmed live) — name must come from entity.properties.name."""
    raw = [
        {
            "entity": {
                "urn": "urn:li:dataJob:x",
                "type": "DATA_JOB",
                "name": None,
                "properties": {"name": "export_table_orders_to_s3"},
            },
            "degree": 1,
        }
    ]
    assets = _parse_downstream_assets(raw)
    assert assets[0].name == "export_table_orders_to_s3"


def test_graph_has_no_orphan_edges():
    """AC3: every edge's source/target exists as a node id."""
    assets = _parse_downstream_assets(raw_downstream_results())
    graph = _build_graph(ROOT_URN, "orders", assets)

    node_ids = {n.id for n in graph.nodes}
    assert ROOT_URN in node_ids
    assert len(node_ids) == len(assets) + 1

    for edge in graph.edges:
        assert edge.source in node_ids
        assert edge.target in node_ids


def test_graph_root_has_direct_edges_to_hop_one_nodes():
    assets = [
        DownstreamAsset(
            urn="urn:li:dataset:hop1", name="hop1", entity_type="dataset", hop_distance=1, is_business_facing=False
        ),
        DownstreamAsset(
            urn="urn:li:dataset:hop2", name="hop2", entity_type="dataset", hop_distance=2, is_business_facing=False
        ),
    ]
    graph = _build_graph(ROOT_URN, "orders", assets)
    edge_pairs = {(e.source, e.target) for e in graph.edges}
    assert (ROOT_URN, "urn:li:dataset:hop1") in edge_pairs
    assert ("urn:li:dataset:hop1", "urn:li:dataset:hop2") in edge_pairs


async def test_fetch_all_downstreams_paginates_until_has_more_is_false():
    """Guards against silently trusting a single (possibly truncated) page."""

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def get_lineage(self, urn, max_hops, column, max_results, offset):
            self.calls.append(offset)
            if offset == 0:
                return {
                    "downstreams": {
                        "searchResults": [{"entity": {"urn": "a", "type": "DATASET", "name": "a"}, "degree": 1}],
                        "returned": 1,
                        "hasMore": True,
                    }
                }
            return {
                "downstreams": {
                    "searchResults": [{"entity": {"urn": "b", "type": "DATASET", "name": "b"}, "degree": 1}],
                    "returned": 1,
                    "hasMore": False,
                }
            }

    client = FakeClient()
    results = await _fetch_all_downstreams(client, ROOT_URN, hops=3)

    assert client.calls == [0, 1]
    assert [r["entity"]["urn"] for r in results] == ["a", "b"]
