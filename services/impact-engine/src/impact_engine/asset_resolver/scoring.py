import re
from collections import defaultdict
from typing import Any

from impact_engine.asset_resolver.models import Candidate

# Auto-resolve only when a single candidate clears this confidence bar.
# Not specified by docs/specs/02-asset-resolver.md ("high-confidence
# candidate" has no numeric definition there) — an owned default.
AUTO_RESOLVE_THRESHOLD = 0.9

# Platforms treated as potential "siblings" of the same logical warehouse
# asset (a physical table represented across an ingestion pipeline) and
# therefore eligible to be collapsed into a single auto-resolve candidate
# when they share an exact name. BI/reporting-tool platforms are
# deliberately excluded: a PowerBI dataset or Looker view can share a name
# with its underlying table while still being a genuinely distinct asset
# (confirmed empirically — searching "order_details" returns the Snowflake
# table, a PowerBI dataset, AND a Looker view, all named "order_details";
# collapsing all three would silently hide a real ambiguity). DataHub's MCP
# tools don't expose true sibling/isPrimary data (see resolver.py), so this
# is a heuristic we own, not something read off the graph.
COLLAPSIBLE_PLATFORMS = {"postgres", "snowflake", "s3", "dbt"}

_PLATFORM_RE = re.compile(r"urn:li:dataPlatform:([^,]+)")


def platform_of(urn: str) -> str:
    match = _PLATFORM_RE.search(urn)
    return match.group(1) if match else ""


def score_candidates(search_results: dict[str, Any], target_asset_text: str) -> list[Candidate]:
    """Pure function: no DataHub calls. Scores raw `search` tool output
    against the target text. Field-name preference (per the spec's "prefer
    candidates whose schema includes that field") requires a network call
    and is applied by resolver.py, not here.
    """
    target_norm = target_asset_text.strip().lower()
    candidates = []
    for item in search_results.get("searchResults", []):
        entity = item["entity"]
        urn = entity["urn"]
        name = entity.get("properties", {}).get("name") or ""
        name_norm = name.strip().lower()

        if name_norm == target_norm:
            confidence = 1.0
        elif target_norm in name_norm or name_norm in target_norm:
            confidence = 0.7
        else:
            confidence = 0.4

        candidates.append(
            Candidate(urn=urn, name=name, entity_type="dataset", match_confidence=confidence)
        )

    candidates.sort(key=lambda c: c.match_confidence, reverse=True)
    return candidates


def collapse_by_platform_priority(
    candidates: list[Candidate],
    priority: list[str],
    threshold: float = AUTO_RESOLVE_THRESHOLD,
) -> tuple[Candidate | None, list[Candidate]]:
    """Groups high-confidence candidates by exact (normalized) name among
    COLLAPSIBLE_PLATFORMS only, picks one representative per group via
    `priority`. Returns (single_auto_resolve_candidate_or_None, full
    original candidate list for disambiguation display).
    """
    high_confidence = [c for c in candidates if c.match_confidence >= threshold]

    groups: dict[str, list[Candidate]] = defaultdict(list)
    standalone: list[Candidate] = []
    for c in high_confidence:
        if platform_of(c.urn) in COLLAPSIBLE_PLATFORMS:
            groups[c.name.strip().lower()].append(c)
        else:
            standalone.append(c)

    representatives: list[Candidate] = list(standalone)
    for group in groups.values():
        if len(group) == 1:
            representatives.append(group[0])
            continue
        ranked = sorted(
            group,
            key=lambda c: priority.index(platform_of(c.urn))
            if platform_of(c.urn) in priority
            else len(priority),
        )
        if platform_of(ranked[0].urn) in priority:
            representatives.append(ranked[0])
        else:
            # None of this group's platforms are in the priority list —
            # no basis to pick one, so leave the whole group as candidates.
            representatives.extend(group)

    if len(representatives) == 1:
        return representatives[0], candidates
    return None, candidates
