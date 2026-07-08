# Spec: Impact Engine (services/impact-engine/impact_engine)

## Purpose
Given a resolved asset, retrieve and compile the downstream blast radius:
affected datasets, jobs, dashboards, and charts, plus a renderable graph
structure for the UI.

## Depends on
DataHub's real MCP tools `get_lineage` (downstream, hop control, column-level)
and `get_lineage_paths_between` for exact transformation paths (see
`docs/specs/00-datahub-tool-mapping.md`). Consumes the resolved asset from the
asset resolver.

## Input / Output
Input: resolved asset URN, optional `field_name` for column-level scoping.
Output: `ChangeAnalysis.impact` shape from `contracts/impact-api.yaml`
(downstream asset list + `graph.nodes`/`graph.edges` for rendering).

## Functional requirements
- Call `get_lineage` (direction=downstream), choosing a traversal depth that keeps
  the resulting graph readable in one screen (PRD open question — default to
  something like depth 3 and revisit only if the demo graph is too sparse or
  too cluttered).
- Compile the downstream blast radius from **table-level** `get_lineage` (no
  column scoping) as the primary source. Column-level lineage in the seeded
  instance is known to under-report (e.g. `orders.customer_id` → downstream
  misses `ORDER_DETAILS` despite the column existing there) — never use
  `field_name`/`column` scoping to *narrow* the returned asset list, only to
  annotate which downstream assets have a confirmed direct column-level link
  (an optional precision signal, per the risk engine's "column-level
  specificity" reason).
- Compile results into: `total_downstream_count`, the flat `downstream_assets`
  list (with `entity_type`, `hop_distance`, `is_business_facing`), and a
  node/edge graph structure the frontend can render directly without further
  transformation.
- Node `risk_color` in the graph output is populated by the risk engine's
  per-asset signals, not computed here — this component's job stops at
  compiling the raw blast radius; keep the responsibility boundary clean so
  risk logic lives in one place (see `05-risk-engine.md`).

## Acceptance criteria
1. For the seeded `orders` dataset / `customer_id` demo scenario, returns the
   known downstream pipelines, dashboards, and derivative datasets from the
   seed data — not an empty or truncated list. Verified against the live
   seeded instance 2026-07-08: table-level lineage on `snowflake.orders`
   correctly surfaces `ORDER_DETAILS` (2 hops → Looker dashboard suite);
   column-scoped lineage on `customer_id` alone does not.
2. `total_downstream_count` matches the length of `downstream_assets`.
3. `graph.nodes`/`graph.edges` round-trip correctly to a renderable diagram
   with no orphan edges (every edge's `source`/`target` exists as a node id).
4. Runs well within the shared 10-second end-to-end budget when chained after
   intent parsing and asset resolution.

## Out of scope
No ML model lineage simulation unless the seed data already includes reliable
model lineage. No multi-hop optimization beyond what's needed for one clear
demo graph.
