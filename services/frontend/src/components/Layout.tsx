import type { ReactNode } from "react";
import type { Screen } from "../hooks/useImpactRadarFlow";

interface LayoutProps {
  screen: Screen;
  /** Whether a step is reachable given current flow state (disables nav). */
  canNavigate: (screen: Screen) => boolean;
  onNavigate: (screen: Screen) => void;
  sidebar: ReactNode;
  /** Right-hand pane — the real-time execution log. */
  logPane: ReactNode;
  children: ReactNode;
}

const STEPS: { target: Screen; screens: Screen[]; label: string }[] = [
  { target: "input", screens: ["input"], label: "Input" },
  { target: "impact", screens: ["disambiguation", "impact"], label: "Impact view" },
  { target: "action-plan", screens: ["action-plan"], label: "Action plan" },
  { target: "write-back", screens: ["write-back"], label: "Write-back" },
];

function RadarMark() {
  return (
    <svg className="logo-mark" viewBox="0 0 32 32" width="28" height="28" aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="var(--border-strong)" strokeWidth="1.5" />
      <circle cx="16" cy="16" r="9" fill="none" stroke="var(--border-strong)" strokeWidth="1.5" />
      <circle cx="16" cy="16" r="4" fill="none" stroke="var(--border-strong)" strokeWidth="1.5" />
      <path d="M16 16 L16 2 A14 14 0 0 1 28.1 9 Z" fill="var(--accent-teal)" opacity="0.25" />
      <line x1="16" y1="16" x2="16" y2="2" stroke="var(--accent-teal)" strokeWidth="2" />
      <circle cx="23" cy="9" r="2" fill="var(--risk-high)" />
    </svg>
  );
}

export function Layout({ screen, canNavigate, onNavigate, sidebar, logPane, children }: LayoutProps) {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-brand">
          <RadarMark />
          <div className="app-brand-text">
            <h1>Impact Radar</h1>
            <span className="app-tagline">DataHub change-risk agent</span>
          </div>
        </div>
        <nav className="step-indicator" aria-label="Progress">
          <ol>
            {STEPS.map((step, i) => {
              const active = step.screens.includes(screen);
              const enabled = canNavigate(step.target);
              const classes = ["step"];
              if (active) classes.push("step-active");
              if (!enabled) classes.push("step-disabled");
              return (
                <li key={step.label} className={classes.join(" ")}>
                  <button
                    type="button"
                    disabled={!enabled}
                    aria-current={active ? "step" : undefined}
                    onClick={() => onNavigate(step.target)}
                  >
                    <span className="step-num">{i + 1}</span>
                    {step.label}
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>
      </header>
      <div className="app-body">
        {sidebar}
        <main className="app-main screen-enter" key={screen}>
          {children}
        </main>
        {logPane}
      </div>
    </div>
  );
}
