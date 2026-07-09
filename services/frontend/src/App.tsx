import { useImpactRadarFlow } from "./hooks/useImpactRadarFlow";
import { Layout } from "./components/Layout";
import { ScreenInput } from "./components/ScreenInput";
import { ScreenDisambiguation } from "./components/ScreenDisambiguation";
import { ScreenImpact } from "./components/ScreenImpact";
import { ScreenActionPlan } from "./components/ScreenActionPlan";
import { ScreenWriteBack } from "./components/ScreenWriteBack";

export function App() {
  const { state, submit, pickCandidate, goToActionPlan, goToWriteBack, confirmWriteBack } =
    useImpactRadarFlow();

  return (
    <Layout screen={state.screen}>
      {state.screen === "input" && (
        <ScreenInput onSubmit={submit} loading={state.loading} parseError={state.parseError} />
      )}
      {state.screen === "disambiguation" && state.disambiguation && (
        <ScreenDisambiguation
          candidates={state.disambiguation.candidates}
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
        />
      )}
    </Layout>
  );
}
