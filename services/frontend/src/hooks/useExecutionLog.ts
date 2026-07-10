import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { LogEvent } from "../types";

const POLL_INTERVAL_MS = 400;

/** Drives the right-hand execution-log pane: polls GET
 * /api/change-request/:id/events with an incremental `since` cursor while
 * `active` (the flow's `loading`) is true, and does one trailing poll right
 * after `active` flips back to false — this is what replays the
 * analysis-phase log lines (that single request is a synchronous <10s call,
 * so the client only learns the analysis_id once it has already finished)
 * and flushes the write-back agent's final verification line once its
 * up-to-240s run completes. Same accumulated log persists across the whole
 * flow: analysisId doesn't change between analysis and write-back, so the
 * `since` cursor just keeps advancing. */
export function useExecutionLog(analysisId: string | null, active: boolean) {
  const [events, setEvents] = useState<LogEvent[]>([]);
  const sinceRef = useRef(0);
  const prevAnalysisIdRef = useRef<string | null>(null);
  const prevActiveRef = useRef(active);

  const poll = useCallback(async (id: string) => {
    try {
      const result = await api.getEvents(id, sinceRef.current);
      if (result.events.length > 0) {
        sinceRef.current = result.next_since;
        setEvents((prev) => [...prev, ...result.events]);
      }
    } catch {
      // The log pane is a nice-to-have view into what's happening, not the
      // source of truth for analysis/write-back results — a failed poll
      // just means this tick shows nothing new, silently retried next tick.
    }
  }, []);

  // A distinct analysisId means a genuinely new analysis: drop the old log.
  useEffect(() => {
    if (analysisId !== prevAnalysisIdRef.current) {
      prevAnalysisIdRef.current = analysisId;
      sinceRef.current = 0;
      setEvents([]);
    }
  }, [analysisId]);

  // Poll on an interval for as long as this analysis has an in-flight call.
  useEffect(() => {
    if (!analysisId || !active) return;
    void poll(analysisId);
    const interval = setInterval(() => void poll(analysisId), POLL_INTERVAL_MS);
    return () => clearInterval(interval);
  }, [analysisId, active, poll]);

  // Trailing flush: catch events emitted right at the tail end of a call
  // (e.g. write-back's final "succeeded" line) that land after the last
  // in-flight interval tick.
  useEffect(() => {
    if (prevActiveRef.current && !active && analysisId) {
      void poll(analysisId);
    }
    prevActiveRef.current = active;
  }, [active, analysisId, poll]);

  return { events, isLive: active };
}
