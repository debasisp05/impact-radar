# Spec: Recommendation Engine (services/impact-engine/recommendation_engine)

## Purpose
Generate a short, tailored list of mitigation actions based on change type
and impact pattern. Feeds screen 3 (Action plan).

## Depends on
Intent (`change_type`), impact engine output (downstream footprint), risk
engine output (`tier`, `reasons`).

## Input / Output
Output: `ChangeAnalysis.recommendations` shape from `contracts/impact-api.yaml`
— a list of `{ action, rationale }`.

## Functional requirements
- Recommendations must be tailored per change type, per PRD Functional
  Requirement #5:
  - **Rename**: dual-write or alias strategy, owner review, dashboard mapping
    verification, phased/delayed cutover.
  - **Drop column**: owner notification, downstream consumer check before
    removal, deprecation window if business-facing assets are affected.
  - **Deprecate dataset**: stakeholder sign-off, migration path for downstream
    consumers, sunset timeline communication.
- Should scale the number/urgency of recommendations to the risk tier — a High
  case should surface a phased/delayed-cutover recommendation; a Low case can
  be shorter.
- Each recommendation needs a `rationale` tied to something observed in the
  impact/risk data (e.g. "3 dashboards depend on this column"), not a generic
  best-practice statement with no connection to this specific analysis.

## Acceptance criteria
1. Canonical demo scenario (rename, High risk, business-facing assets
   affected) produces recommendations matching the PRD's expected action plan:
   alias period, owner notification, dashboard validation, delayed hard
   cutover — each with a rationale referencing the actual impacted assets.
2. A drop-column and a deprecate-dataset synthetic case each produce
   recommendations distinct from the rename case (i.e. this isn't one
   templated list reused verbatim across change types).

## Out of scope
No automated execution of any recommendation (no auto dual-write, no auto
Slack/Jira delivery — that's explicitly out of scope per the PRD).
