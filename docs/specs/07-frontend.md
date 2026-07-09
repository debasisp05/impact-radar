# Spec: Frontend (services/frontend)

## Purpose
Four-screen flow optimized for a judge understanding the result in under 15
seconds: Input -> Impact view -> Action plan -> Write-back result.

## Depends on
`contracts/impact-api.yaml` only. Can be built in parallel with the backend by
mocking responses matching the contract's `ChangeAnalysis` and
`WriteBackResult` schemas.

## Screens (from PRD UX Requirements)

**1. Input** — Text box, sample prompts (pre-fill the canonical demo scenario
as one of them), submit action. Calls `POST /api/change-request`.

**2. Impact view** — Blast-radius graph (render `impact.graph.nodes`/`edges`,
color by `risk_color`), impacted asset count (`impact.total_downstream_count`),
risk badge (`risk.tier`), plain-English summary built from `risk.reasons`.
If the API returns `DisambiguationRequired` (HTTP 300) instead, show candidate
options here before proceeding — do not silently auto-pick one.

**3. Action plan** — `recommendations` list with rationale, `resolved_asset.owners`,
confidence note (`confidence_note`, if present).

**4. Write-back result** — Trigger `POST /api/change-request/{id}/write-back`
on user confirmation (not automatically), then show `WriteBackResult.summary`
and success/error state.

## Functional requirements
- Must optimize for speed-of-comprehension over exhaustive graph exploration —
  no complex graph interaction (pan/zoom/filter) required for the MVP; a clear
  static-ish rendering of the blast radius is enough.
- Risk badge and reasons must always be shown together — never show a tier
  without its explanation, per the product's explainability requirement.
- Write-back must be an explicit user action (button), never automatic.

## Acceptance criteria
1. Pasting the canonical demo input and submitting produces, within the UI,
   a complete walk from screen 1 through screen 4 in a live demo run against
   the seeded backend.
2. Impact view graph renders with no orphan nodes/edges and a visibly
   different color for high-risk business-facing nodes.
3. Action plan recommendations visibly differ between a rename and a
   drop-column scenario when tested against both.
4. A disambiguation case (multiple candidates) is handled with a visible
   choice UI, not a silent pick.

## Out of scope
No user accounts/auth. No history of past analyses beyond the current
session, unless trivially free to add.

## Look & feel — visual design system

Direction: dark-mode-first, cool bluish palette, developer-tool aesthetic in
the vein of modern platform dashboards (Netlify, Vercel, Linear) — deep navy
surfaces, a single confident blue/teal accent, generous whitespace, and
restrained use of color so the risk-tier badge is the thing that visually
pops. Reference netlify.com directly for final pixel-level color-picking
during implementation; the tokens below are a starting direction, not
extracted brand values.

### Color tokens (dark mode is the default and primary target; light mode optional/stretch)

```css
:root[data-theme="dark"] {
  /* Surfaces — layered navy, darkest at the back */
  --bg-page: #0B1220;        /* page background */
  --bg-surface: #111A2E;     /* card/panel background */
  --bg-surface-raised: #17213A; /* modal, dropdown, hovered card */
  --border-subtle: #1E2A44;
  --border-strong: #2C3A5C;

  /* Accent — cool blue/teal, used sparingly (primary actions, links, focus) */
  --accent: #3B82F6;
  --accent-hover: #60A5FA;
  --accent-muted: #1D4E89;   /* accent on dark fills, badges */
  --accent-teal: #2DD4BF;    /* secondary accent — active states, highlights */

  /* Text */
  --text-primary: #E6EBF5;
  --text-secondary: #94A3B8;
  --text-muted: #64748B;

  /* Risk tiers — intentionally distinct from the blue theme so they stand out */
  --risk-low: #34D399;       /* green */
  --risk-low-bg: #0F2A22;
  --risk-medium: #FBBF24;    /* amber */
  --risk-medium-bg: #2E2410;
  --risk-high: #F87171;      /* coral/red */
  --risk-high-bg: #2E1414;
}
```

### Typography
- UI text: `Inter` (or system-ui fallback stack: `-apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif`) — clean, geometric, high-legibility at small sizes, the default choice for this kind of dashboard aesthetic.
- Monospace, for URNs, asset names, field names, and any raw metadata values: `"JetBrains Mono", "Fira Code", ui-monospace, monospace` — distinguishes catalog identifiers from prose at a glance.
- Scale: 13px body-small (table cells, metadata), 15px body, 18px section headers, 24px screen title. Avoid anything larger than 24px — this is a utility tool, not a marketing page.

### Layout & components
- Card-based panels on `--bg-surface`, 1px `--border-subtle` border, 8-12px radius — no heavy drop shadows; separation comes from the surface color step (`--bg-page` → `--bg-surface` → `--bg-surface-raised`), not shadow depth.
- Risk badge: pill-shaped, background = `--risk-{tier}-bg`, text/icon = `--risk-{tier}` — always paired with its reasons text directly beneath, never floating alone (per the functional requirement above).
- Blast-radius graph (screen 2): render on `--bg-page`, nodes as rounded rects on `--bg-surface` with a colored left-edge or ring in the matching risk color, edges as thin (`1px`) `--border-strong` lines. Business-facing nodes (dashboards/charts) get a small distinguishing icon, not just color, so the distinction survives color-blindness.
- Primary action buttons (submit, confirm write-back): solid `--accent` fill, white text, `--accent-hover` on hover. Secondary/ghost buttons: transparent fill, `--border-strong` outline, `--text-secondary` text.
- Focus states: visible on every interactive element (input, button, node) using `--accent-teal` as a 2px outline — don't rely on subtle brightness shifts alone for focus, per general dark-mode accessibility practice.
- Sample-prompt chips on screen 1 (pre-filled canonical scenario + a couple of variants): small pill buttons on `--bg-surface-raised`, `--text-secondary`, hover state shifts to `--text-primary` + `--border-strong`.

### Motion
Minimal. A short (150-200ms) fade/slide on screen transitions is enough — this is a utility tool where speed of comprehension matters more than delight; don't animate the risk badge or graph rendering in a way that delays the judge actually reading the result.

