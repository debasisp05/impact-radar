import re

from impact_engine.intent_parser.models import ParsedIntent, UnsupportedChangeTypeError

# Trailing part of the asset reference, common to all three patterns: an
# optional "table|dataset|view" noun and an optional "of <platform>"
# qualifier (e.g. "the order details table of dbt"), dropped rather than
# captured since the contract's target_asset_text has no platform field —
# asset_resolver's disambiguation flow handles picking the right platform.
_ASSET_TAIL = r"(?:\s+(?:table|dataset|view))?(?:\s+of\s+\S+)?[.\s]*$"

# rename [column] FIELD to NEW_FIELD [in|from] [the] ASSET [table|dataset|view] [of PLATFORM]
_RENAME_RE = re.compile(
    rf"(?i)rename\s+(?:column\s+)?(\S+)\s+to\s+(\S+)\s+(?:in|from)\s+(?:the\s+)?(.+?){_ASSET_TAIL}"
)

# drop [the] FIELD column [from|in] [the] ASSET [table|dataset|view] [of PLATFORM]
_DROP_RE = re.compile(
    rf"(?i)drop\s+(?:the\s+)?(\S+)\s+column\s+(?:from|in)\s+(?:the\s+)?(.+?){_ASSET_TAIL}"
)

# deprecate [the] ASSET [table|dataset|view] [of PLATFORM]
_DEPRECATE_RE = re.compile(rf"(?i)deprecate\s+(?:the\s+)?(.+?){_ASSET_TAIL}")

# Trailing "of PLATFORM" qualifier, captured separately from parse_intent
# rather than folded into ParsedIntent — contracts/impact-api.yaml's intent
# object has no platform field, and this is only ever used as a resolver
# disambiguation hint, not part of the parsed-intent contract shape.
_PLATFORM_HINT_RE = re.compile(r"(?i)\bof\s+(\S+?)[.\s]*$")


def extract_platform_hint(text: str) -> str | None:
    """Best-effort trailing platform qualifier, e.g. "of dbt" in "...the
    order details table of dbt" -> "dbt". None if the phrasing doesn't end
    with one. Used by asset_resolver to break ties among same-named
    candidates on different platforms, never to filter candidates outright."""
    m = _PLATFORM_HINT_RE.search(text.strip())
    return m.group(1).lower() if m else None


def parse_intent(text: str) -> ParsedIntent:
    """Spec 01 entrypoint. Pure text -> structure; no DataHub or external calls."""
    stripped = text.strip()

    m = _RENAME_RE.match(stripped)
    if m:
        return ParsedIntent(
            change_type="rename_column",
            field_name=m.group(1),
            new_field_name=m.group(2),
            target_asset_text=m.group(3),
        )

    m = _DROP_RE.match(stripped)
    if m:
        return ParsedIntent(
            change_type="drop_column",
            field_name=m.group(1),
            target_asset_text=m.group(2),
        )

    m = _DEPRECATE_RE.match(stripped)
    if m:
        return ParsedIntent(
            change_type="deprecate_dataset",
            target_asset_text=m.group(1),
        )

    raise UnsupportedChangeTypeError(stripped)
