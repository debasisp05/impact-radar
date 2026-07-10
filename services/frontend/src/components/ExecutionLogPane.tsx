import { useEffect, useRef } from "react";
import type { LogStage } from "../types";
import type { useExecutionLog } from "../hooks/useExecutionLog";

interface ExecutionLogPaneProps {
  log: ReturnType<typeof useExecutionLog>;
}

const STAGE_LABELS: Record<LogStage, string> = {
  intent: "Intent",
  resolve: "Resolve",
  impact: "Impact",
  risk: "Risk",
  recommendations: "Recs",
  "write-back": "Write-back",
};

function formatTime(ts: string): string {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? ts : d.toLocaleTimeString([], { hour12: false });
}

/** Right-hand pane: a small header up top, and the real-time execution log
 * filling the rest — pipeline-stage lines during analysis, and the
 * datahub-enrich agent's live tool-call activity during write-back. Backed
 * by useExecutionLog, which polls GET .../events. */
export function ExecutionLogPane({ log }: ExecutionLogPaneProps) {
  const { events, isLive } = log;
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [events.length]);

  return (
    <aside className="execution-log-pane" aria-label="Execution log">
      <div className="execution-log-header">
        <span>Execution log</span>
        <span className={`execution-log-status ${isLive ? "is-live" : "is-idle"}`}>
          <span className="execution-log-dot" aria-hidden="true" />
          {isLive ? "Live" : "Idle"}
        </span>
      </div>
      <ul className="execution-log-list" ref={listRef}>
        {events.length === 0 && (
          <li className="execution-log-empty">
            No execution yet — submit a change request to see live logs here.
          </li>
        )}
        {events.map((e) => (
          <li key={e.seq} className={`execution-log-line stage-${e.stage}`}>
            <span className="execution-log-time mono">{formatTime(e.ts)}</span>
            <span className="execution-log-stage">{STAGE_LABELS[e.stage]}</span>
            <span className="execution-log-message">{e.message}</span>
          </li>
        ))}
      </ul>
    </aside>
  );
}
