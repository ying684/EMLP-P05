/**
 * Wizard Step 1 (owner: nhan) - Curated View Input & Zero-PII Metadata Profile.
 * Locked strictly to the 4 allowlisted Curated Views. Never transmits tenant_id from browser.
 */

import { useState, type ReactElement } from "react";
import {
  ALLOWED_CURATED_VIEWS,
  type ApiErrorDetail,
  type CuratedViewId,
  type DashboardLayer,
  type DataProfileV110,
} from "./wizardTypes";

export interface Step1InputProps {
  readonly datasetId: string;
  readonly profileEndpoint?: string;
  readonly defaultLayer?: DashboardLayer;
  readonly onSelectDataset?: (datasetId: CuratedViewId) => void;
  readonly onProfileLoaded?: (profile: DataProfileV110) => void;
}

export async function fetchCuratedViewProfile(params: {
  readonly datasetId: CuratedViewId;
  readonly dashboardLayer: DashboardLayer;
  readonly businessGoal: string;
  readonly targetKpis: readonly string[];
  readonly endpoint?: string;
}): Promise<{ readonly ok: true; readonly profile: DataProfileV110 } | { readonly ok: false; readonly error: ApiErrorDetail }> {
  const res = await fetch(params.endpoint ?? "/api/v1/wizard/profile", {
    method: "POST",
    credentials: "include",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({
      dataset_id: params.datasetId,
      output_intent: {
        dashboard_layer: params.dashboardLayer,
        business_goal: params.businessGoal,
        target_kpis: [...params.targetKpis],
      },
    }),
  });
  const data = (await res.json()) as Record<string, unknown>;
  if (!res.ok) {
    return {
      ok: false,
      error: {
        status_code: res.status,
        error_code: String(data.error_code ?? `HTTP_${res.status}`),
        message: String(data.message ?? "Input verification failed."),
        details: data.details as Record<string, unknown> | undefined,
      },
    };
  }
  return { ok: true, profile: data.data_profile as DataProfileV110 };
}

export function Step1Input(props: Step1InputProps): ReactElement {
  const initialView: CuratedViewId = ALLOWED_CURATED_VIEWS.includes(props.datasetId as CuratedViewId)
    ? (props.datasetId as CuratedViewId)
    : "v_biz_orders_daily_no_pii";
  const [selected, setSelected] = useState<CuratedViewId>(initialView);
  const [profile, setProfile] = useState<DataProfileV110 | null>(null);
  const [error, setError] = useState<ApiErrorDetail | null>(null);
  const [loading, setLoading] = useState(false);

  const handleProfile = async (): Promise<void> => {
    setLoading(true);
    setError(null);
    const result = await fetchCuratedViewProfile({
      datasetId: selected,
      dashboardLayer: props.defaultLayer ?? "business_kpis",
      businessGoal: `Profile curated view ${selected}`,
      targetKpis: [selected === "v_biz_orders_daily_no_pii" ? "net_revenue_vnd" : "row_count"],
      endpoint: props.profileEndpoint,
    });
    setLoading(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setProfile(result.profile);
    props.onProfileLoaded?.(result.profile);
  };

  return (
    <section aria-label="Wizard Step 1 Dataset Input">
      <h2>Step 1: Select Zero-PII Curated View</h2>
      <label>
        Curated View:
        <select
          aria-label="Curated View"
          value={selected}
          onChange={(e) => {
            const next = e.target.value as CuratedViewId;
            setSelected(next);
            props.onSelectDataset?.(next);
          }}
        >
          {ALLOWED_CURATED_VIEWS.map((view) => (
            <option key={view} value={view}>{view}</option>
          ))}
        </select>
      </label>
      <button type="button" disabled={loading} onClick={() => void handleProfile()}>
        {loading ? "Profiling..." : "Verify & Profile"}
      </button>

      {error && (
        <div role="alert" data-testid="step1-error">
          HTTP {error.status_code} ({error.error_code}): {error.message}
        </div>
      )}

      {profile && (
        <div data-testid="step1-profile-summary">
          <p>Rows: {profile.row_count} | PII Scan: {profile.output_intent.pii_scan_status}</p>
          {profile.freshness.is_stale && (
            <div role="alert">Freshness SLA Warning (TC03): lag {profile.freshness.lag_hours}h &gt; {profile.freshness.sla_hours}h</div>
          )}
          <ul>
            {profile.columns.map((c) => (
              <li key={c.name}>{c.name} ({c.dtype}, null={c.null_pct}%, distinct={c.distinct_count})</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
