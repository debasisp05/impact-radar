**Impact Radar MVP PRD**

*Revised to reflect the built system — architecture, DataHub tool/skill
usage, and functionality are described as-implemented and live-verified
against the seeded DataHub instance, not just as originally planned.*

**Overview**

Impact Radar is a DataHub-powered change-risk agent that helps data
teams understand what will break before they rename a column, drop a
field, or deprecate a dataset. The product converts plain-English change
requests into a structured impact analysis, visual blast-radius map,
risk score, and recommended mitigation steps, then writes the planned
change back into DataHub — three independent ways — so the decision
becomes durable, browsable team context.

The MVP is intentionally narrow. It is built as a Claude Agent SDK
backend that talks to DataHub exclusively through DataHub's own
`mcp-server-datahub` MCP server — no bespoke wrapper, no raw GraphQL/REST
calls — composing DataHub's documented search, lineage, and enrichment
tool surface into one deterministic analysis pipeline plus one genuinely
agentic write-back step.

**Problem Statement**

Modern data failures are often caused by seemingly simple upstream
changes such as renaming a column, dropping a table, or modifying a
pipeline without understanding downstream dependencies. DataHub already
provides lineage and metadata context that can surface these
dependencies, but users still need to manually inspect graphs and infer
operational risk themselves.

This creates three practical problems:

-   Data engineers do not get a fast, plain-English answer to "what
    breaks if I change this?" even when the metadata exists.

-   Impact analysis is often fragmented across lineage views, ownership
    metadata, and asset pages rather than assembled into one decision
    workflow.

-   Planned changes are frequently discussed outside the catalog, so
    future users cannot easily inherit the rationale unless the decision
    is written back into metadata.

**Product Goal**

The MVP goal is to let a user submit a natural-language change request
and receive, within seconds, a trusted answer containing four outputs:
the resolved target asset, the downstream blast radius, a risk
classification, and an action plan. The system also lets the user
persist the planned change into DataHub as durable metadata context —
not as a single note, but as three complementary records (see
**Write-Back Mechanisms** below).

**Users**

Primary users:

-   Data engineers planning schema or pipeline changes.

-   Analytics engineers responsible for downstream models and
    dashboards.

-   Data platform teams governing change management and metadata
    quality.

-   Technical leads reviewing risky upstream changes before release.

Secondary users:

-   BI owners who need visibility into potential dashboard impact.

-   Data governance teams who want planned changes captured in the
    catalog.

**Hackathon Positioning**

The hackathon is centered on building AI agents with DataHub's
open-source context platform, and judging explicitly rewards meaningful,
agentic use of DataHub's MCP Server/context graph and writing back to
it — not just reading metadata once. Impact Radar's write-back path is
built as an actual Claude Agent SDK agent run (not a scripted API call)
driving the real `datahub-enrich` skill, and it persists three
independent, verified records rather than one. See **DataHub Skills &
Tool Mapping** for exactly which tools back which part of the product.

**In Scope**

The MVP includes the following capabilities:

-   Plain-English input for change requests: column rename, column
    drop, and dataset deprecation.

-   Asset resolution using DataHub metadata search, with disambiguation
    when multiple candidates match.

-   Downstream impact retrieval using DataHub lineage, with column-level
    confidence annotation when available.

-   Risk scoring using simple, explainable heuristics — including
    per-node severity refinement by hop distance for pipeline jobs.

-   Visual blast-radius display of impacted downstream assets, with a
    left-pane browsable asset tree and a real-time execution-log pane.

-   Owner and impacted-asset summary.

-   Recommended mitigation actions based on change type and impact
    pattern.

-   Write-back of the planned change into DataHub metadata through three
    independent, individually-verified mechanisms: an appended
    description note, a standalone analysis document, and that document
    related to the top downstream business-facing assets.

**Out of Scope**

The MVP will not include:

-   Full remediation automation.

-   Slack, Jira, or email delivery integrations.

-   Comprehensive ML model impact simulation — additionally confirmed
    live that `impact_engine/compiler.py` only maps `DATASET`,
    `DATA_JOB`, `DASHBOARD`, and `CHART` entity types; ML lineage
    (`mlModel`, `mlFeature`, etc.) is dropped by design.

-   Multi-change scenario optimization.

-   Broad cross-platform support claims beyond the curated demo
    environment.

-   `type_change` and `add_column` change types (a competing hackathon
    submission covers these; deliberately out of scope here per this
    project's own Supported Change Types table — see root `CLAUDE.md`).

-   Reading existing DataHub Quality signals (open incidents / failing
    assertions) as a risk-scoring input. This was planned as a Phase 2
    stretch (`docs/specs/08`) but is **confirmed not runnable against
    the current seeded instance** — the MCP server's own startup log
    reports `Data Quality Tools DISABLED`. Revisit only if the demo
    environment changes.

These exclusions keep the demo reliable and aligned to what lineage
metadata can prove in the chosen setup.

**User Stories**

**Core stories**

-   As a data engineer, I want to describe a planned upstream change in
    plain English so that I do not need to manually traverse lineage
    graphs first.

-   As a platform owner, I want to see every downstream dataset, job,
    dashboard, or chart affected by the change so that I can assess
    operational risk before deployment.

-   As a reviewer, I want a clear low/medium/high risk rating with an
    explanation so that I can approve, delay, or redesign the change
    quickly.

-   As a steward, I want to record the planned change back into DataHub
    so that future users inherit the decision context — including
    people browsing the *downstream* assets, not just the changed one.

**Nice-to-have stories**

-   As a user, I want the system to show confidence in its answer based
    on the available metadata coverage.

-   As a user, I want impacted assets prioritized by severity so that I
    know what to check first.

**Supported Change Types**

| Change type | Supported in MVP | Reason |
|---|---|---|
| Rename column | Yes | High-frequency, intuitive demo, strong impact-analysis story |
| Drop column | Yes | Clear blast-radius implications across downstream consumers |
| Deprecate dataset/table | Yes | Natural fit for catalog write-back workflows |
| Replace pipeline logic | No | Higher ambiguity for a first MVP |
| Type change / add column | No | Deliberately out of scope for this MVP (see Out of Scope) |
| ML feature/table migration | No | ML lineage entity types are explicitly dropped by the impact engine |

**Functional Requirements**

**1. Natural-language intake**

The product accepts a free-text change request (`intent_parser`). The
system parses the request into a structured intent object
(`change_type`, `target_asset_text`, `field_name`, `new_field_name`)
via `impact_engine.intent_parser.parser.parse_intent`. Question-style
lead-ins ("Is it safe to...", "What happens if I...") and trailing "?"
are stripped before matching, so question-phrased requests still
resolve.

Example inputs:

-   "Rename customer_id to cust_uid in orders."

-   "Drop the loyalty_status column from customer_profile."

-   "Deprecate the customer_features table."

-   "What breaks if I rename customer_id in orders?" (question-phrased,
    still resolves to `rename_column`)

**2. Asset resolution**

The system searches DataHub metadata (`search` + `get_entities` MCP
tools, via `asset_resolver.resolver`) to identify the canonical target
asset, scoring candidates and collapsing same-named results across
platforms by a configured platform priority (`postgres` > `snowflake` >
`s3` in the demo environment). If multiple genuinely distinct candidates
remain, the UI shows a disambiguation screen with candidates and a
message that distinguishes "no close match, showing closest guesses"
from "multiple assets genuinely match."

**3. Lineage-based impact analysis**

Once the asset is resolved, the system retrieves downstream lineage via
the `get_lineage` MCP tool (`impact_engine.compiler.compile_impact`),
paginating until DataHub reports no more results. When a specific column
is named, a second, column-scoped `get_lineage` call annotates each
downstream asset with `column_level_confirmed` — live-confirmed on the
seeded instance that column-level lineage under-reports relative to
table-level (5 confirmed vs. 41 total for the canonical scenario), so
an unconfirmed asset is explicitly labeled "unconfirmed, not
unaffected," never silently dropped.

**4. Risk classification**

The system assigns a Low, Medium, or High risk score
(`risk_engine.scoring.assess_risk`), explainable via named signals:
downstream asset count, presence of business-facing assets (dashboards/
charts), presence of pipeline jobs, and missing owner metadata on the
source asset. Concrete thresholds (tuned against the canonical demo
scenario, not arbitrary):

-   **Low**: ≤2 downstream assets, ownership present, no
    dashboards/charts impacted.

-   **Medium**: ≥3 downstream assets, or at least one pipeline job
    affected, or a business-facing asset with ownership present, or
    missing owner metadata alone.

-   **High**: ≥2 business-facing assets affected, or a business-facing
    asset with no ownership metadata, or a broad footprint (≥15
    downstream assets).

Every reason string is concrete (names actual assets or counts) —
`assess_risk` never emits a generic "High risk" with no supporting
signal.

**5. Per-node severity refinement (blast-radius graph)**

Beyond the single overall risk tier, each node in the blast-radius graph
gets its own `risk_color` (`risk_engine.scoring.assign_node_risk_colors`):
dashboards/charts are always colored `high` regardless of distance from
the changed asset (business-facing visibility doesn't diminish with hop
count — live-confirmed the canonical demo's dashboards/charts all sit at
hop 7+, so a distance-based downgrade there would misleadingly soften
the graph despite an overall High tier). Pipeline jobs are refined by
hop distance: a job 1-2 hops away (`medium`) is more likely to break
than the same job type 3+ hops away (`low`), reflecting that
intermediate transformations can absorb or reshape a change before it
reaches a distant job. Plain datasets stay `low` regardless of distance.

**6. Action recommendations**

The system generates a short list of recommended next steps tailored to
the change type (`recommendation_engine.generator`), scaled by risk
tier: rename → dual-write/alias period, owner notification, dashboard
mapping verification, and (Medium/High) phased cutover; drop → owner
notification, pipeline-consumer check, and (if business-facing assets
are affected) a deprecation window; deprecate → stakeholder sign-off,
migration path definition, sunset-timeline communication, and (Medium/
High) a phased, read-only sunset period.

**7. Visual blast-radius map**

The UI renders an impact graph (`BlastRadiusGraph.tsx`) showing the
changed asset and downstream nodes, color-coded by risk, with zoom
controls (auto-fit by default, 50%-200% range) and platform-qualified
labels (e.g. `postgres.orders`, not just `orders`) so a judge can see
which physical system each hop lives in at a glance.

**8. Browsable asset tree**

A left-pane collapsible asset tree (`AssetTreePane.tsx`, backed by
`GET /api/assets` and `GET /api/assets/detail`) lets a user explore
datasets, columns, and documentation before running an analysis — a
read-only DataHub browse experience independent of the core
analysis flow.

**9. Real-time execution log**

A right-pane execution-log stream (`ExecutionLogPane.tsx`, backed by
`GET /api/change-request/{id}/events`) shows each pipeline stage's
actual DataHub tool calls as they happen — including, during write-back,
the agent's own tool-use activity (`Agent → calling save_document`,
etc.) — so the UI demonstrates genuine agentic activity, not a generic
spinner.

**10. Write-back to DataHub**

The system persists the planned change into DataHub via three
independent, individually-verified mechanisms once the user confirms.
See **Write-Back Mechanisms** below for full detail.

**Non-Functional Requirements**

-   Response time target for the demo flow: under 10 seconds for the
    primary scenario (**analysis path only** — intent → resolve →
    impact → risk → recommendations). Live-measured baseline:
    `resolve_asset` ~1.05s + `compile_impact` ~1.19s ≈ 2.24s, leaving
    real headroom. Write-back is explicitly **outside** this budget (see
    below) and can take up to ~4 minutes worst case.

-   The UI must be understandable without training; a judge should
    understand the output in under 15 seconds.

-   The risk explanation must be human-readable and auditable — every
    tier carries named reasons, never an opaque score.

-   The app must be hosted and easily accessible through a project URL.

-   The demo must operate reliably on the curated seeded DataHub
    environment with known lineage coverage.

**UX Requirements**

The product uses a five-screen flow (four in the original plan, plus a
conditional disambiguation screen):

| Screen | Purpose | Key elements |
|---|---|---|
| Input (`ScreenInput.tsx`) | Collect change request | Text box, pre-filled canonical demo prompt, submit action |
| Disambiguation (`ScreenDisambiguation.tsx`, conditional) | Resolve ambiguous asset names | Candidate list, confidence indicator, "no close match" vs. "multiple genuine matches" messaging |
| Impact view (`ScreenImpact.tsx`) | Show downstream blast radius | `BlastRadiusGraph` (zoomable), `AssetTreePane` (browse), `ExecutionLogPane` (live tool calls), risk badge with reasons |
| Action plan (`ScreenActionPlan.tsx`) | Tell user what to do next | Recommendations, confidence note |
| Write-back result (`ScreenWriteBack.tsx`) | Confirm persistence | `applied_as` mechanism summary, success/failure state |

The product optimizes for speed of comprehension over exhaustive graph
exploration — deliberately no pan/drag complexity in the graph, per
`services/frontend/CLAUDE.md`.

**System Design**

**High-level flow (as implemented)**

1.  User submits a natural-language change request (or picks the
    pre-filled canonical demo prompt).

2.  `intent_parser.parse_intent` extracts change type and target asset
    text — no DataHub call.

3.  `asset_resolver.resolve_asset` calls DataHub `search` +
    `get_entities` to resolve the canonical asset (or returns
    `DisambiguationRequired`).

4.  `impact_engine.compile_impact` calls DataHub `get_lineage`
    (paginated, optionally column-scoped) to compile the downstream
    blast radius and build the graph.

5.  `risk_engine.assess_risk` computes the Low/Medium/High tier with
    named reasons — pure function, no DataHub call, no LLM.

6.  `risk_engine.assign_node_risk_colors` refines each graph node's
    color — pure function, no DataHub call.

7.  `recommendation_engine.generate_recommendations` produces the
    action plan — pure function, no DataHub call, no LLM.

8.  The API layer serializes and returns `ChangeAnalysis` to the
    frontend; the execution-log pane has been streaming each stage's
    tool calls throughout via `GET .../events`.

9.  User reviews the Impact view and Action plan, then confirms
    write-back.

10. `writeback_service.write_back` composes a description note and a
    full analysis document, then hands control to a real Claude Agent
    SDK run (`writeback_service.agent.run_enrich_agent`) driving the
    `datahub-enrich` skill's system prompt, scoped to exactly:
    `get_entities`, `list_schema_fields`, `update_description`,
    `add_tags`, `add_structured_properties`, `save_document`.

11. The agent calls `update_description` (append) on the source asset
    and `save_document` (related to the source **and** the top
    business-facing downstream assets) — the only place in the backend
    an LLM agent is in the loop.

12. `write_back` independently re-verifies every mechanism itself (see
    **Write-Back Mechanisms**) — the agent's own success claim is never
    trusted.

**Logical components**

| Component | Responsibility | DataHub tools called |
|---|---|---|
| Web UI | Input, asset browse tree, graph visualization, execution log, action panel, write-back confirmation | none (calls Impact Radar's own API) |
| Intent parser | Convert user text into a structured change request | none |
| Asset resolver | Search DataHub and disambiguate target asset | `search`, `get_entities`, `list_schema_fields` |
| Impact engine | Traverse downstream lineage and compile affected assets | `get_lineage` |
| Risk engine | Compute risk tier + explanation, and per-node severity color | none (deterministic code over prior components' output) |
| Recommendation engine | Generate mitigation guidance | none |
| Write-back service | Compose the planned-change record and drive the write-back agent, then independently verify | `get_entities` (before/after snapshot), `search_documents` (verification) |
| Write-back agent (`agent.py`) | The one LLM-agent step: actually persists the record | `update_description`, `save_document` |
| Asset catalog (`api/catalog.py`) | Read-only browse tree behind the frontend's asset tree pane | `search`, `get_entities` |

**Data Inputs**

The MVP depends on the following metadata being present in the demo
environment (all confirmed present in the current seeded instance):

-   Dataset metadata and schema fields.

-   Lineage edges across datasets, jobs, dashboards, and charts
    (confirmed live: canonical `orders` downstream = 41 assets across
    hops 1-9).

-   Ownership metadata where available (confirmed live: `orders` itself
    has none in the seed data — a deliberate risk-signal test case, not
    a gap).

-   Dashboard, chart, and job entities for a compelling blast radius.

-   DataHub Quality signals — **not currently available**: confirmed
    live that Data Quality Tools are disabled on the MCP server backing
    this instance. Any future revival of the quality-overlay roadmap
    item requires an instance with quality tools enabled first.

**DataHub Skills & Tool Mapping**

Impact Radar composes DataHub's real, documented Skills and MCP tools —
it does not reimplement search, lineage, or enrichment logic. This table
is the authoritative mapping from product capability to the exact
DataHub mechanism behind it (see also `docs/specs/00-datahub-tool-mapping.md`).

| Product capability | DataHub Skill composed | Real MCP tool(s) called | Notes |
|---|---|---|---|
| Asset resolution | `datahub-search` (pattern) | `search`, `get_entities`, `list_schema_fields` | Deterministic code, not an agent invocation — mirrors the skill's search-then-disambiguate workflow |
| Downstream impact | `datahub-lineage` (pattern) | `get_lineage` (`upstream=False`, paginated, optional `column` scoping) | `get_lineage_paths_between` deliberately not called — would cost up to one extra call per downstream asset, over budget |
| Risk scoring | none directly | none | Explicitly deterministic, auditable code per this PRD's own explainability requirement — never delegated to an LLM |
| Write-back | `datahub-enrich` (**real agent run**) | `update_description`, `save_document` | The one component actually driven as a Claude Agent SDK agent against the real skill's system prompt (vendored in `skill_prompt.py`) — not a scripted call |
| Write-back verification | none (independent check) | `get_entities`, `search_documents` | Deliberately bypasses the agent's own success claim |
| Quality-signal risk enhancement | `datahub-quality` (considered, not built) | n/a | Confirmed unavailable: `Data Quality Tools DISABLED` on this MCP server |
| Asset browse tree | `datahub-search` (pattern) | `search`, `get_entities` | Read-only, independent of the analysis flow |

**Real DataHub MCP tools observed on this server (19 total)**, for
reference: `search`, `get_lineage`, `get_dataset_queries`,
`get_entities`, `list_schema_fields`, `get_lineage_paths_between`,
`search_documents`, `grep_documents`, `add_tags`, `remove_tags`,
`add_terms`, `remove_terms`, `add_owners`, `remove_owners`,
`set_domains`, `remove_domains`, `update_description`,
`add_structured_properties`, `remove_structured_properties`,
`save_document`. Impact Radar calls 8 of these
(`search`, `get_entities`, `list_schema_fields`, `get_lineage`,
`update_description`, `save_document`, `search_documents`, plus
`add_tags`/`add_structured_properties` are wired in `datahub_client.py`
but **not** invoked by write-back — live-confirmed neither fits a
free-text planned-change note without pre-existing tag/property
definitions the seeded instance doesn't have). `get_dataset_queries`
exists and is enabled but is not currently used (see **Roadmap**).

**New Skill Developed: `datahub-change-impact`**

Staged at `.claude/skills/datahub-change-impact/` — a standalone,
product-agnostic Claude Code skill intended for upstream contribution to
`datahub-project/datahub-skills`, **not** part of Impact Radar's own
runtime. It distills the same judgment `impact_engine` implements as
application code into agent instructions anyone can use directly in a
Claude Code session, with no dependency on this app or its branding.

It composes four existing/considered DataHub Skills into one workflow:

1.  Classify the change (rename / drop / deprecate).
2.  Resolve the target via `datahub-search`.
3.  Trace the downstream blast radius via `datahub-lineage`, noting
    explicitly when the trace falls back from column-level to
    table-level confidence.
4.  Score risk with the same transparent, named-signal heuristic as
    `impact_engine` (never a black-box tier).
5.  Propose a mitigation plan tailored to change type and risk tier.
6.  On explicit user confirmation only, hand off to `datahub-enrich` to
    persist the analysis as durable catalog context.

**Status:** developed, staged, and opened upstream as
[PR #72](https://github.com/datahub-project/datahub-skills/pull/72)
(`feat: add datahub-change-impact skill`) against
`datahub-project/datahub-skills`. Verified during development that it
overlaps with several other hackathon submissions' skill proposals in the
same `datahub-skills` repo (schema-change-impact is a popular hackathon
theme) — the most complete of those, PR #54 ("datahub-impact"), was
reviewed in detail and informed two of this project's own improvements
(see **Write-Back Mechanisms**) rather than being duplicated; the overlap
is flagged proactively in PR #72's own description.

**API and Integration Expectations**

Impact Radar exposes its own HTTP API (`contracts/impact-api.yaml`),
consumed by the frontend — this is *not* the DataHub API itself, which
the backend alone talks to via MCP.

| Endpoint | Purpose |
|---|---|
| `POST /api/change-request` | Submit a plain-English change request; drives intent → resolve → impact → risk → recommendations in one call |
| `POST /api/change-request/{id}/resolve-candidate` | Pick a candidate asset when resolution was ambiguous |
| `POST /api/change-request/{id}/write-back` | Persist the planned change (screen 4); only ever fires on explicit user confirmation |
| `GET /api/change-request/{id}/events` | Poll the real-time execution log (additive to the frozen contract) |
| `GET /api/assets` | Browse datasets by query, grouped by platform (asset tree roots, additive) |
| `GET /api/assets/detail` | Columns + documentation for one asset (asset tree node expansion, additive) |

**Write-Back Mechanisms**

This is the most-revised part of the original PRD: write-back was
originally scoped as "a metadata update," singular. It now persists
**three** independent, individually-verified records, discovered and
built out iteratively against live constraints of the seeded instance:

1.  **Description note** (`update_description`, `operation=append`) on
    the source asset — a short, human-readable planned-change note
    carrying a unique `ref:<hex>` id.

2.  **Analysis document** (`save_document`, `document_type=Analysis`) —
    a full markdown record (resolved asset, risk tier + reasons,
    complete downstream table) related to the source asset. Added
    after live-confirming `add_tags`/`add_structured_properties` both
    require pre-existing definitions the seeded instance's 6 tags and 5
    structured properties don't semantically fit — `save_document`
    needs no such pre-registration.

3.  **Downstream document link** — the *same* analysis document is also
    related (`save_document`'s `related_assets`) to the top 2-3
    closest business-facing downstream assets, so the blast radius
    itself carries visible context, not just the changed asset. This
    was originally attempted as a second `update_description` call per
    downstream asset (mirroring mechanism 1) — live-testing found
    DataHub's `updateDescription` mutation only supports
    `dataset`/`schemaField` resource types and errors outright
    ("Unsupported resource type") on `dashboard`/`chart`, which is
    exactly what business-facing downstream assets are. `related_assets`
    has no such restriction.

**Verification, not trust:** none of the three mechanisms are taken on
the agent's word. Mechanism 1 is checked via an independent
`get_entities` before/after diff. Mechanism 2 is checked via
`search_documents` keyed on the unique `ref`. Mechanism 3 is checked via
each downstream asset's own `relatedDocuments` aspect. Mechanism 3's
check is deliberately conservative: this specific DataHub view was
live-confirmed to lag by **minutes**, not seconds (the MCP server logs
`Default view application ENABLED, cache TTL: 5 minutes`), so
write-back only claims the downstream link in its result if it actually
observes it within a short retry budget — an unclaimed mechanism does
not mean the underlying write failed, only that it couldn't be
confirmed before the response had to return. The result screen's
`applied_as` field always lists exactly what was independently
confirmed, e.g. `"description, document"` or
`"description, document, downstream document link (3/3 asset(s))"`.

**Risk Model Specification**

The risk model remains heuristic and transparent — no LLM, no opaque
score.

| Signal | Impact on risk |
|---|---|
| Number of downstream assets | ≥3 pushes to Medium; ≥15 alone pushes to High |
| Presence of dashboards/charts (business-facing) | ≥2 business-facing assets is High on its own; 1 with ownership present is Medium |
| Presence of jobs/pipelines | At least one job affected is Medium |
| Missing owner metadata on the source asset | Alone, Medium; combined with any business-facing impact, High |
| Column-level lineage confirmation | Never changes the tier — annotates confidence only. Unconfirmed is stated as "unconfirmed, not unaffected," reflecting known under-reporting in column-level lineage |
| Hop distance (per-node graph color only, not the overall tier) | Business-facing nodes stay `high` regardless of distance; pipeline jobs downgrade from `medium` to `low` beyond 2 hops |

The UI shows not only the score but the reasons behind it — every tier
carries at least one concrete, named reason (an asset name or a count),
never a generic "High risk" string.

**Success Metrics**

For hackathon evaluation, the MVP is considered successful if it
achieves the following:

-   A user can enter one of the supported change types and receive an
    intelligible answer end to end — live-verified via
    `tests/integration/test_api_live.py::test_canonical_demo_scenario_end_to_end_via_http`.

-   The app correctly resolves the canonical demo scenario without
    manual intervention.

-   The graph clearly shows downstream impact and ownership context,
    with per-node severity, not just a uniform blast-radius list.

-   The risk explanation feels credible and actionable, with named
    signals a reviewer can audit.

-   The planned change is written back into DataHub metadata via three
    independently-verified mechanisms, not one unverified call.

-   Judges can test the flow using a live URL or clearly documented
    setup path.

**Demo Scenario**

The primary demo scenario is, and must remain:

"Rename customer_id to cust_uid in the orders table."

Live-verified expected output against the seeded instance:

-   **Asset resolved:** `orders` dataset (postgres), `customer_id`
    column confirmed in schema.

-   **Downstream impact:** 41 downstream assets across hops 1-9 —
    datasets, 2 pipeline jobs (hops 1 and 3), 3 dashboards (hops 7/9),
    12 charts (hops 7/8). Column-level lineage confirms only 5 of the
    41 (under-reporting is expected and explicitly labeled, not hidden).

-   **Risk:** High — driven by 15 business-facing (dashboard/chart)
    downstream assets and no ownership metadata on the source asset.

-   **Action plan:** dual-write/alias period, owner notification,
    dashboard-mapping verification, phased hard cutover (High tier
    triggers the phased-cutover recommendation).

-   **Write-back:** all three mechanisms typically land — an appended
    description note on `orders`, a full analysis document, and that
    document related to the closest 2-3 business-facing downstream
    assets (subject to the view-cache caveat above for the third).

This scenario is ideal because it is easy to understand, common in
practice, visually demonstrable through lineage, and — critically — its
downstream footprint happens to stress-test every part of the system
(broad fan-out, mixed entity types, missing ownership, under-reporting
column lineage) rather than being an artificially clean case.

**Roadmap After MVP**

Phase 2 opportunities, re-prioritized based on what was actually built
and live-tested during MVP development:

-   **SQL usage signal** (`get_dataset_queries` — confirmed available
    and enabled on this MCP server, currently unused). Would let the
    risk engine distinguish "this column is a JOIN key downstream" from
    "this column merely appears in a SELECT." Requires either a
    deterministic SQL-parsing heuristic (to keep the risk engine
    LLM-free, per this PRD's own explainability requirement) or
    accepting added per-asset latency — needs a live timing check
    before committing, the same way the ownership-signal idea below was
    evaluated and rejected.

-   **Per-asset ownership as a graph-severity signal** — evaluated and
    **explicitly rejected**: live-measured at 1.6-2.7s for a batched
    `get_entities` call even scoped to business-facing-only assets, on
    top of an already ~2.24s resolve+compile baseline against the hard
    10s analysis budget. Not worth the risk to the one scenario that
    must never break. Revisit only if the budget changes or the call
    can be made non-blocking.

-   **Quality-signal overlay** (`datahub-quality`) — blocked, not just
    deprioritized: confirmed live that Data Quality Tools are disabled
    on this MCP server. Revisit only against an instance with quality
    tools enabled.

-   Add notification drafts for Slack or Jira.

-   Add before/after graph simulation.

-   Extend support to pipeline changes and ML assets when metadata
    coverage is strong enough — would also require extending
    `impact_engine.compiler`'s entity-type map beyond
    `DATASET`/`DATA_JOB`/`DASHBOARD`/`CHART`.

-   ~~Open the `datahub-change-impact` skill as an upstream PR to
    `datahub-project/datahub-skills`~~ **Resolved**: opened as
    [PR #72](https://github.com/datahub-project/datahub-skills/pull/72) —
    see **New Skill Developed** above. Awaiting maintainer review.

**Open Questions — resolved during MVP development**

-   ~~Which metadata field or enrichment pattern is best for storing
    planned change context?~~ **Resolved**: three complementary
    mechanisms (description note, analysis document, downstream
    document link) — see **Write-Back Mechanisms**.

-   ~~What lineage depth produces the best trade-off between clarity
    and completeness?~~ **Resolved**: `max_hops=3` default
    (`Settings.lineage_depth`), paginated rather than depth-limited in
    practice — the canonical scenario's real depth (9 hops) is
    retrieved in full via pagination, not truncated.

-   ~~Will the MVP rely on table-level lineage only, or is column-level
    lineage available?~~ **Resolved**: both — table-level is the
    authoritative source (column-level under-reports 5 of 41 assets on
    the canonical scenario), column-level is used only as a confidence
    annotation, never to exclude an asset.

-   ~~Should the graph be grouped by entity type or shown as one raw
    network?~~ **Resolved**: one graph, colored by per-node risk
    severity (see **Risk Model Specification**), not grouped — matches
    the "understand in 15 seconds" UX goal better than type-grouping
    would.

**New open questions, raised by what was built:**

-   Should `datahub-quality` integration be re-attempted against a
    different (quality-tools-enabled) DataHub instance for the next
    demo environment, given it's fully speced but currently blocked?

-   Is the downstream document-link mechanism's few-minutes verification
    lag acceptable for a live judged demo, or should the UI surface
    "downstream link pending" rather than silently omitting it from
    `applied_as` when unconfirmed in time?

**Delivery Recommendation**

For the hackathon, the best delivery format is a hosted web app with one
polished scenario, one backup scenario, and a concise repo README. The
submission should emphasize that Impact Radar is not just a lineage
viewer, but an agentic change-risk copilot that uses DataHub context to
analyze impact and records institutional knowledge back into the
catalog — through three independently-verified write-back mechanisms,
not a single unverified call, and through a real agent run (not a
scripted mutation) for the one step where DataHub's own guidance
recommends agentic composition over deterministic code.
