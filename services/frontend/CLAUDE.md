# services/frontend — CLAUDE.md

Read first: `../../contracts/impact-api.yaml` and `../../docs/specs/07-frontend.md`.

Build against the contract. Until the backend is ready, mock
`/api/change-request` and the write-back endpoint with responses matching the
`ChangeAnalysis` / `WriteBackResult` schemas exactly, so swapping in the real
backend later requires no UI changes.

## Build / test / run
Stack: React + TypeScript + Vite. Runs entirely against the mock API
(`src/api/mocks.ts`) unless `VITE_API_BASE_URL` is set — see `.env.example`.

```bash
cd services/frontend
npm install                 # installs deps into node_modules

npm run dev                 # local dev server, mock API by default
npm run build                # tsc -b && vite build -> dist/
npm run test                 # vitest run — unit + flow tests
```

To point at a real backend once `services/impact-engine` exposes its HTTP
API: `cp .env.example .env`, set `VITE_API_BASE_URL`, restart `npm run dev`.
No UI code changes required — `src/api/index.ts` is the single swap point.

## Conventions
- Four screens only: Input, Impact view, Action plan, Write-back result — per
  the spec. Resist adding graph interaction complexity; the goal is a judge
  understanding the result in under 15 seconds.
- Risk badge always renders together with its `reasons` — never one without
  the other.
- Write-back only fires on explicit user confirmation.
- Pre-fill one sample prompt with the canonical demo scenario text so the demo
  run is one click away.
- Visual design: dark-mode-first, bluish navy palette per the "Look & feel"
  section at the bottom of `docs/specs/07-frontend.md` — use those CSS tokens
  rather than inventing a new palette.
