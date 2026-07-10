# Impact Radar — Architecture & Flow

End-to-end flow from a user's plain-English change request through the frontend,
the backend pipeline, the DataHub MCP tools, and the `datahub-enrich` skill used
for write-back.

Two views:
1. **Layered flowchart** — who calls what, which MCP tools fire, which skill.
2. **Sequence diagram** — the canonical demo scenario, step by step.

---

## 1. Layered flowchart

```mermaid
flowchart TB
    U(["User"])

    subgraph FE["Frontend — React/Vite (services/frontend)"]
        direction TB
        S1["Screen 1 Input<br/>ScreenInput"]
        S2["Disambiguation<br/>ScreenDisambiguation"]
        S3["Screen 2 Impact view<br/>ScreenImpact + BlastRadiusGraph"]
        S4["Screen 3 Action plan<br/>ScreenActionPlan"]
        S5["Screen 4 Write-back result<br/>ScreenWriteBack"]
        HOOK["useImpactRadarFlow<br/>state machine"]
        APIC["realClient<br/>src/api/client.ts"]
    end

    subgraph BE["Backend API — FastAPI (api/app.py)"]
        direction TB
        E1["POST /api/change-request"]
        E2["POST /api/change-request/:id/resolve-candidate"]
        E3["POST /api/change-request/:id/write-back"]
        EC["GET /api/assets + /api/assets/detail<br/>(read-only catalog, auxiliary)"]
        ORCH["orchestration.py"]
        STORE[("AnalysisStore<br/>in-memory by analysis_id")]
    end

    subgraph PIPE["Pipeline modules"]
        direction TB
        M1["intent_parser.parse_intent<br/>(pure, no DataHub)"]
        M2["asset_resolver.resolve_asset"]
        M3["impact_engine.compile_impact"]
        M4["risk_engine.assess_risk<br/>+ assign_node_risk_colors (pure)"]
        M5["recommendation_engine.generate_recommendations<br/>(pure)"]
        M6["writeback_service.write_back"]
    end

    subgraph AGENT["Write-back agent — Claude Agent SDK"]
        direction TB
        AG["run_enrich_agent<br/>nested claude + ToolSearch"]
        SK{{"datahub-enrich SKILL<br/>propose to execute to verify"}}
    end

    subgraph MCP["DataHub MCP client — datahub_client.py"]
        direction TB
        DC["DataHubClient<br/>uvx mcp-server-datahub"]
        T1["search"]
        T2["get_entities"]
        T3["list_schema_fields"]
        T4["get_lineage"]
        T5["update_description"]
        T6["add_tags"]
        T7["add_structured_properties"]
    end

    DH[("DataHub GMS<br/>seeded instance")]

    U -->|change request text| S1 --> HOOK --> APIC
    APIC -->|submitChangeRequest| E1
    APIC -->|resolveCandidate| E2
    APIC -->|confirmWriteBack| E3

    E1 --> ORCH
    E2 --> ORCH
    E3 --> ORCH
    EC --> DC
    ORCH <--> STORE

    ORCH --> M1 --> M2 --> M3 --> M4 --> M5
    ORCH -->|on confirm only| M6

    M2 -->|search, get_entities, list_schema_fields| DC
    M3 -->|get_lineage| DC
    M6 -->|before/after get_entities diff = verify| DC
    M6 -->|delegates mutation| AG
    AG --> SK
    AG -->|update_description append, get_entities| DC

    DC --- T1 & T2 & T3 & T4 & T5 & T6 & T7
    T1 & T2 & T3 & T4 & T5 & T6 & T7 --> DH

    E1 -.->|200 analysis / 300 disambiguation / 422 parse error| APIC
    E3 -.->|WriteBackResult| APIC
    APIC -.-> HOOK
    HOOK -.-> S2 & S3 & S4 & S5

    classDef pure fill:#1f2a44,stroke:#4a5a80,color:#dbe4ff;
    class M1,M4,M5 pure;
```

---

## 2. Sequence — canonical scenario

"Rename customer_id to cust_uid in the orders table."

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend
    participant API as FastAPI
    participant ORC as orchestration
    participant IP as intent_parser
    participant AR as asset_resolver
    participant IE as impact_engine
    participant RE as risk_engine
    participant RC as recommendation_engine
    participant WB as writeback_service
    participant MCP as DataHubClient
    participant SK as datahub-enrich agent
    participant DH as DataHub GMS

    User->>FE: "Rename customer_id to cust_uid in orders"
    FE->>API: POST /api/change-request
    API->>ORC: run_change_request(text)
    ORC->>IP: parse_intent(text)
    IP-->>ORC: intent rename_column, customer_id to cust_uid
    ORC->>AR: resolve_asset("orders","customer_id")
    AR->>MCP: search, get_entities, list_schema_fields
    MCP->>DH: GraphQL search + entity fetch
    DH-->>AR: postgres.orders urn + owners + schema
    ORC->>IE: compile_impact(urn,"customer_id")
    IE->>MCP: get_lineage(upstream=false, max_hops=3)
    MCP->>DH: GraphQL lineage
    DH-->>IE: 41 downstream (datasets/jobs/dashboards/charts)
    ORC->>RE: assess_risk(downstream, owners_present)
    RE-->>ORC: tier=High + reasons + node risk_colors
    ORC->>RC: generate_recommendations(...)
    RC-->>ORC: 4 recommendations
    ORC-->>FE: 200 ChangeAnalysis
    FE->>User: Impact view then Action plan

    Note over User,FE: User clicks Confirm (screen 3)
    User->>FE: confirm write-back
    FE->>API: POST /api/change-request/:id/write-back
    API->>ORC: run_write_back(id)
    ORC->>WB: write_back(intent, resolved, risk, impact)
    WB->>MCP: get_entities (before snapshot)
    WB->>SK: run_enrich_agent(urn, note)
    SK->>MCP: ToolSearch, update_description(append), get_entities
    MCP->>DH: mutation + read
    DH-->>SK: success
    SK-->>WB: transcript (not trusted)
    WB->>MCP: get_entities (after snapshot)
    WB->>WB: diff before/after on unique ref = verify
    WB-->>ORC: WriteBackResult success, applied_as=description
    ORC-->>FE: 200 WriteBackResult
    FE->>User: Write-back result screen
```

---

## Legend / key facts

- **Only write-back uses a DataHub *skill*** — `datahub-enrich`, driven as a
  Claude Agent SDK run. The read/analysis path (screens 1–3) calls raw MCP
  tools directly, no skill.
- **MCP tools per module:**
  - `asset_resolver` → `search`, `get_entities`, `list_schema_fields`
  - `impact_engine` → `get_lineage` (table-level; column scoping only annotates)
  - write-back agent → `update_description` (append — the mechanism that works
    live), with `add_tags` / `add_structured_properties` attempted but not
    applicable on the seeded instance
  - `write_back` itself → `get_entities` (independent before/after verification)
  - `intent_parser`, `risk_engine`, `recommendation_engine` → **no** DataHub tool
    (pure, deterministic; shaded in the flowchart)
- **Status codes** from `/api/change-request`: `200` analysis, `300`
  disambiguation, `422` parse error; `404` for an unknown `analysis_id` on the
  resolve-candidate and write-back endpoints.
- **Write-back never trusts the agent** — success is decided by diffing an
  independent before/after `get_entities` on a unique per-run `ref:` token.
- **Mutations only fire on explicit confirmation** — the write-back endpoint is
  the confirmation gate; nothing mutates during analysis.
- The `/api/assets*` catalog endpoints exist on the backend but the current
  4-screen frontend flow doesn't consume them (shown as auxiliary).
