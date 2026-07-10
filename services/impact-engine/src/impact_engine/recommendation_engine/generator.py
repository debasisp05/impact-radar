from typing import Callable, Literal

from impact_engine.impact_engine.models import DownstreamAsset
from impact_engine.recommendation_engine.models import Recommendation

ChangeType = Literal["rename_column", "drop_column", "deprecate_dataset"]
Tier = Literal["Low", "Medium", "High"]

# "Should scale... a High case should surface a phased/delayed-cutover
# recommendation; a Low case can be shorter" — spec gives no Medium rule, so
# Medium is treated the same as High for this trigger (see plan section 6).
_TIERS_THAT_SCALE_UP = ("Medium", "High")


def _names(assets: list[DownstreamAsset], limit: int = 5) -> str:
    names = [a.name for a in assets[:limit]]
    if len(assets) > limit:
        names.append(f"and {len(assets) - limit} more")
    return ", ".join(names)


def _rename_recommendations(
    tier: Tier,
    downstream_assets: list[DownstreamAsset],
    resolved_asset_name: str,
    field_name: str | None,
    new_field_name: str | None,
    on_event: Callable[[str], None] | None = None,
) -> list[Recommendation]:
    total = len(downstream_assets)
    business_facing = [a for a in downstream_assets if a.is_business_facing]
    field = field_name or "the column"
    new_field = new_field_name or "the new column"

    recs = [
        Recommendation(
            action=f"Dual-write `{new_field}` alongside `{field}` for a transition period "
            f"before removing `{field}`",
            rationale=f"{total} downstream asset(s) currently depend on `{resolved_asset_name}."
            f"{field}`; an alias/dual-write period avoids breaking them on cutover.",
        ),
        Recommendation(
            action=f"Notify the owners of `{resolved_asset_name}` and get sign-off before renaming",
            rationale=f"{total} downstream asset(s) are affected by this rename and need "
            "owner awareness before it ships.",
        ),
    ]

    if business_facing:
        if on_event:
            on_event(f"Rule: dashboard/report validation triggered — {len(business_facing)} business-facing asset(s)")
        recs.append(
            Recommendation(
                action="Verify dashboard/report field mappings after the rename",
                rationale=f"{len(business_facing)} business-facing asset(s) reference this "
                f"data: {_names(business_facing)}.",
            )
        )

    if tier in _TIERS_THAT_SCALE_UP:
        if on_event:
            on_event(f"Rule: phased-cutover recommendation triggered — tier={tier}")
        recs.append(
            Recommendation(
                action=f"Delay the hard cutover (removing `{field}`) until validation completes; "
                "use a phased rollout",
                rationale=f"Risk tier is {tier} with {len(business_facing)} business-facing "
                f"asset(s) among {total} downstream asset(s) — a hard, immediate cutover risks "
                "breaking them.",
            )
        )

    return recs


def _drop_column_recommendations(
    tier: Tier,
    downstream_assets: list[DownstreamAsset],
    resolved_asset_name: str,
    field_name: str | None,
    on_event: Callable[[str], None] | None = None,
) -> list[Recommendation]:
    total = len(downstream_assets)
    business_facing = [a for a in downstream_assets if a.is_business_facing]
    jobs = [a for a in downstream_assets if a.entity_type == "job"]
    field = field_name or "the column"

    recs = [
        Recommendation(
            action=f"Notify the owners of `{resolved_asset_name}` before dropping `{field}`",
            rationale=f"{total} downstream asset(s) are affected by this drop and need "
            "owner awareness before it ships.",
        ),
        Recommendation(
            action=f"Confirm no downstream pipeline or job still reads `{field}` before removal",
            rationale=(
                f"{len(jobs)} downstream pipeline job(s) ({_names(jobs)}) are in the blast "
                "radius and could break silently."
                if jobs
                else f"{total} downstream asset(s) are in the blast radius; none are pipeline "
                "jobs, but consumers should still be confirmed clear before removal."
            ),
        ),
    ]

    if business_facing:
        if on_event:
            on_event(f"Rule: deprecation-window recommendation triggered — {len(business_facing)} business-facing asset(s)")
        recs.append(
            Recommendation(
                action=f"Introduce a deprecation window before dropping `{field}`",
                rationale=f"{len(business_facing)} business-facing asset(s) depend on this "
                f"data: {_names(business_facing)}.",
            )
        )

    if tier in _TIERS_THAT_SCALE_UP:
        if on_event:
            on_event(f"Rule: phased-drop recommendation triggered — tier={tier}")
        recs.append(
            Recommendation(
                action=f"Phase the drop: mark `{field}` deprecated first, remove it in a follow-up release",
                rationale=f"Risk tier is {tier} with {total} downstream asset(s) affected — "
                "an immediate drop risks breaking them.",
            )
        )

    return recs


def _deprecate_dataset_recommendations(
    tier: Tier,
    downstream_assets: list[DownstreamAsset],
    resolved_asset_name: str,
    on_event: Callable[[str], None] | None = None,
) -> list[Recommendation]:
    total = len(downstream_assets)
    business_facing = [a for a in downstream_assets if a.is_business_facing]

    recs = [
        Recommendation(
            action=f"Get stakeholder/owner sign-off before deprecating `{resolved_asset_name}`",
            rationale=f"{total} downstream asset(s) depend on `{resolved_asset_name}` and "
            "need sign-off before deprecation proceeds.",
        ),
        Recommendation(
            action=f"Define a migration path for the {total} downstream consumer(s)",
            rationale=f"Downstream consumers include: {_names(downstream_assets)}.",
        ),
        Recommendation(
            action="Communicate a sunset timeline to all downstream owners",
            rationale=(
                f"{len(business_facing)} business-facing asset(s) ({_names(business_facing)}) "
                "need advance notice to migrate before the sunset date."
                if business_facing
                else f"{total} downstream asset(s) need advance notice to migrate before the "
                "sunset date."
            ),
        ),
    ]

    if tier in _TIERS_THAT_SCALE_UP:
        if on_event:
            on_event(f"Rule: phased-sunset recommendation triggered — tier={tier}")
        recs.append(
            Recommendation(
                action=f"Delay hard removal of `{resolved_asset_name}`; run a phased, read-only sunset period",
                rationale=f"Risk tier is {tier} with {total} downstream asset(s) affected — "
                "an immediate removal risks breaking them.",
            )
        )

    return recs


def generate_recommendations(
    change_type: ChangeType,
    tier: Tier,
    downstream_assets: list[DownstreamAsset],
    resolved_asset_name: str,
    field_name: str | None = None,
    new_field_name: str | None = None,
    on_event: Callable[[str], None] | None = None,
) -> list[Recommendation]:
    """Spec 05 entrypoint. Calls no DataHub tool
    (docs/specs/00-datahub-tool-mapping.md: "none directly") and no LLM —
    deterministic, tailored per change_type and scaled by tier."""
    if on_event:
        on_event(f"Building recommendations for {change_type} (tier={tier})…")
    if change_type == "rename_column":
        return _rename_recommendations(
            tier, downstream_assets, resolved_asset_name, field_name, new_field_name, on_event=on_event
        )
    if change_type == "drop_column":
        return _drop_column_recommendations(
            tier, downstream_assets, resolved_asset_name, field_name, on_event=on_event
        )
    return _deprecate_dataset_recommendations(tier, downstream_assets, resolved_asset_name, on_event=on_event)
