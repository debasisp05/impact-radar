import uuid
from dataclasses import dataclass

from impact_engine.asset_resolver.models import Candidate, ResolvedAsset
from impact_engine.impact_engine.models import ImpactResult
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.recommendation_engine.models import Recommendation
from impact_engine.risk_engine.models import RiskResult


@dataclass
class StoredAnalysis:
    """Everything needed to serve resolve-candidate/write-back for a given
    analysis_id. Starts with just `intent` (+ `pending_candidates` if
    disambiguation was required); orchestration.py fills in the rest once
    the asset is resolved. No spec calls for persistence beyond the process
    lifetime — see the plan's Ambiguities section."""

    analysis_id: str
    intent: ParsedIntent
    pending_candidates: list[Candidate] | None = None
    resolved_asset: ResolvedAsset | None = None
    impact: ImpactResult | None = None
    risk: RiskResult | None = None
    recommendations: list[Recommendation] | None = None
    confidence_note: str | None = None


class AnalysisStore:
    """In-memory store, keyed by uuid4 analysis_id. One instance lives on
    the FastAPI app for the process lifetime (see api/app.py's lifespan)."""

    def __init__(self) -> None:
        self._records: dict[str, StoredAnalysis] = {}

    def create(self, intent: ParsedIntent) -> StoredAnalysis:
        analysis_id = uuid.uuid4().hex
        record = StoredAnalysis(analysis_id=analysis_id, intent=intent)
        self._records[analysis_id] = record
        return record

    def get(self, analysis_id: str) -> StoredAnalysis | None:
        return self._records.get(analysis_id)
