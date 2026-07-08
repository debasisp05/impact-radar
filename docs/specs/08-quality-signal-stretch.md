# Spec 08 (stretch, post-MVP): Quality-Signal Risk Overlay

## Status: NOT MVP scope. Build only after the canonical demo scenario
(rename `customer_id` in `orders`) works end-to-end without this.

This directly implements the PRD's own "Roadmap After MVP" item: *"Add
quality-signal overlay using DataHub quality workflows to increase risk
sensitivity when impacted assets already show issues."* It's here as a spec
so it's ready to pick up if time allows, without letting it compete with MVP
priorities.

## Purpose
Strengthen the risk engine's signal by checking whether downstream assets
identified by the impact engine already have open data quality issues —
a rename hitting an asset that's already failing checks is riskier than one
hitting a healthy asset, and this is a more original, deeper DataHub
integration story for judges than the MVP's structural signals alone.

## Depends on
The **`datahub-quality`** skill. Confirm whether you're running DataHub OSS or
Cloud first: reading existing assertions/incidents works on both; creating new
freshness/volume/column-level checks is Cloud-specific. This spec only needs
the read path (checking existing incidents/assertion results), so it should
work regardless.

## Functional requirements
- For each downstream asset from the impact engine's output, check for open
  incidents or failing assertions via `datahub-quality`.
- Feed this as an additional signal into the risk engine (`04-risk-engine.md`)
  — an asset with active quality issues should push the tier toward Medium/High
  and must appear explicitly in `risk.reasons` (e.g. "downstream dashboard
  `revenue_summary` has 1 open data quality incident").
- Do not let this call block the core flow if it fails or times out — treat it
  as an enhancement, not a dependency. If `datahub-quality` is unavailable or
  slow, degrade gracefully to the MVP risk model rather than failing the whole
  analysis.

## Acceptance criteria
1. With a seeded downstream asset that has a known open incident/failing
   assertion, the risk output includes a reason naming that specific incident.
2. Disabling/removing this overlay falls back cleanly to the MVP risk model
   with no errors — this must never be a hard dependency of the demo scenario.

## Out of scope (even for this stretch item)
No creation of new quality checks. No quality trend analysis over time. No
quality overlay for assets beyond the current change's blast radius.
