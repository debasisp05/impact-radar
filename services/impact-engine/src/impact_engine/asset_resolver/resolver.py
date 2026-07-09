from impact_engine.asset_resolver.models import Candidate, DisambiguationRequired, ResolvedAsset
from impact_engine.asset_resolver.scoring import (
    AUTO_RESOLVE_THRESHOLD,
    collapse_by_platform_priority,
    score_candidates,
)
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient


class FieldNotFoundError(Exception):
    """Raised when the intent's field_name can't be confirmed on the
    resolved asset, even after the list_schema_fields fallback. Per
    docs/specs/02-asset-resolver.md: resolution must confirm the field
    exists, not silently proceed as if it did."""


def _owners_from_entity(entity: dict) -> list[str]:
    owners = entity.get("ownership", {}).get("owners", [])
    return [o["owner"]["urn"] for o in owners if o.get("owner", {}).get("urn")]


def _field_present_in_schema(entity: dict, field_name: str) -> bool:
    fields = entity.get("schemaMetadata", {}).get("fields", [])
    target = field_name.strip().lower()
    return any(f.get("fieldPath", "").strip().lower() == target for f in fields)


async def _confirm_field(client: DataHubClient, urn: str, entity: dict, field_name: str) -> None:
    if _field_present_in_schema(entity, field_name):
        return
    # Fallback: schemaMetadata may be missing or truncated in the
    # get_entities result — list_schema_fields is the authoritative check.
    fallback = await client.list_schema_fields(urn, keywords=[field_name])
    matching = fallback.get("matchingCount") or 0
    if matching > 0:
        return
    raise FieldNotFoundError(f"field {field_name!r} not found on {urn}")


async def resolve_from_candidate(
    candidate: Candidate,
    field_name: str | None,
    client: DataHubClient,
) -> ResolvedAsset:
    """Given an already-chosen candidate (either resolve_asset's own
    high-confidence winner, or a candidate a user picked from a prior
    DisambiguationRequired), fetch owners and confirm the field, and build
    the final ResolvedAsset. Calls DataHub MCP tools `get_entities` and
    (only if field_name is unconfirmed) `list_schema_fields`."""
    entities = await client.get_entities([candidate.urn])
    entity = entities[0]

    if field_name:
        await _confirm_field(client, candidate.urn, entity, field_name)

    return ResolvedAsset(
        urn=candidate.urn,
        name=candidate.name,
        entity_type=candidate.entity_type,
        match_confidence=candidate.match_confidence,
        owners=_owners_from_entity(entity),
    )


async def resolve_asset(
    target_asset_text: str,
    field_name: str | None,
    client: DataHubClient,
    settings: Settings | None = None,
) -> ResolvedAsset | DisambiguationRequired:
    """Spec 02 entrypoint. Calls DataHub MCP tools `search`, `get_entities`,
    and `list_schema_fields` only (docs/specs/00-datahub-tool-mapping.md)."""
    settings = settings or Settings()

    search_results = await client.search(
        f"/q {target_asset_text}", filter="entity_type = dataset", num_results=10
    )
    candidates = score_candidates(search_results, target_asset_text)
    winner, all_candidates = collapse_by_platform_priority(
        candidates, settings.platform_priority, threshold=AUTO_RESOLVE_THRESHOLD
    )

    if winner is None:
        return DisambiguationRequired(candidates=all_candidates[:10])

    return await resolve_from_candidate(winner, field_name, client)
