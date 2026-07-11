import type {
  AssetDetail,
  AssetSearch,
  ChangeAnalysis,
  DisambiguationRequired,
  EventsResponse,
  LogEvent,
  LogStage,
  SubmitChangeRequestResult,
  WriteBackResult,
} from "../types";

// Fixture data shaped exactly like contracts/impact-api.yaml so swapping in
// the real backend later (via VITE_API_BASE_URL) requires no UI changes.
// See services/frontend CLAUDE.md.

const RENAME_ANALYSIS_ID = "analysis-rename-orders-customer-id";
const DROP_ANALYSIS_ID = "analysis-drop-shipments-legacy-flag";
const DISAMBIGUATION_ANALYSIS_ID = "disambig-orders-deprecate";

// --- Canonical demo scenario: rename customer_id -> cust_uid in orders -----

const renameAnalysis: ChangeAnalysis = {
  analysis_id: RENAME_ANALYSIS_ID,
  intent: {
    change_type: "rename_column",
    target_asset_text: "orders table",
    field_name: "customer_id",
    new_field_name: "cust_uid",
  },
  resolved_asset: {
    urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
    name: "orders",
    entity_type: "dataset",
    match_confidence: 0.97,
    owners: ["data-eng@company.com", "alice@company.com"],
  },
  impact: {
    total_downstream_count: 4,
    downstream_assets: [
      {
        urn: "urn:li:dataJob:(urn:li:dataFlow:(airflow,orders_etl,PROD),etl_orders_transform)",
        name: "etl_orders_transform",
        entity_type: "job",
        hop_distance: 1,
        is_business_facing: false,
      },
      {
        urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders_enriched,PROD)",
        name: "orders_enriched",
        entity_type: "dataset",
        hop_distance: 1,
        is_business_facing: false,
      },
      {
        urn: "urn:li:dashboard:(looker,revenue_dashboard)",
        name: "revenue_dashboard",
        entity_type: "dashboard",
        hop_distance: 2,
        is_business_facing: true,
      },
      {
        urn: "urn:li:chart:(looker,customer_ltv_chart)",
        name: "customer_ltv_chart",
        entity_type: "chart",
        hop_distance: 2,
        is_business_facing: true,
      },
    ],
    // Node `id` intentionally matches the corresponding downstream_assets[].urn
    // (and resolved_asset.urn for the root) — that's how the real backend
    // builds it (compiler.py's GraphNode(id=a.urn, ...)), and BlastRadiusGraph
    // joins business-facing status by urn, not by label/name.
    graph: {
      nodes: [
        {
          id: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
          label: "postgres.orders",
          entity_type: "dataset",
          risk_color: "neutral",
        },
        {
          id: "urn:li:dataJob:(urn:li:dataFlow:(airflow,orders_etl,PROD),etl_orders_transform)",
          label: "airflow.etl_orders_transform",
          entity_type: "job",
          risk_color: "medium",
        },
        {
          id: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders_enriched,PROD)",
          label: "postgres.orders_enriched",
          entity_type: "dataset",
          risk_color: "medium",
        },
        {
          id: "urn:li:dashboard:(looker,revenue_dashboard)",
          label: "looker.revenue_dashboard",
          entity_type: "dashboard",
          risk_color: "high",
        },
        {
          id: "urn:li:chart:(looker,customer_ltv_chart)",
          label: "looker.customer_ltv_chart",
          entity_type: "chart",
          risk_color: "high",
        },
      ],
      edges: [
        {
          source: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
          target: "urn:li:dataJob:(urn:li:dataFlow:(airflow,orders_etl,PROD),etl_orders_transform)",
        },
        {
          source: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
          target: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders_enriched,PROD)",
        },
        {
          source: "urn:li:dataJob:(urn:li:dataFlow:(airflow,orders_etl,PROD),etl_orders_transform)",
          target: "urn:li:dashboard:(looker,revenue_dashboard)",
        },
        {
          source: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders_enriched,PROD)",
          target: "urn:li:chart:(looker,customer_ltv_chart)",
        },
      ],
    },
  },
  risk: {
    tier: "High",
    reasons: [
      "2 business-facing assets downstream (revenue_dashboard, customer_ltv_chart)",
      "4 downstream assets span 2 hops of lineage",
      "customer_id feeds a widely-reused derivative dataset (orders_enriched)",
    ],
  },
  recommendations: [
    {
      action: "Maintain a dual-write/alias period for customer_id -> cust_uid",
      rationale:
        "etl_orders_transform and orders_enriched both read customer_id directly; an alias avoids breaking them mid-migration.",
    },
    {
      action: "Notify orders table owners before cutover",
      rationale: "data-eng@company.com and alice@company.com are the accountable owners of record.",
    },
    {
      action: "Validate field mappings on revenue_dashboard and customer_ltv_chart",
      rationale: "Both are business-facing and reference the column at 2 hops downstream.",
    },
    {
      action: "Delay hard cutover until validation completes",
      rationale: "High risk tier driven by 2 downstream business-facing assets warrants a phased rollout.",
    },
  ],
  confidence_note: "High metadata coverage: schema, lineage, and ownership all resolved with no gaps.",
};

// --- Drop-column scenario: distinct recommendations from rename ------------

const dropAnalysis: ChangeAnalysis = {
  analysis_id: DROP_ANALYSIS_ID,
  intent: {
    change_type: "drop_column",
    target_asset_text: "shipments table",
    field_name: "legacy_flag",
    new_field_name: null,
  },
  resolved_asset: {
    urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments,PROD)",
    name: "shipments",
    entity_type: "dataset",
    match_confidence: 0.94,
    owners: ["logistics-team@company.com"],
  },
  impact: {
    total_downstream_count: 2,
    downstream_assets: [
      {
        urn: "urn:li:dataJob:(urn:li:dataFlow:(airflow,shipments_etl,PROD),shipments_export)",
        name: "shipments_export",
        entity_type: "job",
        hop_distance: 1,
        is_business_facing: false,
      },
      {
        urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments_archive,PROD)",
        name: "shipments_archive",
        entity_type: "dataset",
        hop_distance: 1,
        is_business_facing: false,
      },
    ],
    graph: {
      nodes: [
        {
          id: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments,PROD)",
          label: "postgres.shipments",
          entity_type: "dataset",
          risk_color: "neutral",
        },
        {
          id: "urn:li:dataJob:(urn:li:dataFlow:(airflow,shipments_etl,PROD),shipments_export)",
          label: "airflow.shipments_export",
          entity_type: "job",
          risk_color: "low",
        },
        {
          id: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments_archive,PROD)",
          label: "postgres.shipments_archive",
          entity_type: "dataset",
          risk_color: "low",
        },
      ],
      edges: [
        {
          source: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments,PROD)",
          target: "urn:li:dataJob:(urn:li:dataFlow:(airflow,shipments_etl,PROD),shipments_export)",
        },
        {
          source: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments,PROD)",
          target: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.shipments_archive,PROD)",
        },
      ],
    },
  },
  risk: {
    tier: "Low",
    reasons: [
      "No business-facing assets (dashboards/charts) downstream",
      "Only 2 downstream assets, both internal pipeline/archive consumers",
    ],
  },
  recommendations: [
    {
      action: "Notify owners of shipments_export and shipments_archive before removal",
      rationale: "logistics-team@company.com owns both downstream consumers of legacy_flag.",
    },
    {
      action: "Confirm no downstream consumer still reads legacy_flag",
      rationale: "shipments_export references the column directly at 1 hop.",
    },
    {
      action: "Add a short deprecation window before hard delete",
      rationale: "Low risk, but shipments_archive retains historical reads of the column.",
    },
  ],
  confidence_note: null,
};

// --- Deprecate-dataset scenario: reached via disambiguation -----------------

function buildDeprecateAnalysis(urn: string): ChangeAnalysis {
  return {
    analysis_id: DISAMBIGUATION_ANALYSIS_ID,
    intent: {
      change_type: "deprecate_dataset",
      target_asset_text: "orders dataset",
      field_name: null,
      new_field_name: null,
    },
    resolved_asset: {
      urn,
      name: "orders",
      entity_type: "dataset",
      match_confidence: urn.includes("bigquery") ? 0.62 : 0.58,
      owners: ["data-eng@company.com"],
    },
    impact: {
      total_downstream_count: 1,
      downstream_assets: [
        {
          urn: "urn:li:dashboard:(looker,legacy_orders_dashboard)",
          name: "legacy_orders_dashboard",
          entity_type: "dashboard",
          hop_distance: 1,
          is_business_facing: true,
        },
      ],
      graph: {
        nodes: [
          {
            id: urn,
            label: `${urn.includes("bigquery") ? "bigquery" : "postgres"}.orders`,
            entity_type: "dataset",
            risk_color: "neutral",
          },
          {
            id: "urn:li:dashboard:(looker,legacy_orders_dashboard)",
            label: "looker.legacy_orders_dashboard",
            entity_type: "dashboard",
            risk_color: "high",
          },
        ],
        edges: [{ source: urn, target: "urn:li:dashboard:(looker,legacy_orders_dashboard)" }],
      },
    },
    risk: {
      tier: "Medium",
      reasons: ["1 business-facing dashboard depends on this dataset", "Single hop, single consumer"],
    },
    recommendations: [
      {
        action: "Get stakeholder sign-off from legacy_orders_dashboard owners",
        rationale: "The dashboard is the only downstream consumer and is business-facing.",
      },
      {
        action: "Define a migration path for legacy_orders_dashboard",
        rationale: "Deprecation requires a replacement source before sunset.",
      },
      {
        action: "Communicate a sunset timeline",
        rationale: "Gives the dashboard owner time to migrate before removal.",
      },
    ],
    confidence_note: "Match confidence below 90% — resolved via manual disambiguation.",
  };
}

const disambiguation: DisambiguationRequired = {
  analysis_id: DISAMBIGUATION_ANALYSIS_ID,
  message: "Multiple assets match 'orders' — pick the one you meant.",
  candidates: [
    {
      urn: "urn:li:dataset:(urn:li:dataPlatform:bigquery,analytics.orders,PROD)",
      name: "orders",
      entity_type: "dataset",
      match_confidence: 0.62,
    },
    {
      urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders,PROD)",
      name: "orders",
      entity_type: "dataset",
      match_confidence: 0.58,
    },
  ],
};

// --- Execution log fixtures -------------------------------------------------
// Simulates the real backend's per-analysis event log (see
// contracts/impact-api.yaml's additive GET .../events) so the execution-log
// pane has something to show with zero backend running. Analysis-stage
// events are seeded all at once (the real /api/change-request call is a
// single synchronous request, so by the time it resolves every stage has
// already happened); write-back events are appended progressively with a
// short delay to simulate the real datahub-enrich agent's multi-turn run.

const mockEventLog: Record<string, LogEvent[]> = {};

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function seedEvents(analysisId: string, lines: { stage: LogStage; message: string }[]): void {
  const existing = mockEventLog[analysisId] ?? [];
  const base = existing.length;
  mockEventLog[analysisId] = [
    ...existing,
    ...lines.map((l, i) => ({
      seq: base + i + 1,
      ts: new Date().toISOString(),
      stage: l.stage,
      message: l.message,
    })),
  ];
}

async function appendEventAfterDelay(analysisId: string, stage: LogStage, message: string, delayMs: number) {
  await sleep(delayMs);
  seedEvents(analysisId, [{ stage, message }]);
}

// Mirrors the real backend's granular RESOLVE/IMPACT/RISK/RECS stream
// (asset_resolver/resolver.py, impact_engine/compiler.py, risk_engine, and
// recommendation_engine all thread an on_event callback — see the plan) so
// mock mode demonstrates the same level of detail. `assetName` keeps its
// existing wording exactly (e.g. "orders (confidence 97%)") since
// ExecutionLogPane.test.tsx asserts on `/Resolved orders/`,
// `/downstream asset\(s\) found/`, and `riskLine`'s own text unchanged.
function analysisEventScript(
  assetName: string,
  platform: string,
  downstreamCount: number,
  riskLine: string,
): { stage: LogStage; message: string }[] {
  return [
    { stage: "resolve", message: "Resolving asset…" },
    { stage: "resolve", message: 'Calling search("...")…' },
    { stage: "resolve", message: "search → 1 candidate(s) scored" },
    { stage: "resolve", message: "Resolving platform… (no hint in input, inferring from top candidate)" },
    { stage: "resolve", message: `Platform resolved: ${platform}` },
    { stage: "resolve", message: "Calling get_entities(...)…" },
    { stage: "resolve", message: "get_entities → ownership + schema metadata fetched" },
    { stage: "resolve", message: `Resolved ${assetName}` },
    { stage: "impact", message: "Compiling downstream impact…" },
    { stage: "impact", message: "Calling get_lineage(table-level, hops=3, offset=0)…" },
    { stage: "impact", message: `get_lineage → ${downstreamCount} result(s) (page 1)` },
    { stage: "impact", message: `${downstreamCount} downstream asset(s) found` },
    { stage: "risk", message: "Assessing risk…" },
    { stage: "risk", message: "Checking downstream business-facing assets…" },
    { stage: "risk", message: "Checking downstream pipeline jobs…" },
    { stage: "risk", message: "Checking source asset ownership…" },
    { stage: "risk", message: riskLine },
    { stage: "recommendations", message: "Generating recommendations…" },
    { stage: "recommendations", message: "Building recommendations…" },
    { stage: "recommendations", message: "Recommendations generated" },
  ];
}

/** Appends the write-back agent's turn-by-turn activity with staggered
 * delays, so polling `mockClient.getEvents` while confirmWriteBack is
 * in-flight shows genuinely progressive events, matching the real
 * datahub-enrich agent run this stands in for. */
async function runMockWriteBackScript(analysisId: string, assetName: string): Promise<void> {
  // Kept short (well under testing-library's default 1000ms waitFor timeout)
  // so it still visibly staggers events in the UI without slowing down
  // mock-mode dev/demo runs or tripping up flow tests that await the result.
  const steps: [LogStage, string, number][] = [
    ["write-back", "Snapshotting entity before write-back…", 40],
    ["write-back", "Starting datahub-enrich agent…", 80],
    ["write-back", "Agent → calling update_description", 80],
    ["write-back", "Agent ← tool result (ok)", 80],
    ["write-back", `Agent: Appended the planned-change note to ${assetName} and verified it landed.`, 80],
    ["write-back", "Agent finished in 3 turn(s)", 60],
    ["write-back", "Verifying change persisted…", 60],
    ["write-back", "Write-back succeeded — persisted via: description", 40],
  ];
  for (const [stage, message, delayMs] of steps) {
    await appendEventAfterDelay(analysisId, stage, message, delayMs);
  }
}

async function mockGetEvents(analysisId: string, since: number): Promise<EventsResponse> {
  const all = mockEventLog[analysisId] ?? [];
  const events = all.filter((e) => e.seq > since);
  return { events, next_since: events.length ? events[events.length - 1].seq : since };
}

async function mockSubmitChangeRequest(text: string): Promise<SubmitChangeRequestResult> {
  const lower = text.toLowerCase();
  if (lower.includes("cust_uid") || (lower.includes("rename") && lower.includes("customer_id"))) {
    mockEventLog[RENAME_ANALYSIS_ID] = [];
    seedEvents(RENAME_ANALYSIS_ID, [{ stage: "intent", message: "Intent parsed: rename_column on orders table" }]);
    seedEvents(
      RENAME_ANALYSIS_ID,
      analysisEventScript(
        "orders (confidence 97%)",
        "postgres",
        renameAnalysis.impact.total_downstream_count,
        "Risk: High — 2 business-facing assets downstream",
      ),
    );
    return { kind: "analysis", data: renameAnalysis };
  }
  if (lower.includes("drop")) {
    mockEventLog[DROP_ANALYSIS_ID] = [];
    seedEvents(DROP_ANALYSIS_ID, [{ stage: "intent", message: "Intent parsed: drop_column on shipments table" }]);
    seedEvents(
      DROP_ANALYSIS_ID,
      analysisEventScript(
        "shipments (confidence 94%)",
        "postgres",
        dropAnalysis.impact.total_downstream_count,
        "Risk: Low — no business-facing assets downstream",
      ),
    );
    return { kind: "analysis", data: dropAnalysis };
  }
  if (lower.includes("deprecate")) {
    mockEventLog[DISAMBIGUATION_ANALYSIS_ID] = [];
    seedEvents(DISAMBIGUATION_ANALYSIS_ID, [
      { stage: "intent", message: "Intent parsed: deprecate_dataset on orders dataset" },
      { stage: "resolve", message: "Resolving asset…" },
      { stage: "resolve", message: "2 candidate asset(s) found — disambiguation required" },
    ]);
    return { kind: "disambiguation", data: disambiguation };
  }
  return {
    kind: "parse_error",
    data: {
      message: "Could not parse a supported change type from this request.",
      supported_change_types: ["rename_column", "drop_column", "deprecate_dataset"],
    },
  };
}

async function mockResolveCandidate(analysisId: string, urn: string): Promise<ChangeAnalysis> {
  if (analysisId !== DISAMBIGUATION_ANALYSIS_ID) {
    throw new Error(`Unknown analysis_id for mock resolve-candidate: ${analysisId}`);
  }
  const analysis = buildDeprecateAnalysis(urn);
  seedEvents(analysisId, [{ stage: "resolve", message: `Selected candidate: ${analysis.resolved_asset.name}` }]);
  seedEvents(
    analysisId,
    analysisEventScript(
      analysis.resolved_asset.name,
      urn.includes("bigquery") ? "bigquery" : "postgres",
      analysis.impact.total_downstream_count,
      "Risk: Medium — 1 business-facing dashboard depends on this dataset",
    ),
  );
  return analysis;
}

async function mockConfirmWriteBack(analysisId: string): Promise<WriteBackResult> {
  const summaryByAnalysis: Record<string, WriteBackResult> = {
    [RENAME_ANALYSIS_ID]: {
      success: true,
      urn: renameAnalysis.resolved_asset.urn,
      applied_as: "description",
      summary:
        "Planned rename (customer_id -> cust_uid) appended to the orders documentation, with alias-period and cutover notes.",
    },
    [DROP_ANALYSIS_ID]: {
      success: true,
      urn: dropAnalysis.resolved_asset.urn,
      applied_as: "description",
      summary: "Planned column drop (legacy_flag) appended to the shipments documentation.",
    },
    [DISAMBIGUATION_ANALYSIS_ID]: {
      success: true,
      urn: disambiguation.candidates[1].urn,
      applied_as: "description",
      summary: "Planned deprecation appended to the orders documentation, with sunset timeline note.",
    },
  };

  const result = summaryByAnalysis[analysisId];
  if (!result) {
    throw new Error(`Unknown analysis_id for mock write-back: ${analysisId}`);
  }
  const assetName =
    analysisId === RENAME_ANALYSIS_ID
      ? renameAnalysis.resolved_asset.name
      : analysisId === DROP_ANALYSIS_ID
        ? dropAnalysis.resolved_asset.name
        : "orders";
  await runMockWriteBackScript(analysisId, assetName);
  return result;
}

// --- Asset browse tree fixtures --------------------------------------------
// Shaped like the seeded DataHub instance: "orders" exists across several
// platforms; the postgres orders table is the canonical demo target and
// carries customer_id.

const ORDERS_POSTGRES_URN = renameAnalysis.resolved_asset.urn;

const assetSearchFixtures: Record<string, AssetSearch> = {
  orders: {
    query: "orders",
    groups: [
      {
        platform: "postgres",
        assets: [
          { urn: ORDERS_POSTGRES_URN, name: "orders", platform: "postgres", entity_type: "dataset" },
          {
            urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.orders_enriched,PROD)",
            name: "orders_enriched",
            platform: "postgres",
            entity_type: "dataset",
          },
        ],
      },
      {
        platform: "snowflake",
        assets: [
          {
            urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,analytics.ORDERS,PROD)",
            name: "ORDERS",
            platform: "snowflake",
            entity_type: "dataset",
          },
          {
            urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,analytics.ORDER_DETAILS,PROD)",
            name: "ORDER_DETAILS",
            platform: "snowflake",
            entity_type: "dataset",
          },
        ],
      },
      {
        platform: "dbt",
        assets: [
          {
            urn: "urn:li:dataset:(urn:li:dataPlatform:dbt,analytics.orders,PROD)",
            name: "orders",
            platform: "dbt",
            entity_type: "dataset",
          },
        ],
      },
    ],
  },
};

const assetDetailFixtures: Record<string, AssetDetail> = {
  [ORDERS_POSTGRES_URN]: {
    urn: ORDERS_POSTGRES_URN,
    name: "orders",
    platform: "postgres",
    description: "Details of orders. One row per placed order.",
    documentation_links: [
      { title: "Analytics Layer", urn: "urn:li:document:ecomm-analytics" },
      { title: "Key Metrics Reference", urn: "urn:li:document:ecomm-metrics" },
    ],
    columns: [
      { field_path: "order_id", native_type: "BIGINT", nullable: false, glossary_terms: [] },
      { field_path: "customer_id", native_type: "BIGINT", nullable: false, glossary_terms: ["Customer"] },
      { field_path: "order_date", native_type: "TIMESTAMP", nullable: false, glossary_terms: [] },
      { field_path: "total_amount", native_type: "NUMERIC(12,2)", nullable: true, glossary_terms: [] },
      { field_path: "status", native_type: "VARCHAR", nullable: true, glossary_terms: [] },
    ],
  },
};

function fallbackDetail(urn: string): AssetDetail {
  // Any asset the fixtures don't cover still expands (with an empty schema) so
  // the tree stays interactive in mock mode.
  const name = urn.split(",")[1]?.split(".").pop() ?? urn;
  return {
    urn,
    name,
    platform: urn.match(/dataPlatform:([^,]+)/)?.[1] ?? "unknown",
    description: null,
    documentation_links: [],
    columns: [],
  };
}

async function mockSearchAssets(query: string): Promise<AssetSearch> {
  const key = query.trim().toLowerCase();
  const hit = assetSearchFixtures[key];
  if (hit) return hit;
  // Unknown query: filter the seeded "orders" set by substring so the search
  // box feels live in mock mode.
  const base = assetSearchFixtures.orders;
  const groups = base.groups
    .map((g) => ({ ...g, assets: g.assets.filter((a) => a.name.toLowerCase().includes(key)) }))
    .filter((g) => g.assets.length > 0);
  return { query, groups };
}

async function mockGetAssetDetail(urn: string): Promise<AssetDetail> {
  return assetDetailFixtures[urn] ?? fallbackDetail(urn);
}

export const mockClient = {
  submitChangeRequest: mockSubmitChangeRequest,
  resolveCandidate: mockResolveCandidate,
  confirmWriteBack: mockConfirmWriteBack,
  searchAssets: mockSearchAssets,
  getAssetDetail: mockGetAssetDetail,
  getEvents: mockGetEvents,
};
