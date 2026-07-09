import { mockClient } from "./mocks";
import { realClient } from "./client";

// Single swap point: set VITE_API_BASE_URL once services/impact-engine
// exposes its HTTP API. Every other module imports `api` from here only.
export const api = import.meta.env.VITE_API_BASE_URL ? realClient : mockClient;
