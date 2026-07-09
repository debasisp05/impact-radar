import type { ReactNode } from "react";
import type { Screen } from "../hooks/useImpactRadarFlow";

interface LayoutProps {
  screen: Screen;
  children: ReactNode;
}

const STEPS: { screen: Screen[]; label: string }[] = [
  { screen: ["input"], label: "Input" },
  { screen: ["disambiguation", "impact"], label: "Impact view" },
  { screen: ["action-plan"], label: "Action plan" },
  { screen: ["write-back"], label: "Write-back" },
];

export function Layout({ screen, children }: LayoutProps) {
  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>Impact Radar</h1>
        <ol className="step-indicator" aria-label="Progress">
          {STEPS.map((step, i) => (
            <li
              key={step.label}
              className={step.screen.includes(screen) ? "step-active" : ""}
              aria-current={step.screen.includes(screen) ? "step" : undefined}
            >
              {i + 1}. {step.label}
            </li>
          ))}
        </ol>
      </header>
      <main className="app-main screen-enter" key={screen}>
        {children}
      </main>
    </div>
  );
}
