from typing import Callable

from impact_engine.impact_engine.models import DownstreamAsset, Graph, GraphNode
from impact_engine.risk_engine.models import RiskResult

# Owned thresholds — docs/specs/04-risk-engine.md gives no numbers, only the
# PRD's illustrative wording. See the plan's "Ambiguities flagged" section.
LOW_MAX_DOWNSTREAM = 2  # PRD: "1-2 downstream assets" (Low), taken verbatim
MEDIUM_MIN_DOWNSTREAM = 3  # "several" starts where Low's explicit range ends
HIGH_MIN_BUSINESS_FACING = 2  # "multiple business-facing assets" = 2+
HIGH_BROAD_FOOTPRINT = 15  # well above "several", well below the demo's 41


def _names(assets: list[DownstreamAsset], limit: int = 5) -> str:
    names = [a.name for a in assets[:limit]]
    if len(assets) > limit:
        names.append(f"and {len(assets) - limit} more")
    return ", ".join(names)


def assess_risk(
    downstream_assets: list[DownstreamAsset],
    owners_present: bool,
    field_name: str | None = None,
    on_event: Callable[[str], None] | None = None,
) -> RiskResult:
    """Spec 04 entrypoint. Pure function, no DataHub tool calls — per
    docs/specs/00-datahub-tool-mapping.md, risk engine calls no DataHub tool
    directly, and no LLM is used in this scoring path.

    `on_event`, if given, is called once per signal as it's evaluated —
    there's no external call to narrate here (it's deterministic code), so
    this surfaces the actual reasoning steps instead, mirroring how the
    write-back agent narrates its tool calls."""
    total = len(downstream_assets)

    if on_event:
        on_event("Checking downstream business-facing assets…")
    business_facing = [a for a in downstream_assets if a.is_business_facing]
    if on_event:
        on_event(f"{len(business_facing)} business-facing asset(s) found")

    if on_event:
        on_event("Checking downstream pipeline jobs…")
    jobs = [a for a in downstream_assets if a.entity_type == "job"]
    if on_event:
        on_event(f"{len(jobs)} pipeline job(s) found")

    if on_event:
        on_event("Checking source asset ownership…")
    confirmed = [a for a in downstream_assets if a.column_level_confirmed]
    if on_event:
        on_event(f"Ownership metadata {'present' if owners_present else 'missing'}")

    if field_name and on_event:
        on_event(f"Checking column-level lineage confirmation for '{field_name}'…")
        on_event(f"{len(confirmed)} of {total} downstream asset(s) confirmed")

    reasons: list[str] = []

    if business_facing:
        reasons.append(
            f"{len(business_facing)} downstream business-facing asset(s) "
            f"(dashboards/charts): {_names(business_facing)}"
        )
    if jobs:
        reasons.append(f"{len(jobs)} downstream pipeline job(s) affected: {_names(jobs)}")
    if not owners_present:
        reasons.append("source asset has no owner metadata on record")

    if business_facing and len(business_facing) >= HIGH_MIN_BUSINESS_FACING:
        tier = "High"
    elif business_facing and not owners_present:
        tier = "High"
    elif total >= HIGH_BROAD_FOOTPRINT:
        tier = "High"
        reasons.append(f"broad downstream footprint: {total} downstream assets")
    elif total >= MEDIUM_MIN_DOWNSTREAM or jobs or business_facing or not owners_present:
        tier = "Medium"
        if total >= MEDIUM_MIN_DOWNSTREAM:
            reasons.append(f"{total} downstream assets affected")
    else:
        tier = "Low"
        reasons.append(
            f"only {total} downstream asset(s), ownership present on the source "
            "asset, no dashboards/charts impacted"
        )

    if field_name:
        if confirmed:
            reasons.append(
                f"column-level lineage confirms a direct link on {len(confirmed)} "
                f"of {total} downstream assets (higher confidence)"
            )
        else:
            reasons.append(
                "column-level lineage found no confirmed direct links for "
                f"'{field_name}' — treated as unconfirmed, not unaffected, given "
                "known under-reporting in this seed data"
            )

    if on_event:
        on_event(f"Risk tier computed: {tier}")

    return RiskResult(tier=tier, reasons=reasons)


# A pipeline job 1-2 hops from the changed asset has a fairly direct
# dependency on it; the same job 3+ hops away is buffered by intermediate
# transformations that could absorb or reshape the change before it gets
# there, so it's flagged lower. This is deliberately NOT applied to
# dashboards/charts: end-user visibility doesn't diminish with hop count the
# way pipeline-breakage certainty does — confirmed against the live seeded
# orders graph, where every dashboard/chart sits at hop 7+ (see
# impact-radar-datahub-live-facts memory / tests/fixtures), so a
# distance-based downgrade there would silently regress the canonical demo's
# graph to show "medium" on business-facing assets despite an overall High
# tier. Datasets are unaffected by hop distance for the same non-goal
# reason: this refines severity within a type, it doesn't invent new
# business-facing risk.
NEAR_HOP_THRESHOLD = 2


def assign_node_risk_colors(
    graph: Graph, root_urn: str, downstream_assets: list[DownstreamAsset]
) -> Graph:
    """Spec 03/04 boundary: impact_engine compiles the raw graph with every
    node defaulted to risk_color="neutral"; this function fills in the real
    per-node color. Mirrors the same three signal categories assess_risk
    uses (business-facing/job/dataset) — see the plan's "Ambiguities
    flagged" section, spec 04 doesn't define per-node rules explicitly.

    hop_distance (from downstream_assets, joined by urn) refines job
    severity only — see NEAR_HOP_THRESHOLD above. A node with no matching
    downstream asset (shouldn't happen — every non-root graph node is built
    from downstream_assets in impact_engine/compiler.py) is treated as far
    rather than raising an error, since this is display-only.
    """
    hop_by_urn = {a.urn: a.hop_distance for a in downstream_assets}

    def _color(node: GraphNode) -> str:
        if node.id == root_urn:
            return "neutral"
        if node.entity_type in ("dashboard", "chart"):
            return "high"
        if node.entity_type == "job":
            hop = hop_by_urn.get(node.id)
            near = hop is not None and hop <= NEAR_HOP_THRESHOLD
            return "medium" if near else "low"
        return "low"

    colored_nodes = [node.model_copy(update={"risk_color": _color(node)}) for node in graph.nodes]
    return Graph(nodes=colored_nodes, edges=graph.edges)
