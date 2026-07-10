import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/global.css";
import "./components/RiskBadge.css";
import "./components/Layout.css";
import "./components/AssetTreePane.css";
import "./components/ExecutionLogPane.css";
import "./components/ScreenInput.css";
import "./components/ScreenDisambiguation.css";
import "./components/ScreenImpact.css";
import "./components/ScreenActionPlan.css";
import "./components/ScreenWriteBack.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
