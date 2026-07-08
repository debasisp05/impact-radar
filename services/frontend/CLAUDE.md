# services/frontend — CLAUDE.md

Read first: `../../contracts/impact-api.yaml` and `../../docs/specs/07-frontend.md`.

Build against the contract. Until the backend is ready, mock
`/api/change-request` and the write-back endpoint with responses matching the
`ChangeAnalysis` / `WriteBackResult` schemas exactly, so swapping in the real
backend later requires no UI changes.

## Build / test / run
<!-- fill in once the stack is chosen, e.g.: -->
<!-- Install: `npm install` -->
<!-- Run: `npm run dev` -->

## Conventions
- Four screens only: Input, Impact view, Action plan, Write-back result — per
  the spec. Resist adding graph interaction complexity; the goal is a judge
  understanding the result in under 15 seconds.
- Risk badge always renders together with its `reasons` — never one without
  the other.
- Write-back only fires on explicit user confirmation.
- Pre-fill one sample prompt with the canonical demo scenario text so the demo
  run is one click away.
