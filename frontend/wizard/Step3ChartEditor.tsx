/**
 * Step 3 Chart Editor, 12-Col Grid Preview, 5-Gate Summary & Pass-2 Publish Panel (owner: nhan).
 * UX locks/hides 'pie' when distinct_count > 5 as guidance only; real security is enforced server-side.
 */

import { useState, type ReactElement } from "react";
import {
  isPieAllowedInUx,
  LAYOUT_PRESET_OPTIONS,
  maxDimensionDistinctCount,
  postWizardApprove,
  SAFE_AGGREGATE_OPTIONS,
  SAFE_VIZ_OPTIONS,
  type ApiErrorDetail,
  type ChartDraftEdit,
  type ColumnProfile5Key,
  type DashboardLayer,
  type DataProfileV110,
  type GatesReportSummary,
  type LayoutPreset,
  type PublishedDashboardResult,
  type SafeAggregate,
  type SafeVizType,
} from "./wizardTypes";

export { isPieAllowedInUx, maxDimensionDistinctCount, postWizardApprove };

export interface Step3DraftReviewProps {
  readonly dashboardId: string;
  readonly title?: string;
  readonly dashboardLayer?: DashboardLayer;
  readonly datasetId?: string;
  readonly layoutPreset: LayoutPreset;
  readonly freshnessWarning?: boolean;
  readonly gatesReport?: GatesReportSummary;
  readonly columns?: readonly ColumnProfile5Key[];
  readonly dataProfile?: DataProfileV110;
  readonly charts: readonly ChartDraftEdit[];
  readonly approved: boolean;
  readonly approveEndpoint?: string;
  readonly onUpdateChart?: (chartId: string, updated: ChartDraftEdit) => void;
  readonly onRemoveChart?: (chartId: string) => void;
  readonly onChangeLayout?: (preset: LayoutPreset) => void;
  readonly onPublished?: (result: PublishedDashboardResult) => void;
}

export function Step3DraftReviewView(props: Step3DraftReviewProps): ReactElement {
  const [approveError, setApproveError] = useState<ApiErrorDetail | null>(null);
  const [publishing, setPublishing] = useState(false);
  const columns = props.columns ?? props.dataProfile?.columns ?? [];
  const colNames = columns.map((c) => c.name);

  const handlePublish = async (): Promise<void> => {
    setPublishing(true);
    setApproveError(null);
    try {
      const res = await postWizardApprove({
        endpoint: props.approveEndpoint,
        dashboardId: props.dashboardId,
        title: props.title ?? props.dashboardId,
        dashboardLayer: props.dashboardLayer ?? "business_kpis",
        datasetId: props.datasetId ?? props.dataProfile?.dataset_id ?? "v_biz_orders_daily_no_pii",
        layoutPreset: props.layoutPreset,
        freshnessWarning: Boolean(props.freshnessWarning),
        charts: props.charts,
        dataProfile: props.dataProfile,
      });
      if (!res.ok) setApproveError(res.error);
      else props.onPublished?.(res.published);
    } finally {
      setPublishing(false);
    }
  };

  return (
    <section aria-label="Wizard Step 3 Draft Review">
      {props.freshnessWarning && (
        <div role="alert" data-testid="freshness-warning-banner">
          Freshness SLA Warning (TC03): Source Curated View data is stale.
        </div>
      )}
      {props.gatesReport && (
        <div data-testid="five-gates-summary">
          <strong>5-Gate Verification:</strong> Passed [{props.gatesReport.gates_passed.join(", ")}]
          {props.gatesReport.fallback_triggered ? " (Gate 5 Safe 3-Chart Fallback active)" : ""}
        </div>
      )}
      <label>
        Layout Preset (12-col):
        <select aria-label="Layout Preset" value={props.layoutPreset} onChange={(e) => props.onChangeLayout?.(e.target.value as LayoutPreset)}>
          {LAYOUT_PRESET_OPTIONS.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </label>
      <div data-testid="grid-12col-preview" style={{ display: "grid", gridTemplateColumns: "repeat(12, minmax(0, 1fr))", gap: "8px", margin: "12px 0" }}>
        {props.charts.map((ch) => (
          <div key={ch.chartId} style={{ gridColumn: `span ${ch.gridWidth ?? 6}`, border: "1px solid #cbd5e1", padding: "8px" }}>
            <strong>{ch.title}</strong> ({ch.vizType}, width {ch.gridWidth ?? 6}/12)
          </div>
        ))}
      </div>
      {props.charts.map((chart) => {
        const maxDist = maxDimensionDistinctCount(chart, columns);
        const allowPieUx = isPieAllowedInUx(chart, columns);
        const visibleViz = SAFE_VIZ_OPTIONS.filter((v) => v !== "pie" || allowPieUx || chart.vizType === "pie");
        return (
          <article key={chart.chartId} style={{ border: "1px solid #94a3b8", padding: "10px", marginBottom: "8px" }}>
            <input aria-label={`Title for ${chart.chartId}`} value={chart.title} onChange={(e) => props.onUpdateChart?.(chart.chartId, { ...chart, title: e.target.value })} />
            <select aria-label={`Viz type for ${chart.chartId}`} value={chart.vizType} onChange={(e) => props.onUpdateChart?.(chart.chartId, { ...chart, vizType: e.target.value as SafeVizType })}>
              {visibleViz.map((viz) => (
                <option key={viz} value={viz} disabled={viz === "pie" && !allowPieUx}>
                  {viz === "pie" && !allowPieUx ? "pie (UX locked: distinct_count > 5)" : viz}
                </option>
              ))}
            </select>
            {!allowPieUx && <small>UX guard: pie hidden/locked (distinct_count={maxDist} &gt; 5; enforced on backend Pass-2).</small>}
            {chart.metrics.map((m, idx) => (
              <div key={`${chart.chartId}-m-${idx}`}>
                <select aria-label={`Metric column ${idx}`} value={m.column} onChange={(e) => props.onUpdateChart?.(chart.chartId, { ...chart, metrics: chart.metrics.map((it, i) => (i === idx ? { ...it, column: e.target.value } : it)) })}>
                  {(colNames.includes(m.column) ? colNames : [m.column, ...colNames]).map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <select aria-label={`Metric aggregate ${idx}`} value={m.aggregate} onChange={(e) => props.onUpdateChart?.(chart.chartId, { ...chart, metrics: chart.metrics.map((it, i) => (i === idx ? { ...it, aggregate: e.target.value as SafeAggregate } : it)) })}>
                  {SAFE_AGGREGATE_OPTIONS.map((agg) => <option key={agg} value={agg}>{agg}</option>)}
                </select>
                <input aria-label={`Metric label ${idx}`} value={m.label} onChange={(e) => props.onUpdateChart?.(chart.chartId, { ...chart, metrics: chart.metrics.map((it, i) => (i === idx ? { ...it, label: e.target.value } : it)) })} />
              </div>
            ))}
            <button type="button" disabled={props.charts.length <= 1} onClick={() => props.onRemoveChart?.(chart.chartId)}>Remove Chart</button>
          </article>
        );
      })}
      {approveError && (
        <div role="alert" data-testid="approve-422-error">
          <strong>HTTP {approveError.status_code} ({approveError.error_code})</strong>
          {approveError.gate !== undefined ? ` [Gate ${approveError.gate}]` : ""}: {approveError.message}
        </div>
      )}
      <button type="button" disabled={publishing || props.charts.length === 0} onClick={() => void handlePublish()}>
        {publishing ? "Publishing..." : "Xuất bản"}
      </button>
    </section>
  );
}
