"""Write-back service (docs/specs/06-writeback-service.md).

Persists a planned-change record into DataHub two ways by driving the real
datahub-enrich skill as a Claude Agent SDK run (writeback_service/agent.py):
an appended description note (update_description) and a standalone analysis
document (save_document). Follows the skill's propose-diff-then-confirm
workflow. The user's confirmation is the upstream UI click that triggers
POST /write-back → run_write_back → this function; the agent never runs
before it (see the plan's confirmation-gate note).

Success is NOT taken on the agent's word for either mechanism. The
description note is checked via a get_entities before/after diff; the
document is checked via an independent search_documents call keyed on the
same unique change_ref — the same "verify by actually checking" principle
applied to both.

save_document was added as a second mechanism (not just update_description)
after checking add_tags/add_structured_properties against the seeded
instance: both require a pre-existing tag/structured-property definition
that doesn't fit a free-text planned-change note, and no MCP tool defines
new ones (see datahub_client.py's add_structured_properties docstring).
save_document creates a standalone entity and needs no such pre-registration,
so it's the mechanism that actually closes the "write back more than one
thing" gap without hitting that wall.

The analysis document is also related (save_document's `related_assets`) to
the closest business-facing downstream assets, not just the source asset
(_top_downstream_targets), so the blast radius carries visible context, not
just the changed asset. This started as a plan to leave a short
update_description note on each downstream asset too, like the source gets —
but that's not possible: DataHub's updateDescription mutation only supports
dataset/schemaField resource types and errors outright ("Unsupported
resource type") on dashboard/chart, which is exactly what
_top_downstream_targets selects (business-facing = dashboard/chart by this
codebase's own definition). save_document's related_assets has no such
restriction — live-verified against a real chart entity — so that's the
mechanism used instead, verified independently via each downstream asset's
own relatedDocuments aspect (get_entities), the same field
api/catalog.py's _doc_links_of already reads for the asset-detail endpoint.

This lives in the write-back path specifically because it has a generous
latency budget; the equivalent idea for the *analysis* path (fetching
per-asset ownership to refine risk coloring) was live-timed at 1.6-2.7s for a
batched get_entities call and explicitly dropped as too risky against the
10s analysis budget — see the plan's Improvement 2b note.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.models import DownstreamAsset, ImpactResult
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


def _report_title(intent: ParsedIntent, resolved_asset: ResolvedAsset, change_ref: str) -> str:
    """save_document's title — carries change_ref too so verification can key
    on it via search_documents even before the (unindexed-for-search) content
    is considered, and so a human browsing DataHub's document list can tell
    two runs apart at a glance."""
    return f"Impact Radar: {_change_description(intent)} on {resolved_asset.name} (ref:{change_ref})"


def compose_report(
    intent: ParsedIntent,
    resolved_asset: ResolvedAsset,
    risk: RiskResult,
    impact: ImpactResult,
    change_ref: str,
) -> str:
    """Full markdown analysis report — the content persisted via
    save_document, alongside the short compose_note persisted via
    update_description. These are deliberately redundant: the description
    note is a quick inline flag on the asset itself, this document is the
    durable, browsable full record (resolved asset, risk reasons, complete
    downstream footprint) — closer to what a human would want to open and
    read later than a one-line description append can hold."""
    analyzed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        f"# Impact Radar Analysis (ref:{change_ref})",
        "",
        f"**Change:** {_change_description(intent)}",
        f"**Asset:** {resolved_asset.name} (`{resolved_asset.urn}`)",
        f"**Analyzed:** {analyzed_at}",
        f"**Risk tier:** {risk.tier}",
        "",
        "## Risk reasons",
    ]
    lines += [f"- {r}" for r in risk.reasons] if risk.reasons else ["- no signals recorded"]
    lines += [
        "",
        "## Downstream impact",
        f"{impact.total_downstream_count} downstream asset(s) total.",
    ]
    if impact.downstream_assets:
        lines += ["", "| Asset | Type | Hops | Business-facing |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {a.name} | {a.entity_type} | {a.hop_distance} | {'yes' if a.is_business_facing else 'no'} |"
            for a in impact.downstream_assets
        ]
    return "\n".join(lines)


async def _verify_document_persisted(
    client: DataHubClient, change_ref: str, attempts: int = 6, delay_seconds: float = 1.5
) -> bool:
    """Independent check that save_document's write actually landed — via
    search_documents, not the agent's own claim. change_ref is a random hex
    id embedded in the document title (see _report_title), so a keyword
    search on it is effectively unambiguous. search_documents hits the
    search index rather than primary storage (unlike get_entities), so this
    retries to tolerate indexing lag instead of failing on a merely-not-yet-
    indexed read — live-verified on the seeded instance to typically land on
    the first attempt when run in isolation, but observed to occasionally
    need longer under load (e.g. back-to-back with other live tests), so the
    budget here (up to ~9s) is generous — write-back already runs outside
    the 10s analysis-path budget, so this is cheap insurance against a false
    failure, not a real cost."""
    for attempt in range(attempts):
        result = await client.search_documents(query=change_ref)
        if result.get("total", 0) > 0:
            return True
        if attempt < attempts - 1:
            await asyncio.sleep(delay_seconds)
    return False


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


# How many downstream assets the analysis document also gets related to,
# beyond the source asset itself. Kept small: write-back has a generous
# latency budget (unlike the 10s analysis path — live-measured to matter a
# lot, see the plan's 2b timing data), but each extra target is still an
# extra name in the related_assets list, and the point is to flag the assets
# someone would actually notice broke, not to touch everything in the blast
# radius.
_MAX_DOWNSTREAM_WRITE_BACK_TARGETS = 3


def _top_downstream_targets(
    impact: ImpactResult, limit: int = _MAX_DOWNSTREAM_WRITE_BACK_TARGETS
) -> list[DownstreamAsset]:
    """The downstream assets the analysis document also gets related to,
    beyond the source asset — the closest `limit` business-facing assets
    (dashboards/charts), since those are the ones a consumer would actually
    notice broke. Empty if there are no business-facing downstream assets —
    write-back then just does the source-asset mechanisms, same as before
    this improvement existed."""
    business_facing = [a for a in impact.downstream_assets if a.is_business_facing]
    return sorted(business_facing, key=lambda a: a.hop_distance)[:limit]


async def _verify_downstream_links(
    client: DataHubClient,
    downstream_urns: list[str],
    change_ref: str,
    attempts: int = 3,
    delay_seconds: float = 0.5,
) -> int:
    """Independent check of how many downstream targets the analysis
    document actually got related to — via each target's own
    relatedDocuments aspect (get_entities), the same field
    api/catalog.py's _doc_links_of already reads for the asset-detail
    endpoint — not the agent's own claim. get_entities is generally primary
    storage, not a search index, but the MCP server logs
    "Default view application ENABLED (cache TTL: 5 minutes)" and this was
    live-observed to serve a stale (pre-mutation) relatedDocuments read
    immediately after save_document — confirmed on the seeded instance to be
    a genuinely multi-minute propagation delay, not a sub-second one: a
    freshly-saved document's own run reliably does NOT show up within a few
    retries, even though the underlying relate did persist (verified by
    finding it, along with several PRIOR runs' equivalents, minutes later).
    The short retry here is therefore only cheap best-effort insurance for
    the rare fast case, not a real fix — write_back deliberately does NOT
    claim "downstream document link" in applied_as unless this actually
    observes it within budget, so the reported result stays honest (an
    unclaimed mechanism here doesn't mean it failed, just that it couldn't
    be confirmed in time — same "don't claim what you can't verify"
    principle as everything else in this module, just resolved conservatively
    instead of blocking the response for minutes). Returns as soon as an
    attempt finds the full count (every downstream target linked), or the
    last read's count after exhausting attempts."""
    if not downstream_urns:
        return 0

    async def _count_once() -> int:
        entities = await client.get_entities(downstream_urns)
        count = 0
        for entity in entities:
            docs = (entity.get("relatedDocuments") or {}).get("documents") or []
            if any(change_ref in ((d.get("info") or {}).get("title") or "") for d in docs):
                count += 1
        return count

    last = 0
    for attempt in range(attempts):
        last = await _count_once()
        if last >= len(downstream_urns):
            return last
        if attempt < attempts - 1:
            await asyncio.sleep(delay_seconds)
    return last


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

    Beyond the source asset's own description note + document, the analysis
    document is also related (save_document's related_assets) to the closest
    business-facing downstream assets (_top_downstream_targets) — the ones a
    consumer would actually notice broke — so the blast radius carries
    visible context, not just the changed asset. Verified the same
    don't-trust-the-agent way, via each downstream asset's own
    relatedDocuments aspect.

    If given, `on_event(stage, message)` feeds the real-time execution-log
    pane — called around the before/after snapshots here, and per-turn from
    inside run_enrich_agent for the agent's own tool-call activity."""
    change_ref = new_change_ref()
    note = compose_note(intent, resolved_asset, risk, impact, change_ref)
    report_title = _report_title(intent, resolved_asset, change_ref)
    report_content = compose_report(intent, resolved_asset, risk, impact, change_ref)
    urn = resolved_asset.urn

    downstream_urns = [a.urn for a in _top_downstream_targets(impact)]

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
        await run_enrich_agent(
            urn, note, report_title, report_content, downstream_urns, client.settings, on_event=emit
        )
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

    emit("Verifying analysis document persisted…")
    try:
        document_saved = await _verify_document_persisted(client, change_ref)
    except Exception as exc:  # noqa: BLE001 - document check is best-effort, not fatal
        emit(f"Could not verify analysis document: {exc}")
        document_saved = False
    if document_saved:
        applied.append("document")

    if downstream_urns:
        emit(f"Verifying document linked to {len(downstream_urns)} downstream asset(s)…")
        try:
            downstream_linked = await _verify_downstream_links(client, downstream_urns, change_ref)
        except Exception as exc:  # noqa: BLE001 - best-effort, not fatal
            emit(f"Could not verify downstream document links: {exc}")
            downstream_linked = 0
        emit(f"Document linked to {downstream_linked}/{len(downstream_urns)} downstream asset(s)")
        if downstream_linked:
            applied.append(f"downstream document link ({downstream_linked}/{len(downstream_urns)} asset(s))")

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
