/**
 * Wizard Step 3 (owner: nhan) - Human-in-the-loop Draft DashboardSpec Review.
 * Supports editing chart title, safe viz_type (5 allowlisted types), structured SIMPLE {column, aggregate, label}
 * metrics, layout_preset selection, and chart removal before approval.
 * Every approved draft MUST pass the Backend Re-Validation Gate (Gates 1-4, anti-TOCTOU) against
 * contracts/dashboard_spec.v1.1.0.schema.json before Superset compilation.
 */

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
}

export interface Step3DraftReviewProps {
  readonly dashboardId: string;
  readonly layoutPreset: LayoutPreset;
  readonly charts: readonly ChartDraftEdit[];
  readonly approved: boolean;
  readonly onUpdateChart?: (chartId: string, updated: ChartDraftEdit) => void;
  readonly onRemoveChart?: (chartId: string) => void;
  readonly onChangeLayout?: (preset: LayoutPreset) => void;
}

export function Step3DraftReview(_props: Step3DraftReviewProps): null {
  return null;
}
