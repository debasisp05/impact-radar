"""Write-back service (docs/specs/06-writeback-service.md).

Persists a planned-change note into DataHub by driving the real datahub-enrich
skill as a Claude Agent SDK run (writeback_service/agent.py), following the
skill's propose-diff-then-confirm workflow. The user's confirmation is the
upstream UI click that triggers POST /write-back → run_write_back → this
function; the agent never runs before it (see the plan's confirmation-gate
note).

Success is NOT taken on the agent's word. We snapshot the entity via
get_entities before and after the agent runs and diff the two to determine
what actually persisted — the most literal reading of AC1's "verify by
actually checking, not by trusting the write-back call's return value alone."
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.models import ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.risk_engine.models import RiskResult
from impact_engine.writeback_service.agent import WriteBackAgentError, run_enrich_agent
from impact_engine.writeback_service.models import WriteBackResult

logger = logging.getLogger(__name__)

# Stable prefix emitted by compose_note; used to detect a newly-appended note
# in the entity's description regardless of prior notes or timestamp values.
_NOTE_MARKER = "[Impact Radar]"

_CHANGE_DESCRIPTIONS = {
    "rename_column": lambda intent: f"rename {intent.field_name} to {intent.new_field_name}",
    "drop_column": lambda intent: f"drop column {intent.field_name}",
    "deprecate_dataset": lambda intent: "deprecate this dataset",
}


def _change_description(intent: ParsedIntent) -> str:
    return _CHANGE_DESCRIPTIONS[intent.change_type](intent)


def _key_downstream_impact(impact: ImpactResult) -> str:
    business_facing = [a for a in impact.downstream_assets if a.is_business_facing]
    if business_facing:
        names = ", ".join(a.name for a in business_facing[:3])
        return f"{len(business_facing)} business-facing asset(s) downstream: {names}"
    if impact.downstream_assets:
        names = ", ".join(a.name for a in impact.downstream_assets[:3])
        return f"{impact.total_downstream_count} downstream asset(s): {names}"
    return "no downstream assets found"


def new_change_ref() -> str:
    """A short unique id stamped into each note. Lets verification find the
    exact note this run persisted (not just 'some Impact Radar note'), and
    makes every analysis an unmistakably distinct entry so the enrich agent
    can't treat it as a duplicate of an earlier note and skip the write."""
    return uuid.uuid4().hex[:8]


def compose_note(
    intent: ParsedIntent,
    resolved_asset: ResolvedAsset,
    risk: RiskResult,
    impact: ImpactResult,
    change_ref: str,
) -> str:
    """Human-readable planned-change note — the actual content persisted into
    DataHub, per docs/specs/06-writeback-service.md. Starts with _NOTE_MARKER
    and carries the unique `ref:` id used to verify the write landed."""
    analyzed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return (
        f"{_NOTE_MARKER} Planned change: {_change_description(intent)} on "
        f"{resolved_asset.name}. Analyzed {analyzed_at} (ref:{change_ref}). "
        f"Risk: {risk.tier} "
        f"({risk.reasons[0] if risk.reasons else 'no signals recorded'}). "
        f"Impact: {_key_downstream_impact(impact)}."
    )


# NOTE: mcp-server-datahub's get_entities truncates each description aspect to
# ~5000 chars. Write-back appends notes, so if this entity's editable
# description ever grows past that cap, the newest (end-appended) note falls
# outside the returned text and verification (which keys on the note's ref)
# can't see it — a false failure. In the curated demo the field holds one or a
# few short notes, well under the cap. If it accumulates enough notes to
# approach 5000 chars, reset the field (as was done once during development).
def _description_blob(entity: dict[str, Any]) -> str:
    """All description-bearing text on an entity's get_entities payload, joined
    so a note can be found no matter which description aspect it landed in."""
    parts: list[str] = []
    for aspect in ("editableProperties", "properties"):
        block = entity.get(aspect) or {}
        desc = block.get("description")
        if desc:
            parts.append(desc)
    return "\n".join(parts)


def _tag_urns(entity: dict[str, Any]) -> set[str]:
    tags = (entity.get("tags") or {}).get("tags") or []
    urns: set[str] = set()
    for t in tags:
        tag = t.get("tag")
        if isinstance(tag, dict):
            urn = tag.get("urn")
        else:
            urn = tag
        if urn:
            urns.add(urn)
    return urns


def _structured_props_repr(entity: dict[str, Any]) -> str:
    return json.dumps(entity.get("structuredProperties"), sort_keys=True)


def _detect_applied_mechanisms(
    before: dict[str, Any], after: dict[str, Any], change_ref: str
) -> list[str]:
    """Diff before/after get_entities payloads to see what actually persisted
    THIS run's note. Returns the mechanisms that changed (empty == nothing).

    Description detection keys on the unique `change_ref`, not a marker count:
    the MCP get_entities payload truncates a long description (~5000 chars), so
    counting notes is unreliable once the field is large — but the ref uniquely
    identifies this run's note and must not have been present before."""
    applied: list[str] = []

    if change_ref not in _description_blob(before) and change_ref in _description_blob(after):
        applied.append("description")

    if _tag_urns(after) - _tag_urns(before):
        applied.append("tag")

    if _structured_props_repr(after) != _structured_props_repr(before):
        applied.append("structured property")

    return applied


def _failure(urn: str, asset_name: str, error: str) -> WriteBackResult:
    return WriteBackResult(
        success=False,
        urn=urn,
        applied_as="",
        summary=f"Write-back failed for {asset_name}.",
        error=error,
    )


async def write_back(
    intent: ParsedIntent,
    resolved_asset: ResolvedAsset,
    risk: RiskResult,
    impact: ImpactResult,
    client: DataHubClient,
    on_event: Callable[[str, str], None] | None = None,
) -> WriteBackResult:
    """Spec 06 entrypoint. Drives the datahub-enrich agent (which calls the
    DataHub MCP mutation tools) and verifies the result with an independent
    get_entities diff. Only invoked after explicit user confirmation on
    screen 4 (enforced by the API layer, not here).

    If given, `on_event(stage, message)` feeds the real-time execution-log
    pane — called around the before/after snapshots here, and per-turn from
    inside run_enrich_agent for the agent's own tool-call activity."""
    change_ref = new_change_ref()
    note = compose_note(intent, resolved_asset, risk, impact, change_ref)
    urn = resolved_asset.urn

    def emit(message: str) -> None:
        if on_event:
            on_event("write-back", message)

    emit("Snapshotting entity before write-back…")
    try:
        before = await client.get_entities([urn])
    except Exception as exc:  # noqa: BLE001 - surfaced, not swallowed
        return _failure(urn, resolved_asset.name, f"could not read entity before write-back: {exc}")

    emit("Starting datahub-enrich agent…")
    try:
        await run_enrich_agent(urn, note, client.settings, on_event=emit)
    except WriteBackAgentError as exc:
        emit(f"Agent failed: {exc}")
        return _failure(urn, resolved_asset.name, str(exc))

    emit("Verifying change persisted…")
    try:
        after = await client.get_entities([urn])
    except Exception as exc:  # noqa: BLE001
        return _failure(urn, resolved_asset.name, f"could not verify entity after write-back: {exc}")

    if not before or not after:
        return _failure(urn, resolved_asset.name, "entity not found when verifying write-back")

    applied = _detect_applied_mechanisms(before[0], after[0], change_ref)
    if not applied:
        # Agent finished without error but nothing actually changed — treat as
        # failure rather than reporting a false success (AC3, AC1).
        emit("No metadata change detected — treating as failure")
        return _failure(
            urn,
            resolved_asset.name,
            "datahub-enrich agent completed but no metadata change was detected on the entity",
        )

    applied_as = ", ".join(applied)
    summary = (
        f"Planned {_change_description(intent)} recorded on {resolved_asset.name} "
        f"({risk.tier} risk). Persisted via: {applied_as}."
    )
    emit(f"Write-back succeeded — persisted via: {applied_as}")
    return WriteBackResult(
        success=True,
        urn=urn,
        applied_as=applied_as,
        summary=summary,
        error=None,
    )
