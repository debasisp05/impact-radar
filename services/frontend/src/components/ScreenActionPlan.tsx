import type { ChangeAnalysis } from "../types";

interface ScreenActionPlanProps {
  analysis: ChangeAnalysis;
  onNext: () => void;
}

export function ScreenActionPlan({ analysis, onNext }: ScreenActionPlanProps) {
  return (
    <div className="screen-action-plan">
      <div className="card">
        <h2>Recommended actions</h2>
        <ul className="recommendation-list" data-testid="recommendation-list">
          {analysis.recommendations.map((rec) => (
            <li key={rec.action}>
              <div className="recommendation-action">{rec.action}</div>
              <div className="text-secondary">{rec.rationale}</div>
            </li>
          ))}
        </ul>
      </div>

      <div className="card">
        <h3>Owners</h3>
        <p className="mono">{analysis.resolved_asset.owners.join(", ") || "No owners on record"}</p>
        {analysis.confidence_note && <p className="text-secondary">{analysis.confidence_note}</p>}
      </div>

      <button type="button" className="btn-primary" onClick={onNext}>
        Proceed to write-back
      </button>
    </div>
  );
}
