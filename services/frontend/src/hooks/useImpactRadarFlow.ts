import { useCallback, useState } from "react";
import { api } from "../api";
import type { ChangeAnalysis, DisambiguationRequired, ParseError, WriteBackResult } from "../types";

export type Screen = "input" | "disambiguation" | "impact" | "action-plan" | "write-back";

export interface FlowState {
  screen: Screen;
  analysis: ChangeAnalysis | null;
  disambiguation: DisambiguationRequired | null;
  writeBackResult: WriteBackResult | null;
  parseError: ParseError | null;
  loading: boolean;
  writeBackError: string | null;
}

const initialState: FlowState = {
  screen: "input",
  analysis: null,
  disambiguation: null,
  writeBackResult: null,
  parseError: null,
  loading: false,
  writeBackError: null,
};

export function useImpactRadarFlow() {
  const [state, setState] = useState<FlowState>(initialState);

  const submit = useCallback(async (text: string) => {
    setState((s) => ({ ...s, loading: true, parseError: null }));
    const result = await api.submitChangeRequest(text);
    if (result.kind === "analysis") {
      setState((s) => ({ ...s, loading: false, screen: "impact", analysis: result.data }));
    } else if (result.kind === "disambiguation") {
      setState((s) => ({ ...s, loading: false, screen: "disambiguation", disambiguation: result.data }));
    } else {
      setState((s) => ({ ...s, loading: false, parseError: result.data }));
    }
  }, []);

  const pickCandidate = useCallback(
    async (urn: string) => {
      const analysisId = state.disambiguation?.analysis_id;
      if (!analysisId) return;
      setState((s) => ({ ...s, loading: true }));
      const analysis = await api.resolveCandidate(analysisId, urn);
      setState((s) => ({ ...s, loading: false, screen: "impact", analysis }));
    },
    [state.disambiguation],
  );

  const goToActionPlan = useCallback(() => {
    setState((s) => ({ ...s, screen: "action-plan" }));
  }, []);

  const goToWriteBack = useCallback(() => {
    setState((s) => ({ ...s, screen: "write-back" }));
  }, []);

  const confirmWriteBack = useCallback(async () => {
    const analysisId = state.analysis?.analysis_id;
    if (!analysisId) return;
    setState((s) => ({ ...s, loading: true, writeBackError: null }));
    try {
      const result = await api.confirmWriteBack(analysisId);
      setState((s) => ({ ...s, loading: false, writeBackResult: result }));
    } catch (err) {
      setState((s) => ({
        ...s,
        loading: false,
        writeBackError: err instanceof Error ? err.message : "Write-back failed.",
      }));
    }
  }, [state.analysis]);

  return { state, submit, pickCandidate, goToActionPlan, goToWriteBack, confirmWriteBack };
}
