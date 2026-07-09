import type { DisambiguationCandidate } from "../types";

interface ScreenDisambiguationProps {
  candidates: DisambiguationCandidate[];
  onPick: (urn: string) => void;
  loading: boolean;
}

/**
 * Renders every candidate as an explicit choice — never auto-selects one,
 * per the functional requirement in docs/specs/07-frontend.md.
 */
export function ScreenDisambiguation({ candidates, onPick, loading }: ScreenDisambiguationProps) {
  return (
    <div className="card screen-disambiguation">
      <h2>Multiple matches found</h2>
      <p className="text-secondary">Pick the asset you meant.</p>
      <ul className="candidate-list" data-testid="candidate-list">
        {candidates.map((c) => (
          <li key={c.urn} className="candidate-card">
            <div>
              <div className="candidate-name">{c.name}</div>
              <div className="mono text-secondary candidate-urn">{c.urn}</div>
              <div className="text-secondary">{c.entity_type}</div>
            </div>
            <div className="candidate-actions">
              <span className="mono">{Math.round(c.match_confidence * 100)}% match</span>
              <button
                type="button"
                className="btn-primary"
                disabled={loading}
                onClick={() => onPick(c.urn)}
              >
                Select
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
