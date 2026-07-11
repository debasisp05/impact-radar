import re

from impact_engine.intent_parser.models import ParsedIntent, UnsupportedChangeTypeError

# Trailing part of the asset reference, common to all three patterns: an
# optional "table|dataset|view" noun and an optional "of <platform>"
# qualifier (e.g. "the order details table of dbt"), dropped rather than
# captured since the contract's target_asset_text has no platform field —
# asset_resolver's disambiguation flow handles picking the right platform.
# Trailing "?" is allowed (and stripped) too, since a question-phrased
# request ("...from customer_profile?") still ends with the same asset tail.
_ASSET_TAIL = r"(?:\s+(?:table|dataset|view))?(?:\s+of\s+\S+)?[.?\s]*$"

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

# Common question-style wrappers around an otherwise-imperative request, e.g.
# "Is it safe to drop X" / "Can I drop X" / "What happens if I drop X".
# Stripped before matching so the three patterns above still drive parsing —
# this is normalization, not NLU: an unmatched wrapper (or any verb outside
# the three supported ones) still falls through to UnsupportedChangeTypeError,
# per spec's "not a best-effort guess" requirement.
_QUESTION_LEADIN_RE = re.compile(
    r"(?i)^(?:"
    r"is it (?:safe|ok|okay|advisable|fine)\s+to|"
    r"(?:can|could|should|would|do|does)\s+(?:i|we)(?:\s+safely)?|"
    r"what(?:\s+would)?\s+happen(?:s)?\s+if\s+(?:i|we)|"
    r"what\s+if\s+(?:i|we)"
    r")\s+"
)

# Trailing "of PLATFORM" qualifier, captured separately from parse_intent
# rather than folded into ParsedIntent — contracts/impact-api.yaml's intent
# object has no platform field, and this is only ever used as a resolver
# disambiguation hint, not part of the parsed-intent contract shape.
_PLATFORM_HINT_RE = re.compile(r"(?i)\bof\s+(\S+?)[.?\s]*$")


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
    normalized = _QUESTION_LEADIN_RE.sub("", stripped, count=1).strip()

    m = _RENAME_RE.match(normalized)
    if m:
        return ParsedIntent(
            change_type="rename_column",
            field_name=m.group(1),
            new_field_name=m.group(2),
            target_asset_text=m.group(3),
        )

    m = _DROP_RE.match(normalized)
    if m:
        return ParsedIntent(
            change_type="drop_column",
            field_name=m.group(1),
            target_asset_text=m.group(2),
        )

    m = _DEPRECATE_RE.match(normalized)
    if m:
        return ParsedIntent(
            change_type="deprecate_dataset",
            target_asset_text=m.group(1),
        )

    raise UnsupportedChangeTypeError(stripped)
