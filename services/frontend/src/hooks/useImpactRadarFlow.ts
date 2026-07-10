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
  /** Text pushed into the input box (e.g. when an asset is picked in the tree). */
  prefillText: string | null;
}

const initialState: FlowState = {
  screen: "input",
  analysis: null,
  disambiguation: null,
  writeBackResult: null,
  parseError: null,
  loading: false,
  writeBackError: null,
  prefillText: null,
};

/** Which steps are reachable given the current state. Input is always
 * reachable; disambiguation only while candidates are pending; the analysis
 * steps only once an analysis exists. Used both to guard goToStep and to
 * enable/disable the header step nav. */
export function canNavigateTo(screen: Screen, state: FlowState): boolean {
  switch (screen) {
    case "input":
      return true;
    case "disambiguation":
      return state.disambiguation !== null;
    case "impact":
    case "action-plan":
    case "write-back":
      return state.analysis !== null;
  }
}

export function useImpactRadarFlow() {
  const [state, setState] = useState<FlowState>(initialState);

  const submit = useCallback(async (text: string) => {
    // A new request starts a fresh analysis: clear any prior result so the
    // write-back step can't show stale success from a previous run.
    setState((s) => ({
      ...s,
      loading: true,
      parseError: null,
      writeBackResult: null,
      writeBackError: null,
      disambiguation: null,
      prefillText: null,
    }));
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

  /** Free step navigation for the header nav — preserves all state, only
   * moves to reachable steps. */
  const goToStep = useCallback((screen: Screen) => {
    setState((s) => (canNavigateTo(screen, s) ? { ...s, screen } : s));
  }, []);

  /** Push text into the input box and jump to the input step (asset-tree click). */
  const prefill = useCallback((text: string) => {
    setState((s) => ({ ...s, screen: "input", prefillText: text, parseError: null }));
  }, []);

  const confirmWriteBack = useCallback(async () => {
    const analysisId = state.analysis?.analysis_id;
    // Write-back is terminal: once it has succeeded, never fire it again.
    if (!analysisId || state.writeBackResult) return;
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
  }, [state.analysis, state.writeBackResult]);

  return {
    state,
    submit,
    pickCandidate,
    goToActionPlan,
    goToWriteBack,
    goToStep,
    prefill,
    confirmWriteBack,
  };
}
