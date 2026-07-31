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
Python 3.12, managed with `uv`. Each spec component is a deterministic module
that calls the DataHub MCP tools directly (no agent/LLM in the loop) — see
`asset_resolver/` for the pattern.

```bash
cd services/impact-engine
uv sync                                  # installs deps into .venv

cp .env.example .env                     # then fill in DATAHUB_GMS_URL
                                          # (DATAHUB_GMS_TOKEN optional)

uv run pytest tests/unit -v              # offline, uses recorded fixtures in tests/fixtures/
uv run pytest tests/integration -v       # live — requires .env + network to DATAHUB_GMS_URL
uv run pytest tests/ -v                  # both

uv run uvicorn impact_engine.api.app:app --host 0.0.0.0 --port 8000 --reload
# Serves contracts/impact-api.yaml's 3 endpoints. Opens one long-lived
# DataHubClient (one `uvx mcp-server-datahub@latest` subprocess) for the
# process lifetime — see api/app.py. Frontend: set VITE_API_BASE_URL to this
# server's URL (see services/frontend/.env.example) to swap off its mock API.
```

Integration tests spawn their own `uvx mcp-server-datahub@latest` subprocess
per test (a separate MCP connection from any Claude Code session) — `uv sync`
does not install `mcp-server-datahub` itself; `uvx` fetches it on first run.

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
- Write-back (`writeback_service/`) is the one component that IS an actual
  agent/skill invocation, per spec 06: `service.py` drives `agent.py`, which
  runs the `datahub-enrich` skill's system prompt (vendored in
  `skill_prompt.py`) as a real Claude Agent SDK `query()`, with DataHub's MCP
  server registered as its tool source. This is deliberately different from
  every other component (intent parser, asset resolver, impact engine, risk
  engine, recommendation engine), which stay deterministic code with no
  agent/LLM in the loop.
- In practice the agent ends up persisting via `update_description` (append)
  only — live-verified against the seeded instance: neither
  `add_structured_properties` nor `add_tags` work here without a
  pre-existing property/tag definition (none of the seeded ones fit a
  planned-change note, and no MCP tool defines new ones). The agent is never
  trusted on its own report: `write_back()` independently snapshots the
  entity via `get_entities` before and after and diffs the two to confirm
  what actually persisted — see `writeback_service/service.py`'s module
  docstring for the full reasoning.
- The canonical demo scenario (rename `customer_id` in `orders`) is the
  standing integration test. Run it end-to-end, against the real MCP
  connection, after any change that touches more than one component.
- API responses must match `contracts/impact-api.yaml` exactly — the frontend
  is built against this contract independently.
