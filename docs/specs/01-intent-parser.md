# Spec: Intent Parser (services/impact-engine/intent_parser)

## Purpose
Convert a free-text change request into a structured intent object: operation
type, target asset reference, and optional field name(s). First step in the
`/api/change-request` flow.

## Depends on
Nothing else in this repo (pure text -> structure). Does not call the MCP
server.

## Input / Output
Input: raw string, e.g. `"Rename customer_id to cust_uid in the orders table."`
Output: the `intent` object shape defined in `contracts/impact-api.yaml`
(`ChangeAnalysis.intent`):
```json
{
  "change_type": "rename_column",
  "target_asset_text": "orders",
  "field_name": "customer_id",
  "new_field_name": "cust_uid"
}
```

## Functional requirements
- Must support exactly the three MVP change types from the PRD's Supported
  Change Types table: rename column, drop column, deprecate dataset/table.
  Anything else must produce a clear "unsupported change type" result (maps to
  the API's 422 response), not a best-effort guess.
- Must extract: change type, target asset name (table/dataset reference), and
  field name(s) where applicable (both old and new name for rename).
- Should be robust to the natural phrasing variance in the PRD's example
  inputs list, but does not need general NLU — a small set of pattern/LLM-based
  rules covering rename/drop/deprecate phrasing is sufficient for the MVP.

## Acceptance criteria
1. `"Rename customer_id to cust_uid in the orders table."` ->
   `change_type=rename_column, target_asset_text=orders, field_name=customer_id,
   new_field_name=cust_uid`. This is the canonical demo input — get this exact
   phrasing rock-solid first.
2. `"Drop the loyalty_status column from customer_profile."` ->
   `change_type=drop_column, target_asset_text=customer_profile,
   field_name=loyalty_status`.
3. `"Deprecate the customer_features table."` ->
   `change_type=deprecate_dataset, target_asset_text=customer_features`.
4. `"Replace the pipeline logic for X"` -> unsupported-change-type result, not
   a silent misclassification into one of the three supported types.

## Out of scope
No multi-change-in-one-request parsing. No ambiguous natural language beyond
the three supported change types.
