# Spec: Write-Back Service (services/impact-engine/writeback_service)

## Purpose
Persist the planned change as durable context in DataHub metadata once the
user confirms it on screen 3, so future users inherit the decision rationale
instead of it living only in a chat or ticket.

## Depends on
The **`datahub-enrich` skill** (see `docs/specs/00-datahub-tool-mapping.md`),
which wraps DataHub's mutation tools — primarily `add_structured_properties`
(structured, queryable planned-change record), with `update_description`
and/or `add_tags` for human-readable visibility. Requires the MCP server
started with `TOOLS_IS_MUTATION_ENABLED=true`. Consumes the full analysis
(intent, resolved asset, risk tier) to build the note.

Use the skill's own propose-diff-then-confirm workflow rather than hand-rolling
a separate confirmation step — it already shows a before/after metadata plan
and applies only on approval, which is exactly what screen 4 needs.

## Input / Output
Input: `analysis_id` (looked up from the earlier `/api/change-request` call),
implicitly the stored intent + resolved asset + risk tier for that analysis.
Output: `WriteBackResult` shape from `contracts/impact-api.yaml`.

## Functional requirements
- Compose a human-readable note summarizing: what change is planned, when it
  was analyzed, the risk tier, and the key downstream impact — this is the
  actual content persisted into DataHub, so it should read like something a
  future engineer would want to find.
- Drive the `datahub-enrich` skill with the planned-change note, targeting a
  structured property as the primary mechanism (queryable later, not just
  readable), layering `update_description` and/or `add_tags` for human
  visibility in the catalog UI. Record which mechanism(s) were actually used
  and surface that back to the UI so the confirmation screen is accurate about
  what happened. The skill's mutation calls only fire after explicit user
  confirmation on screen 4 — never automatically.
- Must handle and surface failure clearly (`success: false` + `error`) rather
  than silently reporting success.

## Acceptance criteria
1. For the canonical demo scenario, after confirming write-back, re-querying
   the asset's metadata (via `get_entities`) shows the planned rename note
   actually persisted as a structured property (and description/tag if used)
   — verify this by actually checking, not by trusting the write-back call's
   return value alone.
2. `WriteBackResult.summary` is human-readable and mentions the specific
   asset, change, and risk tier — suitable to show directly on screen 4.
3. A simulated DataHub write failure surfaces `success: false` with a
   meaningful `error`, and the UI has something sensible to show for it.

## Out of scope
No versioned rollback of write-backs. No approval workflow beyond the single
user confirming in the UI.
