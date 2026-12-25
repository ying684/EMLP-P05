/**
 * Shared TypeScript contracts for EMLP-P05 Wizard Steps 1-4 (Zero-PII v1.1.0).
 * Never models or transmits tenant_id from the browser client.
 */

export const ALLOWED_CURATED_VIEWS = [
  "v_feature_store_health_no_pii",
  "v_ml_prod_predictions_daily_no_pii",
  "v_ml_prod_drift_no_pii",
  "v_biz_orders_daily_no_pii",
] as const;

export type CuratedViewId = (typeof ALLOWED_CURATED_VIEWS)[number];
export type DashboardLayer = "feature_store" | "model_prod" | "business_kpis";
export type SafeVizType =
  | "big_number_total"
  | "echarts_timeseries_line"
  | "echarts_timeseries_bar"
  | "pie"
  | "table";
export type SafeAggregate = "SUM" | "AVG" | "COUNT" | "MIN" | "MAX";
export type LayoutPreset =
  | "kpi_top_trend_grid"
  | "executive_2x2"
  | "feature_drift_split"
  | "table_detail_focus";

export interface ColumnProfile5Key {
  readonly name: string;
  readonly dtype: "integer" | "float" | "boolean" | "string" | "date" | "timestamp" | "categorical";
  readonly null_pct: number;
  readonly distinct_count: number;
  readonly is_pii_dropped: false;
}

export interface FreshnessBlock {
  readonly max_event_time: string;
  readonly profiled_at: string;
  readonly lag_hours: number;
  readonly sla_hours: number;
  readonly is_stale: boolean;
}

export interface OutputIntentSpec {
  readonly dashboard_layer: DashboardLayer;
  readonly business_goal: string;
  readonly target_kpis: readonly string[];
  readonly time_column?: string | null;
  readonly pii_scan_status?: "passed_clean" | "redacted_clean";
}

export interface DataProfileV110 {
  readonly schema_version: "1.1.0";
  readonly dataset_id: CuratedViewId | string;
  readonly rls_tenant_column: string;
  readonly source_view_mode: "curated_no_pii_view";
  readonly row_count: number;
  readonly freshness: FreshnessBlock;
  readonly output_intent: OutputIntentSpec;
  readonly columns: readonly ColumnProfile5Key[];
}

export interface SimpleMetricDraft {
  readonly column: string;
  readonly aggregate: SafeAggregate;
  readonly label: string;
}

export interface ChartDraftEdit {
  readonly chartId: string;
  readonly title: string;
  readonly vizType: SafeVizType;
  readonly metrics: readonly SimpleMetricDraft[];
  readonly dimensions?: readonly string[];
  readonly timeColumn?: string | null;
  readonly timeRange?: string;
  readonly gridWidth?: number;
  readonly rowLimit?: number;
  readonly orderDesc?: boolean;
  readonly groupOthersWhenLimitReached?: false;
  readonly queryMode?: "aggregate";
  readonly serverPagination?: boolean;
  readonly serverPageLength?: number;
}

export interface GatesReportSummary {
  readonly gates_passed: readonly number[];
  readonly pipeline_order?: readonly string[];
  readonly fallback_triggered: boolean;
  readonly retries_used?: number;
  readonly gate4_adjustments?: readonly {
    readonly chart_id: string;
    readonly from_viz_type: string;
    readonly to_viz_type: string;
    readonly reason: string;
  }[];
}

export interface ApiErrorDetail {
  readonly status_code: number;
  readonly error_code: string;
  readonly message: string;
  readonly gate?: number;
  readonly details?: Readonly<Record<string, unknown>>;
}

export interface PublishedDashboardResult {
  readonly embedded_uuid: string;
  readonly dataset_pk: number;
  readonly dashboard_pk: number;
  readonly publish_spec: Readonly<Record<string, unknown>>;
}

export const SAFE_VIZ_OPTIONS: readonly SafeVizType[] = [
  "big_number_total",
  "echarts_timeseries_line",
  "echarts_timeseries_bar",
  "pie",
  "table",
];
export const SAFE_AGGREGATE_OPTIONS: readonly SafeAggregate[] = ["SUM", "AVG", "COUNT", "MIN", "MAX"];
export const LAYOUT_PRESET_OPTIONS: readonly LayoutPreset[] = [
  "kpi_top_trend_grid",
  "executive_2x2",
  "feature_drift_split",
  "table_detail_focus",
];

export const PIE_UX_MAX_DISTINCT = 5;

export function maxDimensionDistinctCount(chart: ChartDraftEdit, columns: readonly ColumnProfile5Key[]): number {
  const byName = new Map(columns.map((c) => [c.name, c.distinct_count]));
  return (chart.dimensions ?? []).reduce((acc, dim) => Math.max(acc, byName.get(dim) ?? 0), 0);
}

export function isPieAllowedInUx(chart: ChartDraftEdit, columns: readonly ColumnProfile5Key[]): boolean {
  return maxDimensionDistinctCount(chart, columns) <= PIE_UX_MAX_DISTINCT;
}

export function chartDraftToContract2(chart: ChartDraftEdit): Record<string, unknown> {
  const base: Record<string, unknown> = {
    chart_id: chart.chartId,
    title: chart.title,
    viz_type: chart.vizType,
    metrics: chart.metrics.map((m) => ({ column: m.column, aggregate: m.aggregate, label: m.label })),
    grid_width: chart.gridWidth ?? (chart.vizType === "table" ? 12 : chart.vizType === "big_number_total" ? 4 : 6),
    row_limit: chart.rowLimit ?? (chart.vizType === "pie" ? 5 : chart.vizType === "echarts_timeseries_bar" ? 10 : chart.vizType === "table" ? 10000 : 1000),
  };
  if (chart.dimensions && chart.dimensions.length > 0) base.dimensions = [...chart.dimensions];
  if (chart.timeColumn !== undefined) base.time_column = chart.timeColumn;
  if (chart.timeRange) base.time_range = chart.timeRange;
  if (chart.vizType === "echarts_timeseries_bar") {
    base.row_limit = Math.min(Number(base.row_limit), 10);
    base.order_desc = true;
    base.group_others_when_limit_reached = false;
  } else if (chart.vizType === "pie") {
    base.row_limit = Math.min(Number(base.row_limit), 5);
  } else if (chart.vizType === "table") {
    base.query_mode = "aggregate";
    base.server_pagination = true;
    base.server_page_length = chart.serverPageLength ?? 50;
    base.row_limit = Math.min(Number(base.row_limit), 10000);
  }
  return base;
}

export async function postWizardApprove(params: {
  readonly endpoint?: string;
  readonly dashboardId: string;
  readonly title: string;
  readonly dashboardLayer: DashboardLayer;
  readonly datasetId: string;
  readonly layoutPreset: LayoutPreset;
  readonly freshnessWarning: boolean;
  readonly charts: readonly ChartDraftEdit[];
  readonly dataProfile?: DataProfileV110;
}): Promise<{ readonly ok: true; readonly published: PublishedDashboardResult } | { readonly ok: false; readonly error: ApiErrorDetail }> {
  const spec = {
    schema_version: "1.1.0",
    dashboard_id: params.dashboardId,
    title: params.title,
    dashboard_layer: params.dashboardLayer,
    dataset_id: params.datasetId,
    layout_preset: params.layoutPreset,
    time_range: "No filter",
    freshness_warning: params.freshnessWarning,
    charts: params.charts.map(chartDraftToContract2),
  };
  const body: Record<string, unknown> = { dashboard_spec: spec };
  if (params.dataProfile) body.data_profile = params.dataProfile;
  const res = await fetch(params.endpoint ?? "/api/v1/wizard/approve", {
    method: "POST",
    credentials: "include",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = (await res.json()) as Record<string, unknown>;
  if (!res.ok) {
    return {
      ok: false,
      error: {
        status_code: res.status,
        error_code: String(data.error_code ?? `HTTP_${res.status}`),
        message: String(data.message ?? "Approval rejected by Backend Re-Validation Gate."),
        gate: typeof data.gate === "number" ? data.gate : undefined,
        details: (data.details as Record<string, unknown> | undefined) ?? undefined,
      },
    };
  }
  const compiled = (data.compiled as PublishedDashboardResult | undefined) ?? {
    embedded_uuid: "", dataset_pk: 0, dashboard_pk: 0, publish_spec: {},
  };
  return { ok: true, published: compiled };
}
