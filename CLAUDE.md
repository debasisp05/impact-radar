# Impact Radar — Root CLAUDE.md

## What this is
Impact Radar is a DataHub-powered change-risk agent. A user types a plain-English
change request ("rename customer_id to cust_uid in orders"), the system resolves
the target asset in DataHub, pulls downstream lineage, scores risk, recommends
mitigations, and writes the planned change back into DataHub metadata.

Full product spec: `docs/PRD.md`. Component-level specs: `docs/specs/*.md`
(00 = DataHub connection/skills setup, 01-07 = MVP components, 08 = stretch
quality-signal overlay — do not start 08 before 01-07 work end-to-end).
Frozen interface: `contracts/impact-api.yaml` (frontend <-> backend) — do not
modify without flagging it first. DataHub itself is accessed only through its
real MCP server (`mcp-server-datahub`) plus the official `datahub-skills`
(specifically `datahub-enrich` for write-back) — see
`docs/specs/00-datahub-tool-mapping.md`. We do not build our own MCP server or
reimplement skill logic that already exists.

## Hackathon submission requirements (Build with DataHub: The Agent Hackathon)
- Repo must be public with an Apache 2.0 `LICENSE` file visible at the repo root.
- README needs full, cold-start setup instructions plus a live demo URL (or
  clearly documented local setup) a judge can follow unaided.
- Demo video, under 3 minutes, public on YouTube/Vimeo, showing it working.
- `examples/` folder with sample write-back output (e.g. the structured
  property DataHub ends up with on `orders` after the demo run) so judges can
  assess quality without running the app.
- Judging rewards meaningful, agentic use of DataHub's MCP Server/context
  graph and writing back to it — not just reading metadata once. Keep the
  agentic framing (search -> lineage -> risk -> write-back) visible in the repo
  and the demo video, not just in code comments.

## Hackathon constraints (do not lose sight of these)
- Target scenario, must work end-to-end, reproducibly: **"Rename customer_id to
  cust_uid in the orders table."** This is the only scenario that must never break.
- Under 10 seconds end-to-end for the primary scenario.
- Judge must understand the output in under 15 seconds of looking at the screen.
- Demo runs against a curated, seeded DataHub instance with known lineage coverage —
  not general-purpose robustness. Do not over-build for inputs outside the
  Supported Change Types table (rename column, drop column, deprecate dataset).
- Out of scope, do not implement: remediation automation, Slack/Jira/email delivery,
  ML impact simulation, multi-change optimization, broad cross-platform support.

## Repo layout
```
LICENSE               Apache 2.0 — required for hackathon submission
README.md             setup instructions + live demo URL, for judges
docs/specs/           component specs, one per logical component
                      (00 = DataHub connection + real tool mapping)
contracts/            frozen frontend<->backend API contract
examples/             sample write-back output, for judges to inspect
services/impact-engine/  intent parser, asset resolver, impact engine, risk engine,
                         recommendation engine, write-back service (backend agent) —
                         talks to DataHub only via its real MCP server, no wrapper
services/frontend/       4-screen UI: Input, Impact view, Action plan, Write-back result
```

## Working conventions
- Every service has its own CLAUDE.md with build/test/run commands for that service.
  Root CLAUDE.md is for cross-cutting rules only — keep it short.
- Contracts in `contracts/` are the integration boundary. Backend and frontend teams
  build against the contract, not against each other's current implementation.
  If a contract needs to change mid-build, stop and flag it rather than quietly
  diverging.
- Risk scoring must stay explainable: every risk tier output must carry the specific
  signals that drove it (see `docs/specs/05-risk-engine.md`). Do not replace the
  heuristic with an opaque model for the MVP.
- When implementing a component, work from its spec in `docs/specs/`, produce a plan
  (file list, functions, order, verification commands) before editing, and verify
  against the Demo Scenario test case in that spec — not just unit tests in isolation.
- Never claim a scenario works without actually running it against the seeded
  DataHub instance and showing the output.

## Demo Scenario (canonical acceptance test — lives in every relevant service spec)
Input: "Rename customer_id to cust_uid in the orders table."
Expected: asset resolved (orders dataset + column) → downstream impact (dependent
pipelines, dashboards, derivative datasets) → risk = High if business-facing assets
are affected → action plan (alias period, owner notification, dashboard validation,
delayed cutover) → write-back persists a planned-rename note into DataHub metadata.
