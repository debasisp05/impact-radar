"""Composes the deterministic pipeline (intent -> resolve -> impact -> risk
-> recommendations) that no existing module wires end-to-end on its own —
see the plan's "Cross-cutting notes" from the exploration phase. Each of the
three functions here is the async entrypoint for one contract endpoint."""

from typing import Callable

from impact_engine.api.errors import AnalysisNotFoundError
from impact_engine.api.schemas import (
    ChangeAnalysisOut,
    DisambiguationRequiredOut,
    EventsResponseOut,
    LogEventOut,
    to_change_analysis_out,
)
from impact_engine.api.store import AnalysisStore, StoredAnalysis
from impact_engine.asset_resolver.models import DisambiguationRequired, ResolvedAsset
from impact_engine.asset_resolver.resolver import resolve_asset, resolve_from_candidate
from impact_engine.asset_resolver.scoring import AUTO_RESOLVE_THRESHOLD
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.compiler import compile_impact
from impact_engine.intent_parser.parser import extract_platform_hint, parse_intent
from impact_engine.recommendation_engine import generate_recommendations
from impact_engine.risk_engine.scoring import assess_risk, assign_node_risk_colors
from impact_engine.writeback_service.models import WriteBackResult
from impact_engine.writeback_service.service import write_back as _write_back


def _log(store: AnalysisStore, analysis_id: str, stage: str) -> Callable[[str], None]:
    """Binds a stage-scoped `on_event` callback for the granular threading
    into resolver.py/compiler.py/risk_engine/recommendation_engine — matches
    the single-string-arg shape those modules (and writeback_service/agent.py)
    already expect."""
    return lambda message: store.append_event(analysis_id, stage, message)


def _build_confidence_note(record: StoredAnalysis) -> str | None:
    """Nice-to-have per contracts/impact-api.yaml's ChangeAnalysis.confidence_note
    docstring. Not specified further by any spec — see the plan's Ambiguities
    section. Surfaces the first metadata-coverage gap found, in priority order:
    low match confidence, missing ownership, unconfirmed column-level lineage."""
    resolved = record.resolved_asset
    assert resolved is not None

    if resolved.match_confidence < AUTO_RESOLVE_THRESHOLD:
        return (
            f"Match confidence is {resolved.match_confidence:.0%} — resolved via manual "
            "disambiguation, not an automatic high-confidence match."
        )
    if not resolved.owners:
        return "No ownership metadata is recorded for this asset, which may affect coordination."
    if record.intent.field_name and record.impact is not None:
        if not any(a.column_level_confirmed for a in record.impact.downstream_assets):
            return (
                f"Column-level lineage for '{record.intent.field_name}' is unconfirmed on all "
                "downstream assets — table-level impact is shown; unconfirmed does not mean "
                "unaffected."
            )
    return None


async def _finish_analysis(
    record: StoredAnalysis,
    resolved_asset: ResolvedAsset,
    client: DataHubClient,
    settings: Settings,
    store: AnalysisStore,
) -> None:
    """Shared tail for both run_change_request's auto-resolve path and
    run_resolve_candidate: impact -> risk -> graph coloring -> recommendations
    -> confidence note, all written onto `record` in place. Emits an
    execution-log event around each stage for the real-time log pane."""
    record.resolved_asset = resolved_asset

    store.append_event(record.analysis_id, "impact", "Compiling downstream impact…")
    impact = await compile_impact(
        resolved_asset.urn,
        resolved_asset.name,
        record.intent.field_name,
        client,
        settings,
        on_event=_log(store, record.analysis_id, "impact"),
    )
    store.append_event(
        record.analysis_id, "impact", f"{impact.total_downstream_count} downstream asset(s) found"
    )

    store.append_event(record.analysis_id, "risk", "Assessing risk…")
    risk = assess_risk(
        impact.downstream_assets,
        owners_present=bool(resolved_asset.owners),
        field_name=record.intent.field_name,
        on_event=_log(store, record.analysis_id, "risk"),
    )
    reason = risk.reasons[0] if risk.reasons else "no signals recorded"
    store.append_event(record.analysis_id, "risk", f"Risk: {risk.tier} — {reason}")

    impact.graph = assign_node_risk_colors(
        impact.graph, root_urn=resolved_asset.urn, downstream_assets=impact.downstream_assets
    )

    store.append_event(record.analysis_id, "recommendations", "Generating recommendations…")
    recommendations = generate_recommendations(
        record.intent.change_type,
        risk.tier,
        impact.downstream_assets,
        resolved_asset.name,
        field_name=record.intent.field_name,
        new_field_name=record.intent.new_field_name,
        on_event=_log(store, record.analysis_id, "recommendations"),
    )
    store.append_event(
        record.analysis_id, "recommendations", f"{len(recommendations)} recommendation(s) generated"
    )

    record.impact = impact
    record.risk = risk
    record.recommendations = recommendations
    record.confidence_note = _build_confidence_note(record)


async def run_change_request(
    text: str,
    client: DataHubClient,
    settings: Settings,
    store: AnalysisStore,
) -> ChangeAnalysisOut | DisambiguationRequiredOut:
    """POST /api/change-request. Lets UnsupportedChangeTypeError (intent
    parser) and FieldNotFoundError (asset resolver) propagate — api/app.py
    maps both to 422."""
    intent = parse_intent(text)
    platform_hint = extract_platform_hint(text)
    record = store.create(intent)
    store.append_event(record.analysis_id, "intent", f"Intent parsed: {intent.change_type} on {intent.target_asset_text}")
    if platform_hint:
        store.append_event(record.analysis_id, "intent", f"Platform hint detected: {platform_hint}")

    store.append_event(record.analysis_id, "resolve", "Resolving asset…")
    resolution: ResolvedAsset | DisambiguationRequired = await resolve_asset(
        intent.target_asset_text,
        intent.field_name,
        client,
        settings,
        platform_hint=platform_hint,
        on_event=_log(store, record.analysis_id, "resolve"),
    )

    if isinstance(resolution, DisambiguationRequired):
        record.pending_candidates = resolution.candidates
        store.append_event(
            record.analysis_id,
            "resolve",
            f"{len(resolution.candidates)} candidate asset(s) found — disambiguation required",
        )
        return DisambiguationRequiredOut(
            analysis_id=record.analysis_id,
            candidates=resolution.candidates,
            message=resolution.message,
        )

    store.append_event(
        record.analysis_id,
        "resolve",
        f"Resolved {resolution.name} (confidence {resolution.match_confidence:.0%})",
    )
    await _finish_analysis(record, resolution, client, settings, store)
    return to_change_analysis_out(record)


async def run_resolve_candidate(
    analysis_id: str,
    urn: str,
    client: DataHubClient,
    settings: Settings,
    store: AnalysisStore,
) -> ChangeAnalysisOut:
    """POST /api/change-request/{analysis_id}/resolve-candidate."""
    record = store.get(analysis_id)
    if record is None or not record.pending_candidates:
        raise AnalysisNotFoundError(analysis_id)

    chosen = next((c for c in record.pending_candidates if c.urn == urn), None)
    if chosen is None:
        raise AnalysisNotFoundError(analysis_id)

    store.append_event(analysis_id, "resolve", f"Selected candidate: {chosen.name}")
    resolved_asset = await resolve_from_candidate(
        chosen, record.intent.field_name, client, on_event=_log(store, analysis_id, "resolve")
    )
    await _finish_analysis(record, resolved_asset, client, settings, store)
    return to_change_analysis_out(record)


async def run_write_back(
    analysis_id: str,
    client: DataHubClient,
    store: AnalysisStore,
) -> WriteBackResult:
    """POST /api/change-request/{analysis_id}/write-back. Only ever called
    on the user's explicit confirmation — enforced by the frontend never
    firing this request automatically, not by anything in this function."""
    record = store.get(analysis_id)
    if record is None or record.resolved_asset is None or record.impact is None or record.risk is None:
        raise AnalysisNotFoundError(analysis_id)

    def emit(stage: str, message: str) -> None:
        store.append_event(analysis_id, stage, message)

    return await _write_back(record.intent, record.resolved_asset, record.risk, record.impact, client, on_event=emit)


def get_events(analysis_id: str, since: int, store: AnalysisStore) -> EventsResponseOut:
    """GET /api/change-request/{analysis_id}/events. Additive endpoint (see
    contracts/impact-api.yaml) powering the frontend's real-time execution-log
    pane. Polled with `since=<last seq seen>` for incremental fetches."""
    if store.get(analysis_id) is None:
        raise AnalysisNotFoundError(analysis_id)

    events = store.get_events(analysis_id, since=since)
    next_since = events[-1].seq if events else since
    return EventsResponseOut(
        events=[LogEventOut(seq=e.seq, ts=e.ts, stage=e.stage, message=e.message) for e in events],
        next_since=next_since,
    )
