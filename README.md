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
   metadata (`update_description`, appending a planned-change note) so the
   decision becomes durable catalog context for the next person.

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

### 1. Configure the DataHub connection
`services/impact-engine` spawns its own `uvx mcp-server-datahub@latest`
subprocess automatically (mutation tools enabled) when it starts — there's no
separate MCP server to run by hand. Just point it at your DataHub instance:
```bash
cd services/impact-engine
cp .env.example .env   # fill in DATAHUB_GMS_URL (DATAHUB_GMS_TOKEN optional)
```

### 2. Run the backend
```bash
cd services/impact-engine
uv sync
uv run uvicorn impact_engine.api.app:app --host 0.0.0.0 --port 8000
```
Serves `contracts/impact-api.yaml`'s 3 endpoints at `http://localhost:8000`.

### 3. Run the frontend
```bash
cd services/frontend
npm install
npm run dev
```
Runs against a built-in mock API matching `contracts/impact-api.yaml` by
default — no backend required to explore the UI. To use the real backend
from step 2, set `VITE_API_BASE_URL=http://localhost:8000` (see
`services/frontend/.env.example`); no frontend code changes needed.

### 4. Try the canonical demo scenario
Open the app and enter: `Rename customer_id to cust_uid in the orders table.`

## License
Apache 2.0 — see `LICENSE`.
