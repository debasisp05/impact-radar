"""Read-only catalog browsing for the frontend's left-pane asset tree.

Two lazy levels, so the tree stays fast:
  * search_assets      -> tree roots: dataset summaries grouped by platform
  * get_asset_detail   -> one asset's columns + documentation (on expand)

No new MCP tools: reuses DataHubClient.search / get_entities and the existing
platform_of() URN parser. Not part of the deterministic change-request pipeline
in orchestration.py — these endpoints never touch the AnalysisStore."""

from typing import Any

from impact_engine.api.schemas import (
    AssetDetailOut,
    AssetSearchOut,
    AssetSummaryOut,
    ColumnOut,
    DocumentLinkOut,
    PlatformGroupOut,
)
from impact_engine.asset_resolver.scoring import platform_of
from impact_engine.datahub_client import DataHubClient

# Only datasets carry the columns + description a tree row wants to show; jobs,
# dashboards and charts appear in the impact graph, not the browse tree.
_DATASET_FILTER = "entity_type = dataset"


async def search_assets(
    query: str,
    client: DataHubClient,
    limit: int = 25,
) -> AssetSearchOut:
    """Tree roots for the given query, grouped by platform. Light rows only —
    columns/docs are fetched lazily per asset via get_asset_detail."""
    raw = await client.search(query, filter=_DATASET_FILTER, num_results=limit)

    # Preserve first-seen order for both platforms and assets so the tree is
    # stable across calls (dict keeps insertion order).
    grouped: dict[str, list[AssetSummaryOut]] = {}
    for item in raw.get("searchResults", []):
        entity = item.get("entity") or {}
        urn = entity.get("urn")
        if not urn:
            continue
        name = (entity.get("properties") or {}).get("name") or urn
        platform = platform_of(urn) or "unknown"
        grouped.setdefault(platform, []).append(
            AssetSummaryOut(urn=urn, name=name, platform=platform)
        )

    groups = [PlatformGroupOut(platform=p, assets=a) for p, a in grouped.items()]
    return AssetSearchOut(query=query, groups=groups)


def _description_of(entity: dict[str, Any]) -> str | None:
    """Dataset-level documentation, preferring the editable aspect (what
    write-back appends to) over the ingested one."""
    for aspect in ("editableProperties", "properties"):
        desc = (entity.get(aspect) or {}).get("description")
        if desc:
            return desc
    return None


def _columns_of(entity: dict[str, Any]) -> list[ColumnOut]:
    fields = (entity.get("schemaMetadata") or {}).get("fields") or []
    columns: list[ColumnOut] = []
    for f in fields:
        path = f.get("fieldPath")
        if not path:
            continue
        # In the seeded instance columns carry no prose description — only type
        # + glossary terms, so that's what a leaf shows. Merge both glossary
        # aspects, de-duped, preserving order.
        terms: list[str] = []
        for key in ("glossaryTerms", "editedGlossaryTerms"):
            for t in f.get(key) or []:
                if t not in terms:
                    terms.append(t)
        columns.append(
            ColumnOut(
                field_path=path,
                native_type=f.get("nativeDataType"),
                nullable=f.get("nullable"),
                glossary_terms=terms,
            )
        )
    return columns


def _doc_links_of(entity: dict[str, Any]) -> list[DocumentLinkOut]:
    docs = (entity.get("relatedDocuments") or {}).get("documents") or []
    links: list[DocumentLinkOut] = []
    for d in docs:
        title = (d.get("info") or {}).get("title")
        if title:
            links.append(DocumentLinkOut(title=title, urn=d.get("urn")))
    return links


async def get_asset_detail(urn: str, client: DataHubClient) -> AssetDetailOut | None:
    """Columns + documentation for one asset, fetched when its tree node is
    expanded. Returns None if the URN resolves to nothing."""
    entities = await client.get_entities([urn])
    if not entities:
        return None
    entity = entities[0]

    platform = (entity.get("platform") or {}).get("name") or platform_of(urn) or "unknown"
    name = entity.get("name") or (entity.get("properties") or {}).get("name") or urn

    return AssetDetailOut(
        urn=entity.get("urn") or urn,
        name=name,
        platform=platform,
        description=_description_of(entity),
        documentation_links=_doc_links_of(entity),
        columns=_columns_of(entity),
    )
