// Mirrors contracts/impact-api.yaml exactly. Do not diverge without updating
// the contract first — see root CLAUDE.md "Working conventions".

export type ChangeType = "rename_column" | "drop_column" | "deprecate_dataset";

export interface ParseError {
  message: string;
  supported_change_types: ChangeType[];
}

export interface DisambiguationCandidate {
  urn: string;
  name: string;
  entity_type: string;
  match_confidence: number;
}

export interface DisambiguationRequired {
  analysis_id: string;
  message: string;
  candidates: DisambiguationCandidate[];
}

export interface Intent {
  change_type: ChangeType;
  target_asset_text: string;
  field_name: string | null;
  new_field_name: string | null;
}

export interface ResolvedAsset {
  urn: string;
  name: string;
  entity_type: string;
  match_confidence: number;
  owners: string[];
}

export type DownstreamEntityType = "dataset" | "job" | "dashboard" | "chart";

export interface DownstreamAsset {
  urn: string;
  name: string;
  entity_type: DownstreamEntityType;
  hop_distance: number;
  is_business_facing: boolean;
}

export type RiskColor = "neutral" | "low" | "medium" | "high";

export interface GraphNode {
  id: string;
  label: string;
  entity_type: string;
  risk_color: RiskColor;
}

export interface GraphEdge {
  source: string;
  target: string;
}

export interface ImpactGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface Impact {
  total_downstream_count: number;
  downstream_assets: DownstreamAsset[];
  graph: ImpactGraph;
}

export type RiskTier = "Low" | "Medium" | "High";

export interface Risk {
  tier: RiskTier;
  reasons: string[];
}

export interface Recommendation {
  action: string;
  rationale: string;
}

export interface ChangeAnalysis {
  analysis_id: string;
  intent: Intent;
  resolved_asset: ResolvedAsset;
  impact: Impact;
  risk: Risk;
  recommendations: Recommendation[];
  confidence_note?: string | null;
}

export interface WriteBackResult {
  success: boolean;
  urn: string;
  applied_as: string;
  summary: string;
  error?: string | null;
}

/** Discriminated union so callers can branch on `kind` without guessing shape. */
export type SubmitChangeRequestResult =
  | { kind: "analysis"; data: ChangeAnalysis }
  | { kind: "disambiguation"; data: DisambiguationRequired }
  | { kind: "parse_error"; data: ParseError };

// --- Asset browse / tree (GET /api/assets, GET /api/assets/detail) ---------

export interface AssetSummary {
  urn: string;
  name: string;
  platform: string;
  entity_type: string;
}

export interface PlatformGroup {
  platform: string;
  assets: AssetSummary[];
}

export interface AssetSearch {
  query: string;
  groups: PlatformGroup[];
}

export interface AssetColumn {
  field_path: string;
  native_type?: string | null;
  nullable?: boolean | null;
  glossary_terms: string[];
}

export interface DocumentLink {
  title: string;
  urn?: string | null;
}

export interface AssetDetail {
  urn: string;
  name: string;
  platform: string;
  description?: string | null;
  documentation_links: DocumentLink[];
  columns: AssetColumn[];
}

// --- Execution log (GET /api/change-request/:id/events) --------------------

export type LogStage = "intent" | "resolve" | "impact" | "risk" | "recommendations" | "write-back";

export interface LogEvent {
  seq: number;
  ts: string;
  stage: LogStage;
  message: string;
}

export interface EventsResponse {
  events: LogEvent[];
  next_since: number;
}
