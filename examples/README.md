# Sample output — canonical demo scenario

Everything in this folder was captured from a real, live run of the
canonical demo scenario against the seeded DataHub instance (not a mock):

> "Rename customer_id to cust_uid in the orders table."

## Files

- **`write-back-result.json`** — the exact `WriteBackResult` the backend
  returned from `POST /api/change-request/{id}/write-back`. This particular
  captured run only confirmed 1 of the 3 write-back mechanisms
  (`applied_as: "description"`) within its verification retry budget — see
  **Write-Back Mechanisms** in `docs/PRD.md` for why: mechanism 3 (the
  downstream document link) is checked against a DataHub view with a known
  few-minutes cache lag, so it's common for a single run to confirm fewer
  than 3/3 even when the underlying writes succeed. Runs that wait out the
  cache lag, or a second `get_entities`/`search_documents` check a few
  minutes later, typically show all three. Treat this file as an honest
  sample of one run's *verified-at-response-time* state, not the mechanism's
  ceiling.
- **`orders-description-after-writeback.txt`** — the planned-change note
  that actually landed in DataHub's `editableProperties.description` on the
  `orders` dataset, fetched live via `get_entities` after the run. Write-back
  always appends, never overwrites, so this field is a durable, growing audit
  trail across every analysis ever run for the asset — this file shows the
  newest entry.
- **`screenshots/1-impact-view-canvas.png`** — the blast-radius graph (screen
  2), with nodes labeled `platform.tablename` (e.g. `postgres.orders`,
  `dbt.order_details`, `tableau.Orders By Day`) so it's clear at a glance
  which physical system each downstream hop lives in.
- **`screenshots/2-execution-log-resolve-detail.png`** — the right-hand
  execution-log pane during the INTENT/RESOLVE stage, showing the actual
  DataHub MCP calls being made in real time (`search`, `get_entities`,
  platform resolution), not just a spinner.
- **`screenshots/3-write-back-result.png`** — the write-back result screen,
  with the execution log streaming the `datahub-enrich` agent's real
  tool-by-tool activity (`ToolSearch` → `update_description` → `get_entities`
  verify) as it happened, and the asset tree on the left showing the
  `orders` node highlighted `UPDATED`.

## Reproducing this

Follow the README's setup instructions, run the backend against a seeded
DataHub instance, and submit the sentence above on screen 1. The full
end-to-end run (search → lineage → risk → recommendations → write-back) is
well under the hackathon's 10-second budget for the analysis path; write-back
itself (driving the real `datahub-enrich` skill as an agent run) takes
longer since it's a multi-turn tool-calling loop — that's exactly what
`screenshots/3-write-back-result.png` is showing happening live.
