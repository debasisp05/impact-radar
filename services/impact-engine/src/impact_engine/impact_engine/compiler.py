from typing import Any, Callable

from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.models import (
    DownstreamAsset,
    Graph,
    GraphEdge,
    GraphNode,
    ImpactResult,
)
from impact_engine.urn_utils import platform_of

# DataHub's raw `get_lineage` entity.type values, mapped onto the contract's
# 4-value entity_type enum (confirmed live 2026-07-09 against the seeded
# orders downstream graph: DATASET, DATA_JOB, DASHBOARD, CHART are the only
# types that appear). Anything else (e.g. mlModel) is dropped — matches
# docs/specs/03-impact-engine.md's out-of-scope note on ML lineage.
_ENTITY_TYPE_MAP: dict[str, str] = {
    "DATASET": "dataset",
    "DATA_JOB": "job",
    "DASHBOARD": "dashboard",
    "CHART": "chart",
}

# docs/specs/03-impact-engine.md doesn't define is_business_facing itself;
# borrowed from docs/specs/04-risk-engine.md's own signal definition
# ("presence of dashboards/charts... increases business-visibility risk").
_BUSINESS_FACING_TYPES = {"dashboard", "chart"}


def _mapped_entity_type(raw_type: str) -> str | None:
    return _ENTITY_TYPE_MAP.get(raw_type)


def _entity_name(entity: dict[str, Any]) -> str:
    # Top-level `name` is populated for DATASET entities but null for
    # DATA_JOB/DASHBOARD/CHART (confirmed live) — those carry their name
    # under `properties.name` instead.
    return entity.get("name") or entity.get("properties", {}).get("name") or entity["urn"]


async def _fetch_all_downstreams(
    client: DataHubClient,
    urn: str,
    hops: int,
    column: str | None = None,
    on_event: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Paginate get_lineage's downstreams.searchResults until hasMore is
    false. The seeded orders graph fits in one page (41 results), but AC1
    requires a non-truncated list, so don't trust a single page blindly.

    Zero-result responses omit searchResults/hasMore/returned entirely
    (confirmed live: {'downstreams': {'total': 0, 'facets': [...]}}) — real
    for any asset/column with no downstream lineage, not just an edge case."""
    label = f"column={column}" if column else "table-level"
    results: list[dict[str, Any]] = []
    offset = 0
    page = 1
    while True:
        if on_event:
            on_event(f"Calling get_lineage({label}, hops={hops}, offset={offset})…")
        raw = await client.get_lineage(
            urn, max_hops=hops, column=column, max_results=200, offset=offset
        )
        downstreams = raw["downstreams"]
        page_results = downstreams.get("searchResults", [])
        results.extend(page_results)
        if on_event:
            on_event(f"get_lineage → {len(page_results)} result(s) (page {page})")
        if not downstreams.get("hasMore"):
            break
        offset += downstreams["returned"]
        page += 1
    return results


def _parse_downstream_assets(raw_results: list[dict[str, Any]]) -> list[DownstreamAsset]:
    by_urn: dict[str, DownstreamAsset] = {}
    for item in raw_results:
        entity = item["entity"]
        entity_type = _mapped_entity_type(entity["type"])
        if entity_type is None:
            continue

        urn = entity["urn"]
        hop_distance = item["degree"]
        existing = by_urn.get(urn)
        if existing is not None and existing.hop_distance <= hop_distance:
            continue  # keep the shortest known path if the asset is reachable more than once

        by_urn[urn] = DownstreamAsset(
            urn=urn,
            name=_entity_name(entity),
            entity_type=entity_type,
            hop_distance=hop_distance,
            is_business_facing=entity_type in _BUSINESS_FACING_TYPES,
        )
    return list(by_urn.values())


def _platform_qualified_label(urn: str, name: str) -> str:
    """"platform.name" (e.g. "postgres.orders") for the canvas so a judge can
    see which physical system each hop lives in at a glance, not just a bare
    table name — falls back to the bare name if the urn's platform can't be
    determined (display-only, never blocks anything)."""
    platform = platform_of(urn)
    return f"{platform}.{name}" if platform else name


def _build_graph(root_urn: str, root_name: str, assets: list[DownstreamAsset]) -> Graph:
    """Approximates edges by chaining consecutive hop_distance levels.

    get_lineage's real response (confirmed live 2026-07-09) is a flat,
    degree-annotated node list with no edge/parent data — exact
    transformation-path edges would need a get_lineage_paths_between call per
    downstream asset (up to len(assets) extra calls), which would blow the
    shared 10s budget for a component chained after intent parsing and asset
    resolution. So each node at hop d links to one node from hop d-1 (or the
    root, if hop d-1 is empty) — this guarantees AC3's no-orphan-edges
    property without claiming to represent the literal transformation path.
    """
    nodes = [
        GraphNode(id=root_urn, label=_platform_qualified_label(root_urn, root_name), entity_type="dataset")
    ]
    nodes += [
        GraphNode(id=a.urn, label=_platform_qualified_label(a.urn, a.name), entity_type=a.entity_type)
        for a in assets
    ]

    by_hop: dict[int, list[DownstreamAsset]] = {}
    for asset in assets:
        by_hop.setdefault(asset.hop_distance, []).append(asset)

    edges: list[GraphEdge] = []
    for hop in sorted(by_hop):
        parent_pool = by_hop.get(hop - 1)
        parent_urn = parent_pool[0].urn if parent_pool else root_urn
        for asset in by_hop[hop]:
            edges.append(GraphEdge(source=parent_urn, target=asset.urn))

    return Graph(nodes=nodes, edges=edges)


async def compile_impact(
    urn: str,
    name: str,
    field_name: str | None,
    client: DataHubClient,
    settings: Settings | None = None,
    on_event: Callable[[str], None] | None = None,
) -> ImpactResult:
    """Spec 03 entrypoint. Calls DataHub MCP tool `get_lineage` only
    (docs/specs/00-datahub-tool-mapping.md); get_lineage_paths_between is
    deliberately not called (see _build_graph's docstring).

    `name` is the resolved asset's display name (from asset_resolver) — used
    only to label the root node in the graph output.
    """
    settings = settings or Settings()

    raw_downstream = await _fetch_all_downstreams(client, urn, settings.lineage_depth, on_event=on_event)
    assets = _parse_downstream_assets(raw_downstream)

    if field_name:
        if on_event:
            on_event(f"Column-scoped lineage check for '{field_name}'…")
        raw_column_scoped = await _fetch_all_downstreams(
            client, urn, settings.lineage_depth, column=field_name, on_event=on_event
        )
        confirmed_urns = {item["entity"]["urn"] for item in raw_column_scoped}
        assets = [
            asset.model_copy(update={"column_level_confirmed": asset.urn in confirmed_urns})
            for asset in assets
        ]

    graph = _build_graph(urn, name, assets)

    return ImpactResult(
        total_downstream_count=len(assets),
        downstream_assets=assets,
        graph=graph,
    )
