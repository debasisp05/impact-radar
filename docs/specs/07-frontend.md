# Spec: Frontend (services/frontend)

## Purpose
Four-screen flow optimized for a judge understanding the result in under 15
seconds: Input -> Impact view -> Action plan -> Write-back result.

## Depends on
`contracts/impact-api.yaml` only. Can be built in parallel with the backend by
mocking responses matching the contract's `ChangeAnalysis` and
`WriteBackResult` schemas.

## Screens (from PRD UX Requirements)

**1. Input** — Text box, sample prompts (pre-fill the canonical demo scenario
as one of them), submit action. Calls `POST /api/change-request`.

**2. Impact view** — Blast-radius graph (render `impact.graph.nodes`/`edges`,
color by `risk_color`), impacted asset count (`impact.total_downstream_count`),
risk badge (`risk.tier`), plain-English summary built from `risk.reasons`.
If the API returns `DisambiguationRequired` (HTTP 300) instead, show candidate
options here before proceeding — do not silently auto-pick one.

**3. Action plan** — `recommendations` list with rationale, `resolved_asset.owners`,
confidence note (`confidence_note`, if present).

**4. Write-back result** — Trigger `POST /api/change-request/{id}/write-back`
on user confirmation (not automatically), then show `WriteBackResult.summary`
and success/error state.

## Functional requirements
- Must optimize for speed-of-comprehension over exhaustive graph exploration —
  no complex graph interaction (pan/zoom/filter) required for the MVP; a clear
  static-ish rendering of the blast radius is enough.
- Risk badge and reasons must always be shown together — never show a tier
  without its explanation, per the product's explainability requirement.
- Write-back must be an explicit user action (button), never automatic.

## Acceptance criteria
1. Pasting the canonical demo input and submitting produces, within the UI,
   a complete walk from screen 1 through screen 4 in a live demo run against
   the seeded backend.
2. Impact view graph renders with no orphan nodes/edges and a visibly
   different color for high-risk business-facing nodes.
3. Action plan recommendations visibly differ between a rename and a
   drop-column scenario when tested against both.
4. A disambiguation case (multiple candidates) is handled with a visible
   choice UI, not a silent pick.

## Out of scope
No user accounts/auth. No history of past analyses beyond the current
session, unless trivially free to add.
