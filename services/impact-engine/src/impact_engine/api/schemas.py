"""Contract-exact response DTOs for contracts/impact-api.yaml. Most internal
component models already mirror the contract field-for-field and are reused
directly (ParsedIntent, ResolvedAsset, Candidate, RiskResult, Recommendation,
Graph, WriteBackResult); this module only defines the shapes that differ from
their internal counterpart (DownstreamAsset drops the internal-only
column_level_confirmed field) or that the orchestration layer, not any
component, is responsible for (analysis_id on DisambiguationRequired)."""

from pydantic import BaseModel

from impact_engine.asset_resolver.models import Candidate, ResolvedAsset
from impact_engine.impact_engine.models import EntityType, Graph
from impact_engine.intent_parser.models import ParsedIntent
from impact_engine.recommendation_engine.models import Recommendation
from impact_engine.risk_engine.models import RiskResult
from impact_engine.api.store import StoredAnalysis


class DownstreamAssetOut(BaseModel):
    urn: str
    name: str
    entity_type: EntityType
    hop_distance: int
    is_business_facing: bool


class ImpactOut(BaseModel):
    total_downstream_count: int
    downstream_assets: list[DownstreamAssetOut]
    graph: Graph


class ChangeAnalysisOut(BaseModel):
    analysis_id: str
    intent: ParsedIntent
    resolved_asset: ResolvedAsset
    impact: ImpactOut
    risk: RiskResult
    recommendations: list[Recommendation]
    confidence_note: str | None = None


class DisambiguationRequiredOut(BaseModel):
    analysis_id: str
    candidates: list[Candidate]


class ParseErrorOut(BaseModel):
    message: str
    supported_change_types: list[str]


def to_change_analysis_out(record: StoredAnalysis) -> ChangeAnalysisOut:
    assert record.resolved_asset is not None
    assert record.impact is not None
    assert record.risk is not None
    assert record.recommendations is not None

    downstream_out = [
        DownstreamAssetOut(
            urn=a.urn,
            name=a.name,
            entity_type=a.entity_type,
            hop_distance=a.hop_distance,
            is_business_facing=a.is_business_facing,
        )
        for a in record.impact.downstream_assets
    ]
    return ChangeAnalysisOut(
        analysis_id=record.analysis_id,
        intent=record.intent,
        resolved_asset=record.resolved_asset,
        impact=ImpactOut(
            total_downstream_count=record.impact.total_downstream_count,
            downstream_assets=downstream_out,
            graph=record.impact.graph,
        ),
        risk=record.risk,
        recommendations=record.recommendations,
        confidence_note=record.confidence_note,
    )
