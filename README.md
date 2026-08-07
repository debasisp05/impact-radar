# Impact Radar

A DataHub-powered change-risk agent. Describe an upstream change in plain
English — *"Rename customer_id to cust_uid in the orders table"* — and get,
within seconds: the resolved asset, the downstream blast radius, an
explainable risk score, a mitigation plan, and a persisted planned-change
record written back into DataHub metadata.

Built for [Build with DataHub: The Agent Hackathon](https://datahub.devpost.com/),
in the **Agents That Do Real Work** track — an agent that reads DataHub's
context graph to understand what's connected to what, takes action (risk
scoring, mitigation planning), and writes results back so the next person or
agent inherits the knowledge. It also touches **Open/Wildcard** via a
DataHub Skill contributed upstream (see **Open-source contribution** below).

## Live demo
http://20.51.164.211/

## Demo video
<!-- TODO: YouTube/Vimeo link, under 3 minutes -->

## Project description
Impact Radar turns a plain-English change request — *"Rename customer_id to
cust_uid in the orders table"* — into a decision-ready answer in seconds: the
resolved DataHub asset, the full downstream blast radius (traced via real
lineage, not guesswork), an explainable Low/Medium/High risk score with named
reasons, and a mitigation plan tailored to the change type. On confirmation,
it writes the planned change back into DataHub through three independently
verified mechanisms — an appended description note, a full analysis
document, and that document linked to the affected downstream business-facing
assets — so the decision becomes durable, browsable catalog context instead
of a Slack message no one can find in six months.

Under the hood: a FastAPI/Python backend (`services/impact-engine`) that
talks to DataHub exclusively through DataHub's own `mcp-server-datahub` MCP
server — search, lineage, and enrichment tools, no bespoke wrapper — plus a
deterministic, auditable risk engine (never an opaque LLM score) and a real
Claude Agent SDK run driving DataHub's own `datahub-enrich` skill for the one
step that genuinely warrants an agent. The frontend (`services/frontend`,
React/TypeScript) is a 5-screen flow (input → optional disambiguation →
blast-radius graph → action plan → write-back result) built to be understood
in under 15 seconds. Data: a curated, seeded DataHub instance with dataset,
lineage, ownership, dashboard, and chart metadata across postgres/snowflake/
s3/dbt/tableau-style sources.

## Open-source contribution
Alongside the app, we distilled the same change-impact judgment into a
standalone, product-agnostic Claude Code skill,
`.claude/skills/datahub-change-impact/`, and opened it upstream against
`datahub-project/datahub-skills` as
[PR #72](https://github.com/datahub-project/datahub-skills/pull/72)
("feat: add datahub-change-impact skill") — **currently open, awaiting
maintainer review**, not yet merged. It composes `datahub-search` →
`datahub-lineage` → risk scoring → `datahub-enrich` into one workflow usable
directly in any Claude Code session, with no dependency on this app.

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
- `git`.
- [`uv`](https://docs.astral.sh/uv/) — manages Python 3.12 itself, no system
  Python needed. `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Node.js 20+.
- A DataHub instance (self-hosted or Cloud) reachable from your machine, with
  metadata already present (dataset schemas, lineage edges, ownership). See
  `docs/specs/00-datahub-tool-mapping.md`.
  - Self-hosted and unauthenticated (e.g. `datahub docker quickstart`):
    leave `DATAHUB_GMS_TOKEN` blank.
  - DataHub Cloud, or any authenticated instance: generate a Personal Access
    Token (Cloud UI → Settings → Access Tokens) for `DATAHUB_GMS_TOKEN`.
- Optional: an Anthropic API key — only required to exercise write-back
  (screen 4). The analysis path (screens 1-3: resolve → impact → risk →
  recommendations) works without one.

### 1. Clone
```bash
git clone https://github.com/debasisp05/impact-radar.git
cd impact-radar
```

### 2. Configure the DataHub connection
`services/impact-engine` spawns its own `uvx mcp-server-datahub@latest`
subprocess automatically (mutation tools enabled) when it starts — there's no
separate MCP server to run by hand. Just point it at your DataHub instance:
```bash
cd services/impact-engine
cp .env.example .env   # fill in DATAHUB_GMS_URL, DATAHUB_GMS_TOKEN, and
                        # (optional) ANTHROPIC_API_KEY
```

### 3. Run the backend
```bash
cd services/impact-engine
uv sync
uv run pytest tests/unit -v          # optional — offline, fixture-based sanity check
uv run uvicorn impact_engine.api.app:app --host 0.0.0.0 --port 8000
```
Serves `contracts/impact-api.yaml`'s 3 endpoints at `http://localhost:8000`.

Skip `uv run pytest tests/integration` unless you mean to run it — those
tests run live against whatever `DATAHUB_GMS_URL` points to, including a
write-back test that performs real mutations on that instance.

### 4. Run the frontend
```bash
cd services/frontend
cp .env.example .env   # set VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev
```
Runs against a built-in mock API matching `contracts/impact-api.yaml` by
default — no backend required to explore the UI. Setting `VITE_API_BASE_URL`
(see `services/frontend/.env.example`) swaps to the real backend from step 3;
no frontend code changes needed.

### 5. Try a demo scenario
Against the curated, seeded demo environment this project was built against,
the canonical scenario works out of the box:
> Rename customer_id to cust_uid in the orders table.

Against a different DataHub instance (e.g. your own DataHub Cloud org), that
exact text won't resolve to anything — its data won't have an `orders` table
named that. Instead, browse your own catalog first (the app's left-pane asset
tree, or DataHub's own search) for a table/column with a few hops of
downstream lineage, then type a request against that, e.g. "Rename `<column>`
to `<new_name>` in the `<table>` table."

### 6. Verify write-back independently
After confirming write-back on screen 4, open the same asset directly in your
DataHub instance's own UI and confirm the description note / analysis
document actually landed — the result screen already tells you what
Impact Radar independently verified (`applied_as`), but seeing it in DataHub
itself closes the loop. The downstream-document-link mechanism has a known
few-minutes view-cache lag on DataHub's side; "not yet visible" right after
confirming isn't a failure.

## License
Apache 2.0 — see `LICENSE`.
