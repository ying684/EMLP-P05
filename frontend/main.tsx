import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { WizardApp } from "./wizard/WizardApp";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <WizardApp />
    </StrictMode>,
  );
}
