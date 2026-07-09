from typing import Literal

from pydantic import BaseModel


class RiskResult(BaseModel):
    """Mirrors ChangeAnalysis.risk in contracts/impact-api.yaml."""

    tier: Literal["Low", "Medium", "High"]
    reasons: list[str]
