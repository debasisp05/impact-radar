from typing import Callable

from impact_engine.asset_resolver.models import Candidate, DisambiguationRequired, ResolvedAsset
from impact_engine.asset_resolver.scoring import (
    AUTO_RESOLVE_THRESHOLD,
    PLAUSIBLE_MATCH_THRESHOLD,
    collapse_by_platform_priority,
    platform_of,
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


async def _confirm_field(
    client: DataHubClient,
    urn: str,
    entity: dict,
    field_name: str,
    on_event: Callable[[str], None] | None = None,
) -> None:
    if _field_present_in_schema(entity, field_name):
        if on_event:
            on_event(f"Field '{field_name}' confirmed in schema metadata")
        return
    # Fallback: schemaMetadata may be missing or truncated in the
    # get_entities result — list_schema_fields is the authoritative check.
    if on_event:
        on_event(f"Calling list_schema_fields(keywords=['{field_name}'])…")
    fallback = await client.list_schema_fields(urn, keywords=[field_name])
    matching = fallback.get("matchingCount") or 0
    if matching > 0:
        if on_event:
            on_event(f"list_schema_fields → field '{field_name}' confirmed")
        return
    raise FieldNotFoundError(f"field {field_name!r} not found on {urn}")


def _disambiguation_message(target_asset_text: str, candidates: list[Candidate]) -> str:
    """candidates is score_candidates' output (sorted descending), unchanged
    by collapse_by_platform_priority when it returns no winner — so
    candidates[0] is always the best score seen. Below
    PLAUSIBLE_MATCH_THRESHOLD, no candidate has even a substring relationship
    to the target text (see scoring.py's flat 0.4 fallback bucket), so this is
    "not found" framing rather than "which one did you mean"."""
    if candidates and candidates[0].match_confidence >= PLAUSIBLE_MATCH_THRESHOLD:
        return f"Multiple assets match {target_asset_text!r} — pick the one you meant."
    return f"No close match found for {target_asset_text!r} — showing the closest candidates below."


async def resolve_from_candidate(
    candidate: Candidate,
    field_name: str | None,
    client: DataHubClient,
    on_event: Callable[[str], None] | None = None,
) -> ResolvedAsset:
    """Given an already-chosen candidate (either resolve_asset's own
    high-confidence winner, or a candidate a user picked from a prior
    DisambiguationRequired), fetch owners and confirm the field, and build
    the final ResolvedAsset. Calls DataHub MCP tools `get_entities` and
    (only if field_name is unconfirmed) `list_schema_fields`."""
    if on_event:
        on_event(f"Calling get_entities([{candidate.name}])…")
    entities = await client.get_entities([candidate.urn])
    entity = entities[0]
    if on_event:
        on_event("get_entities → ownership + schema metadata fetched")

    if field_name:
        await _confirm_field(client, candidate.urn, entity, field_name, on_event=on_event)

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
    platform_hint: str | None = None,
    on_event: Callable[[str], None] | None = None,
) -> ResolvedAsset | DisambiguationRequired:
    """Spec 02 entrypoint. Calls DataHub MCP tools `search`, `get_entities`,
    and `list_schema_fields` only (docs/specs/00-datahub-tool-mapping.md).

    `platform_hint` (from intent_parser.extract_platform_hint, e.g. "dbt" in
    "...the order details table of dbt") only ever narrows an otherwise-tied
    exact-match set down to a single candidate; it never filters candidates
    the name-matching wouldn't have surfaced anyway, so an irrelevant or
    wrong hint just falls through to the normal disambiguation/collapse
    behavior below rather than hiding a real match."""
    settings = settings or Settings()

    if on_event:
        on_event(f'Calling search("{target_asset_text}")…')
    search_results = await client.search(
        f"/q {target_asset_text}", filter="entity_type = dataset", num_results=10
    )
    candidates = score_candidates(search_results, target_asset_text)
    if on_event:
        on_event(f"search → {len(candidates)} candidate(s) scored")

    if on_event:
        on_event(
            f"Resolving platform… (hint: {platform_hint})"
            if platform_hint
            else "Resolving platform… (no hint in input, inferring from top candidate)"
        )

    if platform_hint:
        exact = [c for c in candidates if c.match_confidence == 1.0]
        hinted = [c for c in exact if platform_of(c.urn) == platform_hint]
        if len(hinted) == 1:
            if on_event:
                on_event(f"Platform resolved via hint: {platform_hint}")
            return await resolve_from_candidate(hinted[0], field_name, client, on_event=on_event)

    winner, all_candidates = collapse_by_platform_priority(
        candidates, settings.platform_priority, threshold=AUTO_RESOLVE_THRESHOLD
    )

    if winner is None:
        return DisambiguationRequired(
            candidates=all_candidates[:10],
            message=_disambiguation_message(target_asset_text, all_candidates),
        )

    if on_event:
        on_event(f"Platform resolved: {platform_of(winner.urn) or 'unknown'}")
    return await resolve_from_candidate(winner, field_name, client, on_event=on_event)
