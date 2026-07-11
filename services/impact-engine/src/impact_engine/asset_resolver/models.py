from pydantic import BaseModel


class Candidate(BaseModel):
    """Mirrors contracts/impact-api.yaml DisambiguationRequired.candidates[]."""

    urn: str
    name: str
    entity_type: str
    match_confidence: float


class ResolvedAsset(BaseModel):
    """Mirrors contracts/impact-api.yaml ChangeAnalysis.resolved_asset."""

    urn: str
    name: str
    entity_type: str
    match_confidence: float
    owners: list[str] = []


class DisambiguationRequired(BaseModel):
    """Mirrors contracts/impact-api.yaml DisambiguationRequired (candidates and
    message only — analysis_id is assigned by the orchestration layer, not
    this component)."""

    candidates: list[Candidate]
    message: str
