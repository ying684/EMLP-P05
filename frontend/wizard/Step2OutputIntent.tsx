/**
 * Wizard Step 2 (owner: nhan) - Output Intent selection & Draft Generation trigger.
 * Supports 3 dashboard layers: feature_store, model_prod, business_kpis.
 * Never transmits tenant_id from the browser client.
 */

import { useState, type ReactElement } from "react";
import type { ApiErrorDetail, DashboardLayer, DataProfileV110 } from "./wizardTypes";

export type { DashboardLayer };

export interface Step2OutputIntentProps {
  readonly dashboardLayer: DashboardLayer;
  readonly businessGoal: string;
  readonly targetKpis: readonly string[];
  readonly dataProfile?: DataProfileV110 | null;
  readonly intentEndpoint?: string;
  readonly draftEndpoint?: string;
  readonly onChangeIntent?: (next: {
    readonly dashboardLayer: DashboardLayer;
    readonly businessGoal: string;
    readonly targetKpis: readonly string[];
  }) => void;
  readonly onDraftGenerated?: (payload: Readonly<Record<string, unknown>>) => void;
}

const LAYERS: readonly DashboardLayer[] = ["feature_store", "model_prod", "business_kpis"];

export function Step2OutputIntent(props: Step2OutputIntentProps): ReactElement {
  const [layer, setLayer] = useState<DashboardLayer>(props.dashboardLayer);
  const [goal, setGoal] = useState<string>(props.businessGoal);
  const [kpiText, setKpiText] = useState<string>(props.targetKpis.join(", "));
  const [piiStatus, setPiiStatus] = useState<string | null>(null);
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const parseKpis = (raw: string): string[] =>
    raw.split(",").map((s) => s.trim()).filter((s) => s.length > 0);

  const handleGenerateDraft = async (): Promise<void> => {
    setSubmitting(true);
    setError(null);
    const kpis = parseKpis(kpiText);
    props.onChangeIntent?.({ dashboardLayer: layer, businessGoal: goal, targetKpis: kpis });

    try {
      const intentRes = await fetch(props.intentEndpoint ?? "/api/v1/wizard/intent", {
        method: "POST",
        credentials: "include",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({
          output_intent: { dashboard_layer: layer, business_goal: goal, target_kpis: kpis },
          data_profile: props.dataProfile ?? undefined,
        }),
      });
      const intentJson = (await intentRes.json()) as Record<string, unknown>;
      if (!intentRes.ok) {
        setError({
          status_code: intentRes.status,
          error_code: String(intentJson.error_code ?? "INTENT_ERROR"),
          message: String(intentJson.message ?? "Invalid output intent."),
        });
        return;
      }
      const scannedIntent = intentJson.output_intent as { readonly pii_scan_status?: string } | undefined;
      setPiiStatus(scannedIntent?.pii_scan_status ?? "passed_clean");

      // Never transmit client data_profile to /draft; backend reads authoritative server-side DataProfile.
      const draftBody: Record<string, unknown> = {
        dataset_id: props.dataProfile?.dataset_id ?? "v_biz_orders_daily_no_pii",
      };

      const draftRes = await fetch(props.draftEndpoint ?? "/api/v1/wizard/draft", {
        method: "POST",
        credentials: "include",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify(draftBody),
      });
      const draftJson = (await draftRes.json()) as Record<string, unknown>;
      if (!draftRes.ok) {
        setError({
          status_code: draftRes.status,
          error_code: String(draftJson.error_code ?? "DRAFT_ERROR"),
          message: String(draftJson.message ?? "Draft generation failed."),
        });
        return;
      }
      props.onDraftGenerated?.(draftJson);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section aria-label="Wizard Step 2 Output Intent">
      <h2>Step 2: Configure Output Intent</h2>
      <label>
        Dashboard Layer:
        <select aria-label="Dashboard Layer" value={layer} onChange={(e) => setLayer(e.target.value as DashboardLayer)}>
          {LAYERS.map((l) => (
            <option key={l} value={l}>{l}</option>
          ))}
        </select>
      </label>
      <label>
        Business Goal (Zero-PII scanned):
        <input aria-label="Business Goal" value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={240} />
      </label>
      <label>
        Target KPIs (comma-separated):
        <input aria-label="Target KPIs" value={kpiText} onChange={(e) => setKpiText(e.target.value)} />
      </label>
      {piiStatus && <p data-testid="pii-scan-status">Outbound PII Scan: {piiStatus}</p>}
      {error && (
        <div role="alert" data-testid="step2-error">
          HTTP {error.status_code} ({error.error_code}): {error.message}
        </div>
      )}
      <button type="button" disabled={submitting} onClick={() => void handleGenerateDraft()}>
        {submitting ? "Generating Draft..." : "Generate Safe Draft"}
      </button>
    </section>
  );
}
