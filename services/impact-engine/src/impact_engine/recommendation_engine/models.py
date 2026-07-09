from pydantic import BaseModel


class Recommendation(BaseModel):
    """Mirrors ChangeAnalysis.recommendations[] in contracts/impact-api.yaml."""

    action: str
    rationale: str
