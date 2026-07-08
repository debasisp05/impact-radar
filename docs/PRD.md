**Impact Radar MVP PRD**

**Overview**

Impact Radar is a DataHub-powered change-risk agent that helps data
teams understand what will break before they rename a column, drop a
field, or deprecate a dataset. The product converts plain-English change
requests into a structured impact analysis, visual blast-radius map,
risk score, and recommended mitigation steps, then writes the planned
change back into DataHub so the decision becomes durable team
context.\[cite:29\]\[cite:28\]\[cite:14\]

The MVP is intentionally narrow. It focuses on a high-value workflow
that aligns closely with DataHub's documented strengths in search,
lineage, enrichment, and agentic composition of metadata
workflows.\[cite:28\]\[cite:11\]\[cite:14\]

**Problem Statement**

Modern data failures are often caused by seemingly simple upstream
changes such as renaming a column, dropping a table, or modifying a
pipeline without understanding downstream dependencies. DataHub already
provides lineage and metadata context that can surface these
dependencies, but users still need to manually inspect graphs and infer
operational risk themselves.\[cite:28\]\[cite:6\]\[cite:9\]

This creates three practical problems:

-   Data engineers do not get a fast, plain-English answer to "what
    breaks if I change this?" even when the metadata
    exists.\[cite:28\]\[cite:14\]

-   Impact analysis is often fragmented across lineage views, ownership
    metadata, and asset pages rather than assembled into one decision
    workflow.\[cite:11\]\[cite:14\]

-   Planned changes are frequently discussed outside the catalog, so
    future users cannot easily inherit the rationale unless the decision
    is written back into metadata.\[cite:14\]\[cite:29\]

**Product Goal**

The MVP goal is to let a user submit a natural-language change request
and receive, within seconds, a trusted answer containing four outputs:
the resolved target asset, the downstream blast radius, a risk
classification, and an action plan. The system should also allow the
user to persist the planned change into DataHub as metadata
context.\[cite:28\]\[cite:11\]\[cite:14\]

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
open-source context platform, and the submission format expects a
project URL that gives judges easy access to test the functionality.
Impact Radar fits this framing because it uses DataHub context to
perform a concrete workflow and writes the result back into the catalog
rather than stopping at a static
explanation.\[cite:29\]\[cite:28\]\[cite:1\]

**In Scope**

The MVP includes the following capabilities:

-   Plain-English input for change requests such as column rename,
    column drop, and dataset deprecation.

-   Asset resolution using DataHub metadata search.

-   Downstream impact retrieval using DataHub lineage.

-   Risk scoring using simple, explainable heuristics.

-   Visual blast-radius display of impacted downstream assets.

-   Owner and impacted-asset summary.

-   Recommended mitigation actions based on change type and impact
    pattern.

-   Write-back of the planned change into DataHub metadata through
    enrichment-oriented actions.\[cite:28\]\[cite:11\]\[cite:14\]

**Out of Scope**

The MVP will not include:

-   Full remediation automation.

-   Slack, Jira, or email delivery integrations.

-   Comprehensive ML model impact simulation unless demo metadata
    already includes reliable model lineage.

-   Multi-change scenario optimization.

-   Broad cross-platform support claims beyond the curated demo
    environment.

These exclusions keep the demo reliable and aligned to what lineage
metadata can prove in the chosen setup.\[cite:9\]\[cite:29\]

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
    so that future users inherit the decision
    context.\[cite:28\]\[cite:11\]\[cite:14\]

**Nice-to-have stories**

-   As a user, I want the system to show confidence in its answer based
    on the available metadata coverage.

-   As a user, I want impacted assets prioritized by severity so that I
    know what to check first.

**Supported Change Types**

  ----------------------- ----------------------- -----------------------
  Change type             Supported in MVP        Reason

  Rename column           Yes                     High-frequency,
                                                  intuitive demo, strong
                                                  impact-analysis story

  Drop column             Yes                     Clear blast-radius
                                                  implications across
                                                  downstream consumers

  Deprecate dataset/table Yes                     Natural fit for catalog
                                                  write-back workflows

  Replace pipeline logic  No                      Higher ambiguity for a
                                                  first MVP

  ML feature/table        Partial future scope    Valuable, but depends
  migration                                       on richer metadata
                                                  coverage
  ----------------------- ----------------------- -----------------------

**Functional Requirements**

**1. Natural-language intake**

The product must accept a free-text change request. The system must
parse the request into a structured intent object containing operation
type, target asset, and optional field name or migration note.

Example inputs:

-   "Rename customer_id to cust_uid in orders."

-   "Drop the loyalty_status column from customer_profile."

-   "Deprecate the customer_features table."

**2. Asset resolution**

The system must search DataHub metadata to identify the canonical target
asset. If multiple matches exist, the UI must show candidate options and
a confidence indicator based on match quality and metadata
completeness.\[cite:28\]\[cite:14\]

**3. Lineage-based impact analysis**

Once the asset is resolved, the system must retrieve downstream lineage
and identify affected assets such as datasets, jobs, dashboards, and
charts. DataHub's skills and lineage workflows are explicitly designed
to trace how data flows, where it originated, and what downstream
consumers are affected before changes are
made.\[cite:28\]\[cite:11\]\[cite:14\]

**4. Risk classification**

The system must assign a Low, Medium, or High risk score. The score
should be explainable using transparent heuristics such as downstream
asset count, presence of business-facing assets, and whether owner
metadata is missing.

Illustrative heuristic:

-   Low: 1--2 downstream assets, ownership present, no dashboard or
    critical asset impact.

-   Medium: Several downstream assets, or at least one key job/dashboard
    impact, or some metadata gaps.

-   High: Broad downstream footprint, multiple business-facing assets
    affected, or critical assets with unclear ownership.

**5. Action recommendations**

The system must generate a short list of recommended next steps tailored
to the change type. For example, for a rename it may suggest dual-write
or alias strategy, owner review, dashboard mapping verification, and
phased deprecation.

**6. Visual blast-radius map**

The UI must render an impact map that shows the changed asset and
downstream affected nodes, color-coded by risk or entity category. The
graph should be clear enough for a 2-minute demo and not require complex
graph interaction to understand.

**7. Write-back to DataHub**

The system must allow the user to persist the planned change into
DataHub. Based on DataHub's enrich-oriented workflows, this can be
represented as metadata updates such as descriptions, tags, structured
properties, ownership adjustments, or deprecation-related context
depending on implementation feasibility.\[cite:11\]\[cite:14\]

**Non-Functional Requirements**

-   Response time target for demo flow: under 10 seconds for the primary
    scenario.

-   The UI must be understandable without training.

-   The risk explanation must be human-readable and auditable.

-   The app must be hosted and easily accessible through a project URL,
    matching the hackathon submission expectation.\[cite:29\]

-   The demo must operate reliably on a curated metadata environment
    with known lineage coverage.

**UX Requirements**

The MVP should use a simple four-screen flow:

  ----------------------- ----------------------- -----------------------
  Screen                  Purpose                 Key elements

  Input                   Collect change request  Text box, sample
                                                  prompts, submit action

  Impact view             Show downstream blast   Graph, impacted asset
                          radius                  count, risk badge,
                                                  plain-English summary

  Action plan             Tell user what to do    Recommendations,
                          next                    owners, confidence note

  Write-back result       Confirm persistence     Metadata update
                                                  summary, success state
  ----------------------- ----------------------- -----------------------

The product should optimize for speed of comprehension rather than
exhaustive graph exploration. A judge should understand the output in
less than 15 seconds after submission.

**System Design**

**High-level flow**

1.  User submits natural-language change request.

2.  Intent parser extracts change type and target asset.

3.  DataHub search resolves the canonical asset and supporting metadata
    context.\[cite:28\]\[cite:14\]

4.  DataHub lineage retrieves downstream dependencies and affected
    consumers.\[cite:28\]\[cite:11\]

5.  Risk engine computes Low/Medium/High using metadata and graph
    breadth.

6.  Recommendation engine generates mitigation steps.

7.  UI renders the impact graph and action panel.

8.  User confirms write-back.

9.  DataHub enrichment-style update records the planned change in
    catalog metadata.\[cite:11\]\[cite:14\]

**Logical components**

  ----------------------------------- -----------------------------------
  Component                           Responsibility

  Web UI                              Input, graph visualization, action
                                      panel, write-back confirmation

  Intent parser                       Convert user text into a structured
                                      change request

  Asset resolver                      Search DataHub and disambiguate
                                      target asset

  Impact engine                       Traverse downstream lineage and
                                      compile affected assets

  Risk engine                         Compute risk tier and explanation

  Recommendation engine               Generate mitigation guidance

  DataHub write-back service          Persist planned-change context into
                                      metadata
  ----------------------------------- -----------------------------------

**Data Inputs**

The MVP depends on the following metadata being present in the demo
environment:

-   Dataset metadata and schema fields.

-   Lineage edges across datasets and other downstream assets.

-   Ownership metadata where available.

-   Optional dashboard, chart, or job entities for a more compelling
    blast radius.

-   Optional quality signals for a future overlay.

The demo should be curated to ensure that lineage is visible and
meaningful, because lineage completeness directly affects confidence in
impact analysis.\[cite:9\]\[cite:28\]

**API and Integration Expectations**

The MVP should use DataHub capabilities consistent with its documented
Agent Context Kit and Skills patterns, especially search, lineage, and
enrich-style metadata workflows. A search-to-lineage-to-enrichment chain
is explicitly described as a valid composable workflow pattern in the
DataHub materials.\[cite:28\]\[cite:14\]

Indicative integration sequence:

-   Search asset by name or field reference.

-   Retrieve metadata summary and ownership.

-   Pull downstream lineage graph.

-   Classify affected entities.

-   Submit enrichment/write-back metadata update.

**Risk Model Specification**

The initial risk model should remain heuristic and transparent.

  ----------------------------------- -----------------------------------
  Signal                              Impact on risk

  Number of downstream assets         More assets increases risk

  Presence of dashboards/charts       Increases business visibility risk

  Presence of jobs/pipelines          Increases operational breakage risk

  Missing owner metadata              Increases governance and
                                      coordination risk

  Column-level specificity available  Increases confidence in assessment
  ----------------------------------- -----------------------------------

The UI must show not only the score but also the reasons behind it.
Explainability is more important than statistical sophistication in the
MVP.

**Success Metrics**

For hackathon evaluation, the MVP should be considered successful if it
achieves the following:

-   A user can enter one of the supported change types and receive an
    intelligible answer end to end.

-   The app correctly resolves at least one polished demo scenario
    without manual intervention.

-   The graph clearly shows downstream impact and ownership context.

-   The risk explanation feels credible and actionable.

-   The planned change can be written back into DataHub metadata.

-   Judges can test the flow using a live URL or clearly documented
    setup path, consistent with the submission expectations.\[cite:29\]

**Demo Scenario**

The primary demo scenario should be:

"Rename customer_id to cust_uid in the orders table."

Expected output:

-   Asset resolved: orders dataset and target column.

-   Downstream impact: dependent pipelines, dashboards, and derivative
    datasets.

-   Risk: High, if business-facing or broadly reused assets are
    affected.

-   Action plan: recommend alias period, owner notification, dashboard
    validation, and delayed hard cutover.

-   Write-back: persist planned rename note into DataHub metadata.

This scenario is ideal because it is easy to understand, common in
practice, and visually demonstrable through
lineage.\[cite:6\]\[cite:28\]

**Roadmap After MVP**

Phase 2 opportunities:

-   Add quality-signal overlay using DataHub quality workflows to
    increase risk sensitivity when impacted assets already show
    issues.\[cite:11\]\[cite:28\]

-   Add notification drafts for Slack or Jira.

-   Add before/after graph simulation.

-   Add confidence scoring based on lineage completeness and entity
    coverage.

-   Extend support to pipeline changes and ML assets when metadata
    coverage is strong enough.

**Open Questions**

-   Which metadata field or enrichment pattern is best for storing
    planned change context in the chosen DataHub
    environment?\[cite:11\]\[cite:14\]

-   What lineage depth produces the best trade-off between clarity and
    completeness for the demo?

-   Will the MVP rely on table-level lineage only, or is column-level
    lineage available for the primary scenario?\[cite:9\]

-   Should the graph be grouped by entity type or displayed as one raw
    downstream network?

**Delivery Recommendation**

For the hackathon, the best delivery format is a hosted web app with one
polished scenario, one backup scenario, and a concise repo README. The
submission should emphasize that Impact Radar is not just a lineage
viewer, but an agentic change-risk copilot that uses DataHub context to
analyze impact and record institutional knowledge back into the
catalog.\[cite:29\]\[cite:14\]\[cite:28\]
