# services/impact-engine — CLAUDE.md

Read first: `../../contracts/impact-api.yaml`,
`../../docs/specs/00-datahub-tool-mapping.md`, and
`../../docs/specs/01-intent-parser.md` through `06-writeback-service.md`.

This service implements the backend pipeline: intent parser -> asset resolver
-> impact engine -> risk engine -> recommendation engine -> write-back service,
exposed via the API defined in `contracts/impact-api.yaml`.

It talks to DataHub **only** through the real `mcp-server-datahub` MCP server
(connected per `docs/specs/00-datahub-tool-mapping.md`) — never a bespoke
wrapper, never DataHub's raw GraphQL/REST API directly. Do not add a new
"mcp-server" component to this repo; it already exists upstream.

Preferred shape: build this as an actual Claude agent (Claude Agent SDK) with
DataHub's MCP tools registered as its tool source, plus one custom
deterministic tool for risk scoring. This is closer to what the hackathon
rewards ("agents that do real work... write results back") than a plain
imperative pipeline, and it's still fully spec-driven — each spec below still
defines what each step must produce.

## Build / test / run
<!-- fill in once the stack is chosen -->

## Conventions
- Each component (intent parser, asset resolver, impact engine, risk engine,
  recommendation engine, write-back service) should map to a distinct
  module/tool/step with its own tests, matching the corresponding spec file 1:1.
- Risk engine must stay deterministic, auditable code — never let the LLM
  free-associate a tier. Reasons must always be populated — never emit a tier
  with an empty or generic `reasons` list.
- Mutation tools (`add_structured_properties`, `update_description`, `add_tags`)
  only fire after explicit user confirmation — never automatically, and never
  speculatively during resolution/impact analysis.
- The canonical demo scenario (rename `customer_id` in `orders`) is the
  standing integration test. Run it end-to-end, against the real MCP
  connection, after any change that touches more than one component.
- API responses must match `contracts/impact-api.yaml` exactly — the frontend
  is built against this contract independently.
