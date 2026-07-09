from typing import Literal

from pydantic import BaseModel

EntityType = Literal["dataset", "job", "dashboard", "chart"]


class DownstreamAsset(BaseModel):
    """Mirrors ChangeAnalysis.impact.downstream_assets[] in
    contracts/impact-api.yaml, plus one internal-only field
    (column_level_confirmed) that isn't part of the frozen contract. The risk
    engine (docs/specs/04-risk-engine.md) needs the column-level-specificity
    signal but the contract's downstream_assets schema has no slot for it —
    this field is consumed component-to-component and dropped at the point
    the orchestration layer serializes the final ChangeAnalysis response.
    """

    urn: str
    name: str
    entity_type: EntityType
    hop_distance: int
    is_business_facing: bool
    column_level_confirmed: bool = False


class GraphNode(BaseModel):
    """Mirrors ChangeAnalysis.impact.graph.nodes[]. risk_color defaults to
    "neutral" here — per docs/specs/03-impact-engine.md, this component's job
    stops at compiling the raw blast radius; the risk engine sets the real
    value."""

    id: str
    label: str
    entity_type: str
    risk_color: Literal["neutral", "low", "medium", "high"] = "neutral"


class GraphEdge(BaseModel):
    source: str
    target: str


class Graph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ImpactResult(BaseModel):
    """Mirrors ChangeAnalysis.impact in contracts/impact-api.yaml."""

    total_downstream_count: int
    downstream_assets: list[DownstreamAsset]
    graph: Graph
