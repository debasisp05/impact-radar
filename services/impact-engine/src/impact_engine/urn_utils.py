import re

# DataHub urn shapes for the entity types that appear in this app's lineage
# graphs (confirmed live against the seeded instance 2026-07-10):
#   dataset:   urn:li:dataset:(urn:li:dataPlatform:postgres,orders,PROD)
#   data job:  urn:li:dataJob:(urn:li:dataFlow:(spark,export_orders,PROD),export_orders)
#   dashboard: urn:li:dashboard:(tableau,<id>)
#   chart:     urn:li:chart:(tableau,<id>)
# Each needs its own pattern — only dataset urns carry the `dataPlatform:`
# token; job urns nest their platform inside a dataFlow tuple; dashboard/chart
# urns put it as the first element of their own tuple.
_DATASET_PLATFORM_RE = re.compile(r"urn:li:dataPlatform:([^,]+)")
_JOB_PLATFORM_RE = re.compile(r"urn:li:dataFlow:\(([^,]+),")
_SIMPLE_PLATFORM_RE = re.compile(r"urn:li:(?:dashboard|chart):\(([^,]+),")


def platform_of(urn: str) -> str:
    """Best-effort platform slug (e.g. "postgres", "tableau", "spark") from
    any of this app's urn shapes (dataset/job/dashboard/chart). Returns ""
    if the urn doesn't match a known shape — callers fall back to an
    unqualified label rather than erroring, since this is a display-only
    concern, never used to gate correctness."""
    for pattern in (_DATASET_PLATFORM_RE, _JOB_PLATFORM_RE, _SIMPLE_PLATFORM_RE):
        match = pattern.search(urn)
        if match:
            return match.group(1)
    return ""
