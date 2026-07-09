import type { ChangeAnalysis } from "../types";
import { RiskBadge } from "./RiskBadge";
import { BlastRadiusGraph } from "./BlastRadiusGraph";

interface ScreenImpactProps {
  analysis: ChangeAnalysis;
  onNext: () => void;
}

export function ScreenImpact({ analysis, onNext }: ScreenImpactProps) {
  return (
    <div className="screen-impact">
      <div className="card">
        <h2>{analysis.resolved_asset.name}</h2>
        <p className="mono text-secondary">{analysis.resolved_asset.urn}</p>
        <RiskBadge tier={analysis.risk.tier} reasons={analysis.risk.reasons} />
      </div>

      <div className="card">
        <h3>{analysis.impact.total_downstream_count} downstream assets</h3>
        <BlastRadiusGraph
          nodes={analysis.impact.graph.nodes}
          edges={analysis.impact.graph.edges}
          downstreamAssets={analysis.impact.downstream_assets}
        />
      </div>

      <button type="button" className="btn-primary" onClick={onNext}>
        View action plan
      </button>
    </div>
  );
}
