import re

from impact_engine.intent_parser.models import ParsedIntent, UnsupportedChangeTypeError

# rename [column] FIELD to NEW_FIELD [in|from] [the] ASSET [table|dataset|view]
_RENAME_RE = re.compile(
    r"(?i)rename\s+(?:column\s+)?(\S+)\s+to\s+(\S+)\s+(?:in|from)\s+(?:the\s+)?(\S+?)(?:\s+(?:table|dataset|view))?[.\s]*$"
)

# drop [the] FIELD column [from|in] [the] ASSET [table|dataset|view]
_DROP_RE = re.compile(
    r"(?i)drop\s+(?:the\s+)?(\S+)\s+column\s+(?:from|in)\s+(?:the\s+)?(\S+?)(?:\s+(?:table|dataset|view))?[.\s]*$"
)

# deprecate [the] ASSET [table|dataset|view]
_DEPRECATE_RE = re.compile(
    r"(?i)deprecate\s+(?:the\s+)?(\S+?)(?:\s+(?:table|dataset|view))?[.\s]*$"
)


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
