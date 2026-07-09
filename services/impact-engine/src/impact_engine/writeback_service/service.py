from datetime import datetime, timezone

from impact_engine.asset_resolver.models import ResolvedAsset
from impact_engine.datahub_client import DataHubClient
from impact_engine.impact_engine.models import ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.risk_engine.models import RiskResult
from impact_engine.writeback_service.models import WriteBackResult

# See docs/specs/06-writeback-service.md and the deviation note in
# datahub_client.py's add_structured_properties docstring: no seeded
# structured property fits a planned-change record, and this MCP tool
# surface has no "define a new structured property" tool.
#
# add_tags was also tried and dropped: live-verified against this seeded
# instance, DataHub's batchAddTags rejects any tag URN that doesn't already
# exist as a Tag entity ("Urn does not exist") — tags are not auto-vivified
# here. None of the 6 seeded tags (Authoritative Source, No Sample Values,
# PII_Data, __default_high_queries, __default_large_table, ecommerce) fit a
# planned-change note, and there's no MCP tool to define a new tag either.
# So update_description (append) is the only mechanism actually used —
# reliably available with no pre-provisioning required.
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


def compose_note(
    intent: ParsedIntent,
    resolved_asset: ResolvedAsset,
    risk: RiskResult,
    impact: ImpactResult,
) -> str:
    """Human-readable planned-change note — this is the actual content
    persisted into DataHub, per docs/specs/06-writeback-service.md."""
    analyzed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return (
        f"[Impact Radar] Planned change: {_change_description(intent)} on "
        f"{resolved_asset.name}. Analyzed {analyzed_at}. Risk: {risk.tier} "
        f"({risk.reasons[0] if risk.reasons else 'no signals recorded'}). "
        f"Impact: {_key_downstream_impact(impact)}."
    )


async def write_back(
    intent: ParsedIntent,
    resolved_asset: ResolvedAsset,
    risk: RiskResult,
    impact: ImpactResult,
    client: DataHubClient,
) -> WriteBackResult:
    """Spec 06 entrypoint. Calls the DataHub MCP mutation tool
    `update_description` only — see the module-level note above for why
    `add_structured_properties`/`add_tags` were tried and dropped. Only
    invoked after explicit user confirmation on screen 4 (enforced by the
    API layer, not here)."""
    note = compose_note(intent, resolved_asset, risk, impact)

    try:
        await client.update_description(
            entity_urn=resolved_asset.urn, description=note, operation="append"
        )
    except Exception as exc:  # noqa: BLE001 - surfaced to the caller, not swallowed
        return WriteBackResult(
            success=False,
            urn=resolved_asset.urn,
            applied_as="",
            summary=f"Write-back failed for {resolved_asset.name}.",
            error=f"update_description failed: {exc}",
        )

    summary = (
        f"Planned {_change_description(intent)} recorded on {resolved_asset.name} "
        f"({risk.tier} risk). Persisted via: description."
    )
    return WriteBackResult(
        success=True,
        urn=resolved_asset.urn,
        applied_as="description",
        summary=summary,
        error=None,
    )
