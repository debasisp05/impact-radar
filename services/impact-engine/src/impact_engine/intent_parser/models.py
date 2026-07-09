from typing import Literal

from pydantic import BaseModel


class ParsedIntent(BaseModel):
    """Mirrors ChangeAnalysis.intent in contracts/impact-api.yaml."""

    change_type: Literal["rename_column", "drop_column", "deprecate_dataset"]
    target_asset_text: str
    field_name: str | None = None
    new_field_name: str | None = None


class UnsupportedChangeTypeError(ValueError):
    supported = ["rename_column", "drop_column", "deprecate_dataset"]

    def __init__(self, text: str) -> None:
        super().__init__(f"unsupported change type in: {text!r}")
