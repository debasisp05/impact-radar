# Spec: Asset Resolver (services/impact-engine/asset_resolver)

## Purpose
Take the intent object's `target_asset_text` (and optional `field_name`) and
resolve it to a canonical DataHub asset URN, disambiguating when multiple
candidates match.

## Depends on
DataHub's real MCP tools `search` and `get_entities` (see
`docs/specs/00-datahub-tool-mapping.md`), plus `list_schema_fields` when
`search` results truncate schema fields.

## Input / Output
Input: `target_asset_text`, optional `field_name`.
Output: either a single resolved asset (feeds `ChangeAnalysis.resolved_asset`
in `contracts/impact-api.yaml`) or a candidate list (feeds
`DisambiguationRequired`, API status 300).

## Functional requirements
- Call `search` with the target text (structured `/q` syntax supports
  wildcard/field/boolean filters); if `field_name` is present, prefer
  candidates whose schema includes that field.
- If exactly one high-confidence candidate exists, resolve automatically.
- If multiple plausible candidates exist, return them as `DisambiguationRequired`
  with each candidate's match confidence — the UI must show these as options
  rather than the backend guessing (per PRD Functional Requirement #2).
- After resolving, call `get_entities` (batch) to attach owners and confirm
  the field exists, populating `resolved_asset.owners`; fall back to
  `list_schema_fields` if the field isn't present in the initial result.

## Acceptance criteria
1. `target_asset_text="orders"` with the demo seed data resolves to exactly one
   candidate (the seeded `orders` dataset) with `match_confidence` reflecting
   an exact match, and `field_name="customer_id"` is confirmed present in that
   dataset's schema fields.
2. A deliberately ambiguous seeded name (if you seed one for testing) returns
   `DisambiguationRequired` with 2+ candidates, not a silent pick of the first
   result.
3. `resolved_asset.owners` is populated from real seeded ownership metadata,
   not hardcoded.

## Out of scope
No fuzzy matching beyond what DataHub search itself provides. No cross-platform
identity resolution beyond the curated demo environment.
