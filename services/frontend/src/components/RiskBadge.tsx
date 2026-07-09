import type { RiskTier } from "../types";

interface RiskBadgeProps {
  tier: RiskTier;
  reasons: string[];
}

const TIER_CLASS: Record<RiskTier, string> = {
  Low: "risk-low",
  Medium: "risk-medium",
  High: "risk-high",
};

/**
 * Always renders the tier pill together with its reasons — there is no prop
 * combination that lets a caller show one without the other, per the
 * explainability requirement in docs/specs/07-frontend.md.
 */
export function RiskBadge({ tier, reasons }: RiskBadgeProps) {
  const cls = TIER_CLASS[tier];
  return (
    <div className="risk-badge-block">
      <span className={`risk-pill ${cls}`} data-testid="risk-pill" data-tier={tier}>
        {tier} risk
      </span>
      <ul className="risk-reasons" data-testid="risk-reasons">
        {reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </div>
  );
}
