import type {
  ChangeAnalysis,
  DisambiguationRequired,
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
    graph: {
      nodes: [
        { id: "orders", label: "orders", entity_type: "dataset", risk_color: "neutral" },
        {
          id: "etl_orders_transform",
          label: "etl_orders_transform",
          entity_type: "job",
          risk_color: "medium",
        },
        {
          id: "orders_enriched",
          label: "orders_enriched",
          entity_type: "dataset",
          risk_color: "medium",
        },
        {
          id: "revenue_dashboard",
          label: "revenue_dashboard",
          entity_type: "dashboard",
          risk_color: "high",
        },
        {
          id: "customer_ltv_chart",
          label: "customer_ltv_chart",
          entity_type: "chart",
          risk_color: "high",
        },
      ],
      edges: [
        { source: "orders", target: "etl_orders_transform" },
        { source: "orders", target: "orders_enriched" },
        { source: "etl_orders_transform", target: "revenue_dashboard" },
        { source: "orders_enriched", target: "customer_ltv_chart" },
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
        { id: "shipments", label: "shipments", entity_type: "dataset", risk_color: "neutral" },
        {
          id: "shipments_export",
          label: "shipments_export",
          entity_type: "job",
          risk_color: "low",
        },
        {
          id: "shipments_archive",
          label: "shipments_archive",
          entity_type: "dataset",
          risk_color: "low",
        },
      ],
      edges: [
        { source: "shipments", target: "shipments_export" },
        { source: "shipments", target: "shipments_archive" },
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
          { id: "orders", label: "orders", entity_type: "dataset", risk_color: "neutral" },
          {
            id: "legacy_orders_dashboard",
            label: "legacy_orders_dashboard",
            entity_type: "dashboard",
            risk_color: "high",
          },
        ],
        edges: [{ source: "orders", target: "legacy_orders_dashboard" }],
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

async function mockSubmitChangeRequest(text: string): Promise<SubmitChangeRequestResult> {
  const lower = text.toLowerCase();
  if (lower.includes("cust_uid") || (lower.includes("rename") && lower.includes("customer_id"))) {
    return { kind: "analysis", data: renameAnalysis };
  }
  if (lower.includes("drop")) {
    return { kind: "analysis", data: dropAnalysis };
  }
  if (lower.includes("deprecate")) {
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
  return buildDeprecateAnalysis(urn);
}

async function mockConfirmWriteBack(analysisId: string): Promise<WriteBackResult> {
  const summaryByAnalysis: Record<string, WriteBackResult> = {
    [RENAME_ANALYSIS_ID]: {
      success: true,
      urn: renameAnalysis.resolved_asset.urn,
      applied_as: "structured_property",
      summary:
        "Planned rename (customer_id -> cust_uid) written to orders as a structured property, with alias-period and cutover notes.",
    },
    [DROP_ANALYSIS_ID]: {
      success: true,
      urn: dropAnalysis.resolved_asset.urn,
      applied_as: "structured_property",
      summary: "Planned column drop (legacy_flag) written to shipments as a structured property.",
    },
    [DISAMBIGUATION_ANALYSIS_ID]: {
      success: true,
      urn: disambiguation.candidates[1].urn,
      applied_as: "structured_property",
      summary: "Planned deprecation written to orders as a structured property, with sunset timeline note.",
    },
  };

  const result = summaryByAnalysis[analysisId];
  if (!result) {
    throw new Error(`Unknown analysis_id for mock write-back: ${analysisId}`);
  }
  return result;
}

export const mockClient = {
  submitChangeRequest: mockSubmitChangeRequest,
  resolveCandidate: mockResolveCandidate,
  confirmWriteBack: mockConfirmWriteBack,
};
