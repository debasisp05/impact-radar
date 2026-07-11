import { useEffect } from "react";
import { canNavigateTo, useImpactRadarFlow } from "./hooks/useImpactRadarFlow";
import { useAssetTree } from "./hooks/useAssetTree";
import { useExecutionLog } from "./hooks/useExecutionLog";
import { Layout } from "./components/Layout";
import { AssetTreePane } from "./components/AssetTreePane";
import { ExecutionLogPane } from "./components/ExecutionLogPane";
import { ScreenInput } from "./components/ScreenInput";
import { ScreenDisambiguation } from "./components/ScreenDisambiguation";
import { ScreenImpact } from "./components/ScreenImpact";
import { ScreenActionPlan } from "./components/ScreenActionPlan";
import { ScreenWriteBack } from "./components/ScreenWriteBack";

export function App() {
  const { state, submit, pickCandidate, goToActionPlan, goToWriteBack, goToStep, prefill, confirmWriteBack } =
    useImpactRadarFlow();
  const tree = useAssetTree();
  const { markUpdated } = tree;

  // Same analysis_id carries through analysis -> write-back, so this one log
  // accumulates across the whole flow (see useExecutionLog's docstring for
  // why analysis-phase events replay right after loading flips false rather
  // than trickling in live).
  const analysisId = state.analysis?.analysis_id ?? state.disambiguation?.analysis_id ?? null;
  const executionLog = useExecutionLog(analysisId, state.loading);

  // On a successful write-back, highlight the updated asset in the tree and
  // surface the recorded note under its documentation.
  const writeBack = state.writeBackResult;
  useEffect(() => {
    if (writeBack?.success) markUpdated(writeBack.urn);
  }, [writeBack, markUpdated]);

  const writeBackNote =
    writeBack?.success ? { urn: writeBack.urn, summary: writeBack.summary } : null;

  return (
    <Layout
      screen={state.screen}
      canNavigate={(s) => canNavigateTo(s, state)}
      onNavigate={goToStep}
      sidebar={<AssetTreePane tree={tree} onUseAsset={prefill} writeBackNote={writeBackNote} />}
      logPane={<ExecutionLogPane log={executionLog} />}
    >
      {state.screen === "input" && (
        <ScreenInput
          onSubmit={submit}
          loading={state.loading}
          parseError={state.parseError}
          prefill={state.prefillText}
        />
      )}
      {state.screen === "disambiguation" && state.disambiguation && (
        <ScreenDisambiguation
          candidates={state.disambiguation.candidates}
          message={state.disambiguation.message}
          onPick={pickCandidate}
          loading={state.loading}
        />
      )}
      {state.screen === "impact" && state.analysis && (
        <ScreenImpact analysis={state.analysis} onNext={goToActionPlan} />
      )}
      {state.screen === "action-plan" && state.analysis && (
        <ScreenActionPlan analysis={state.analysis} onNext={goToWriteBack} />
      )}
      {state.screen === "write-back" && (
        <ScreenWriteBack
          onConfirm={confirmWriteBack}
          result={state.writeBackResult}
          loading={state.loading}
          error={state.writeBackError}
          assetName={state.analysis?.resolved_asset.name}
        />
      )}
    </Layout>
  );
}
