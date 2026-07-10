import type {
  AssetDetail,
  AssetSearch,
  ChangeAnalysis,
  DisambiguationRequired,
  EventsResponse,
  ParseError,
  SubmitChangeRequestResult,
  WriteBackResult,
} from "../types";

// Real HTTP client for contracts/impact-api.yaml. This file never talks to
// DataHub directly — that only happens inside services/impact-engine, via
// its real MCP tool calls (search, get_entities, get_lineage, the
// datahub-enrich skill). See docs/specs/00-datahub-tool-mapping.md.

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function submitChangeRequest(text: string): Promise<SubmitChangeRequestResult> {
  const res = await fetch(`${BASE_URL}/api/change-request`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });

  if (res.status === 300) {
    const data = (await res.json()) as DisambiguationRequired;
    return { kind: "disambiguation", data };
  }
  if (res.status === 422) {
    const data = (await res.json()) as ParseError;
    return { kind: "parse_error", data };
  }
  if (!res.ok) {
    throw new Error(`POST /api/change-request failed: ${res.status}`);
  }
  const data = (await res.json()) as ChangeAnalysis;
  return { kind: "analysis", data };
}

async function resolveCandidate(analysisId: string, urn: string): Promise<ChangeAnalysis> {
  const res = await fetch(
    `${BASE_URL}/api/change-request/${encodeURIComponent(analysisId)}/resolve-candidate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urn }),
    },
  );
  if (!res.ok) {
    throw new Error(`POST /resolve-candidate failed: ${res.status}`);
  }
  return (await res.json()) as ChangeAnalysis;
}

async function confirmWriteBack(analysisId: string): Promise<WriteBackResult> {
  const res = await fetch(
    `${BASE_URL}/api/change-request/${encodeURIComponent(analysisId)}/write-back`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(`POST /write-back failed: ${res.status}`);
  }
  return (await res.json()) as WriteBackResult;
}

async function getEvents(analysisId: string, since: number): Promise<EventsResponse> {
  const res = await fetch(
    `${BASE_URL}/api/change-request/${encodeURIComponent(analysisId)}/events?since=${since}`,
  );
  if (!res.ok) {
    throw new Error(`GET /events failed: ${res.status}`);
  }
  return (await res.json()) as EventsResponse;
}

async function searchAssets(query: string): Promise<AssetSearch> {
  const res = await fetch(`${BASE_URL}/api/assets?query=${encodeURIComponent(query)}`);
  if (!res.ok) {
    throw new Error(`GET /api/assets failed: ${res.status}`);
  }
  return (await res.json()) as AssetSearch;
}

async function getAssetDetail(urn: string): Promise<AssetDetail> {
  const res = await fetch(`${BASE_URL}/api/assets/detail?urn=${encodeURIComponent(urn)}`);
  if (!res.ok) {
    throw new Error(`GET /api/assets/detail failed: ${res.status}`);
  }
  return (await res.json()) as AssetDetail;
}

export const realClient = {
  submitChangeRequest,
  resolveCandidate,
  confirmWriteBack,
  searchAssets,
  getAssetDetail,
  getEvents,
};
