# Spec 00: DataHub Connection & Tool Mapping

## This replaces "build our own MCP server"
DataHub already ships a production MCP server (`mcp-server-datahub`). We are an
**MCP client** of it — we do not build, wrap, or reimplement it. Building a
bespoke wrapper around DataHub's own search/lineage APIs would score against us
on the hackathon's Originality criterion ("rebuilding [shipped features] as if
from scratch isn't [welcome]").

## Skills vs. tools — use both, for different jobs
DataHub's MCP server gives raw tools (discrete actions). DataHub's **Skills**
give instructions for chaining those tools into judgment-aware workflows.
For Impact Radar:
- **`datahub-enrich`** — use this to implement write-back
  (`06-writeback-service.md`). It already knows how to propose a before/after
  metadata change and apply it only on approval, which is exactly the
  confirm-then-persist behavior screen 4 needs. Don't hand-roll a separate
  confirmation flow around raw `add_structured_properties`/`update_description`
  calls when this skill already does it.
- **`datahub-quality`** — optional stretch enhancement to the risk engine
  (`04-risk-engine.md`), not core MVP scope. The PRD's own Roadmap After MVP
  names this exact enhancement ("add quality-signal overlay... to increase
  risk sensitivity when impacted assets already show issues"). Only build this
  after the canonical demo scenario works end-to-end without it. Some
  `datahub-quality` capabilities (creating new checks) are DataHub
  Cloud-specific; reading existing assertions/incidents works on OSS too —
  confirm which you're running against before committing to scope here.

Install alongside the MCP server:
```bash
npx skills add datahub-project/datahub-skills -a claude-code
# or: claude plugin install datahub-skills
```

## Connection (self-hosted, for local dev and the demo environment)
Requires `uv`/`uvx` installed.

```bash
claude mcp add datahub \
  -e DATAHUB_GMS_URL="<your-datahub-url>" \
  -e DATAHUB_GMS_TOKEN="<your-datahub-token>" \
  -- uvx mcp-server-datahub@latest
```

For the hosted demo app (not just local Claude Code use), `impact-engine` runs
the same `mcp-server-datahub` process (or points at a DataHub Cloud managed
endpoint) and connects as an MCP client via the Python/TS MCP SDK — same tool
surface either way.

Mutation tools (needed for write-back) require the MCP server to be started
with `TOOLS_IS_MUTATION_ENABLED=true`.

## Tool mapping — which real DataHub tool backs which component

| Our component | Real DataHub MCP tool(s) | Notes |
|---|---|---|
| Asset resolver (`02-asset-resolver.md`) | `search` (structured `/q` syntax, boolean/field filters), `get_entities` | `search` returns candidates; `get_entities` batch-fetches full metadata for disambiguation + owner data |
| Column-level resolution | `list_schema_fields` | Use when `search` results truncate schema fields |
| Impact engine (`03-impact-engine.md`) | `get_lineage` (downstream, hop control, column-level), `get_lineage_paths_between` | `get_lineage` for the blast-radius list/graph; `get_lineage_paths_between` if you need the exact transformation path for a specific downstream asset |
| Risk engine (`04-risk-engine.md`) | none directly — deterministic custom logic over `get_lineage`/`get_entities` output | Must stay auditable code, not an LLM guess, per the PRD's explainability requirement |
| Recommendation engine (`05-recommendation-engine.md`) | none directly — custom logic, or agent reasoning constrained to the risk tool's structured output | |
| Write-back (`06-writeback-service.md`) | **Use the `datahub-enrich` skill** (wraps `add_structured_properties` (primary — structured, queryable planned-change record), `update_description`, `add_tags`) | Skill already implements propose-diff-then-confirm; requires `TOOLS_IS_MUTATION_ENABLED=true`; DataHub annotates the underlying mutation tools `readOnlyHint: false` |
| Risk signal enhancement (stretch, post-MVP) | **`datahub-quality`** skill — check open incidents/failed assertions on downstream assets | Matches PRD's own Phase 2 roadmap item; build only after the MVP risk model works |

## Recommended backend shape: an actual agent, not just a pipeline
Given the hackathon's "Agents That Do Real Work" framing and its judging
weight on meaningful, agentic use of DataHub, prefer building `impact-engine`
as a Claude agent (Claude Agent SDK) with:
- DataHub's real MCP server registered as a tool source (search, get_entities,
  get_lineage, get_lineage_paths_between, and the mutation tools above)
- One custom deterministic tool for risk scoring (not delegated to the LLM)
- The agent orchestrates: parse intent -> call search/get_entities to resolve
  -> call get_lineage for blast radius -> call the risk-scoring tool -> reason
  over the result for recommendations -> call the mutation tool on user
  confirmation

This is still fully spec-driven: each spec file below still defines the
contract for what that step must produce, whether it's implemented as
hand-written code or as an agent step calling a tool.

## Acceptance criteria
1. `claude mcp add datahub ...` (or the hosted equivalent) connects
   successfully and `search("orders")` returns the seeded dataset.
2. Mutation tools are reachable and gated behind an explicit confirmation step
   in the flow — never fired automatically.
3. Every real DataHub tool call used by `impact-engine` is named explicitly in
   that component's own spec file (no undocumented tool usage) — useful both
   for your own build discipline and for judges reading the repo.
