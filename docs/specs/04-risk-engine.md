# Spec: Risk Engine (services/impact-engine/risk_engine)

## Purpose
Compute a Low/Medium/High risk tier from the impact engine's output, with
human-readable reasons. Explainability matters more than sophistication for
this MVP — never emit a tier without the signals that produced it.

## Depends on
Output of the impact engine (downstream asset list with `entity_type`,
`hop_distance`, `is_business_facing`) and the asset resolver's owner data
(missing-owner signal).

## Input / Output
Input: downstream asset list, resolved asset's owner presence.
Output: `ChangeAnalysis.risk` shape from `contracts/impact-api.yaml`:
`{ tier: Low|Medium|High, reasons: string[] }`. Also responsible for setting
`risk_color` per node in the impact graph (see impact-engine spec).

## Risk model (from PRD Risk Model Specification — implement exactly this)
Signals and their effect on risk:
- Number of downstream assets — more assets increases risk.
- Presence of dashboards/charts — increases business-visibility risk.
- Presence of jobs/pipelines — increases operational-breakage risk.
- Missing owner metadata — increases governance/coordination risk.
- Column-level specificity available — increases confidence in the assessment
  when present (does not itself increase risk, but should be reflected in
  `reasons` or the confidence note). Its absence must not be read as "this
  column has no downstream impact" — the seeded instance's column-level
  lineage is incomplete, so absence just means "unconfirmed," not
  "unaffected."

Illustrative tiers (from the PRD — use as the starting heuristic, tune only if
the demo scenario doesn't land on the PRD's expected "High"):
- **Low**: 1-2 downstream assets, ownership present, no dashboard/critical
  asset impact.
- **Medium**: several downstream assets, or at least one key job/dashboard
  impact, or some metadata gaps.
- **High**: broad downstream footprint, multiple business-facing assets
  affected, or critical assets with unclear ownership.

## Functional requirements
- `reasons` must always be non-empty and must name the actual signals observed
  (e.g. "4 downstream dashboards", "owner metadata missing on 2 assets") — not
  a generic tier description.
- Must be a pure function of the impact-engine output plus owner data — no
  hidden state, so it's trivially testable and auditable.

## Acceptance criteria
1. Canonical demo scenario (rename `customer_id` in `orders`) with the seeded
   downstream footprint produces `tier=High` per the PRD's expected output,
   with `reasons` naming the specific business-facing assets and/or ownership
   gaps that drove it.
2. A synthetic low-impact case (1-2 downstream datasets, owners present, no
   dashboards) produces `tier=Low` with matching reasons.
3. Every produced tier includes at least one concrete, non-generic reason
   string.

## Out of scope
No statistical/ML risk model. No cross-change aggregate risk scoring.
