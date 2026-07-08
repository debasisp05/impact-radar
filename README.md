# Impact Radar

A DataHub-powered change-risk agent. Describe an upstream change in plain
English — *"Rename customer_id to cust_uid in the orders table"* — and get,
within seconds: the resolved asset, the downstream blast radius, an
explainable risk score, a mitigation plan, and a persisted planned-change
record written back into DataHub metadata.

Built for [Build with DataHub: The Agent Hackathon](https://datahub.devpost.com/).

## Live demo
<!-- TODO: hosted app URL -->

## Demo video
<!-- TODO: YouTube/Vimeo link, under 3 minutes -->

## What it does
1. You describe a change: rename a column, drop a column, or deprecate a
   dataset/table.
2. Impact Radar resolves the target asset in DataHub (`search` + `get_entities`).
3. It traces the downstream blast radius via DataHub lineage (`get_lineage`).
4. A transparent, explainable heuristic scores the change Low / Medium / High
   risk, with named reasons — not a black box.
5. It generates a mitigation plan tailored to the change type and risk.
6. On your confirmation, it writes the planned change back into DataHub
   metadata (`add_structured_properties` / `update_description` / `add_tags`)
   so the decision becomes durable catalog context for the next person.

## Architecture
- `services/impact-engine/` — backend agent: intent parsing, asset resolution,
  lineage-based impact analysis, risk scoring, recommendations, write-back.
  Talks to DataHub only through DataHub's own MCP server (`mcp-server-datahub`)
  — no bespoke wrapper.
- `services/frontend/` — 4-screen UI: Input, Impact view, Action plan,
  Write-back result.
- `contracts/impact-api.yaml` — the API contract between the two.
- `docs/PRD.md`, `docs/specs/*.md` — full product spec and per-component specs.
- `examples/` — sample write-back output for judges to inspect without running
  the app.

## Setup

### Prerequisites
- A DataHub instance (self-hosted or Cloud) with seeded demo metadata: dataset
  schemas, lineage edges, ownership. See `docs/specs/00-datahub-tool-mapping.md`.
- `uv`/`uvx` installed for the self-hosted DataHub MCP server.

### 1. Start the DataHub MCP server
```bash
# self-hosted
DATAHUB_GMS_URL=<your-datahub-url> \
DATAHUB_GMS_TOKEN=<your-datahub-token> \
TOOLS_IS_MUTATION_ENABLED=true \
uvx mcp-server-datahub@latest
```

### 2. Run the backend
<!-- TODO: fill in once the stack is chosen -->

### 3. Run the frontend
<!-- TODO: fill in once the stack is chosen -->

### 4. Try the canonical demo scenario
Open the app and enter: `Rename customer_id to cust_uid in the orders table.`

## License
Apache 2.0 — see `LICENSE`.
