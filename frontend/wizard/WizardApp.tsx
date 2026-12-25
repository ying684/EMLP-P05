/// <reference types="vite/client" />
/**
 * EMLP-P05 Closed-Loop 4-Step Embedded Auto Dashboard Wizard Shell.
 */

import { useState, type ReactElement } from "react";
import { Step1Input } from "./Step1Input";
import { Step2OutputIntent } from "./Step2OutputIntent";
import { Step3DraftReview } from "./Step3DraftReview";
import { Step4EmbeddedContainer } from "./Step4EmbeddedView";
import type {
  ChartDraftEdit,
  CuratedViewId,
  DashboardLayer,
  DataProfileV110,
  GatesReportSummary,
  LayoutPreset,
  PublishedDashboardResult,
  SimpleMetricDraft,
} from "./wizardTypes";

function toChartEdits(rawCharts: readonly Record<string, unknown>[]): ChartDraftEdit[] {
  return rawCharts.map((ch) => ({
    chartId: String(ch.chart_id ?? ""),
    title: String(ch.title ?? ""),
    vizType: ch.viz_type as ChartDraftEdit["vizType"],
    metrics: ((ch.metrics as readonly SimpleMetricDraft[] | undefined) ?? []).map((m) => ({
      column: String(m.column),
      aggregate: m.aggregate,
      label: String(m.label),
    })),
    dimensions: Array.isArray(ch.dimensions) ? ch.dimensions.map(String) : undefined,
    timeColumn: ch.time_column !== undefined ? (ch.time_column as string | null) : undefined,
    timeRange: typeof ch.time_range === "string" ? ch.time_range : undefined,
    gridWidth: typeof ch.grid_width === "number" ? ch.grid_width : undefined,
    rowLimit: typeof ch.row_limit === "number" ? ch.row_limit : undefined,
    serverPageLength: typeof ch.server_page_length === "number" ? ch.server_page_length : undefined,
  }));
}

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost"]);

function parseHttpsUrl(raw: string | undefined): URL | null {
  const trimmed = (raw ?? "").trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "https:" && !parsed.username && !parsed.password ? parsed : null;
  } catch {
    return null;
  }
}

function readInitialEmbedFromUrl(): { readonly published: PublishedDashboardResult | null; readonly supersetDomain: string } {
  const configuredOrigin = parseHttpsUrl(import.meta.env.VITE_SUPERSET_ORIGIN)?.origin;
  const locOrigin = globalThis.location?.origin;
  const defaultSupersetOrigin =
    configuredOrigin ?? (locOrigin && locOrigin !== "null" ? locOrigin : "https://bi.emlp.example.com");
  const allowedOrigins = new Set(
    String(import.meta.env.VITE_ALLOWED_SUPERSET_ORIGINS ?? "")
      .split(",")
      .map((item) => parseHttpsUrl(item)?.origin)
      .filter((origin): origin is string => Boolean(origin)),
  );
  const search = typeof globalThis.location?.search === "string" ? globalThis.location.search : "";
  const params = new URLSearchParams(search);
  const parsedQuery = parseHttpsUrl(params.get("superset_domain") ?? undefined);
  const currentHost = (globalThis.location?.hostname ?? "").toLowerCase();
  const isLoopbackPair =
    parsedQuery !== null &&
    LOOPBACK_HOSTS.has(currentHost) &&
    LOOPBACK_HOSTS.has(parsedQuery.hostname.toLowerCase());
  const supersetDomain =
    parsedQuery !== null && (allowedOrigins.has(parsedQuery.origin) || isLoopbackPair)
      ? parsedQuery.origin
      : defaultSupersetOrigin;
  const embedUuid = params.get("embed_uuid")?.trim() ?? "";
  const rawPk = Number.parseInt(params.get("dataset_pk") ?? "", 10);
  if (embedUuid.length === 36 && Number.isInteger(rawPk) && rawPk >= 1) {
    return {
      supersetDomain,
      published: { dashboard_pk: 0, embedded_uuid: embedUuid, dataset_pk: rawPk, publish_spec: {} },
    };
  }
  return { supersetDomain, published: null };
}

export function WizardApp(): ReactElement {
  const initialEmbed = readInitialEmbedFromUrl();
  const [datasetId, setDatasetId] = useState<CuratedViewId>("v_biz_orders_daily_no_pii");
  const [profile, setProfile] = useState<DataProfileV110 | null>(null);
  const [layer, setLayer] = useState<DashboardLayer>("business_kpis");
  const [goal, setGoal] = useState("Monitor daily net revenue and order share by region");
  const [kpis, setKpis] = useState<readonly string[]>(["net_revenue_vnd"]);
  const [dashboardId, setDashboardId] = useState("auto_business_kpis_draft");
  const [layoutPreset, setLayoutPreset] = useState<LayoutPreset>("kpi_top_trend_grid");
  const [freshnessWarning, setFreshnessWarning] = useState(false);
  const [gatesReport, setGatesReport] = useState<GatesReportSummary | undefined>(undefined);
  const [charts, setCharts] = useState<readonly ChartDraftEdit[]>([]);
  const [published, setPublished] = useState<PublishedDashboardResult | null>(initialEmbed.published);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", maxWidth: "1080px", margin: "0 auto", padding: "16px" }}>
      <h1>EMLP-P05 Embedded Auto Dashboard Wizard (Steps 1-4)</h1>
      <Step1Input
        datasetId={datasetId}
        defaultLayer={layer}
        onSelectDataset={setDatasetId}
        onProfileLoaded={(p) => {
          setProfile(p);
          setFreshnessWarning(Boolean(p.freshness.is_stale));
        }}
      />
      <Step2OutputIntent
        dashboardLayer={layer}
        businessGoal={goal}
        targetKpis={kpis}
        dataProfile={profile}
        onChangeIntent={(next) => {
          setLayer(next.dashboardLayer);
          setGoal(next.businessGoal);
          setKpis(next.targetKpis);
        }}
        onDraftGenerated={(payload) => {
          const spec = payload.dashboard_spec as Record<string, unknown> | undefined;
          if (!spec) return;
          setDashboardId(String(spec.dashboard_id ?? "auto_business_kpis_draft"));
          setLayoutPreset((spec.layout_preset as LayoutPreset | undefined) ?? "kpi_top_trend_grid");
          setFreshnessWarning(Boolean(payload.freshness_warning ?? spec.freshness_warning));
          setGatesReport(payload.gates_report as GatesReportSummary | undefined);
          setCharts(toChartEdits((spec.charts as readonly Record<string, unknown>[] | undefined) ?? []));
        }}
      />
      {charts.length > 0 && (
        <Step3DraftReview
          dashboardId={dashboardId}
          dashboardLayer={layer}
          datasetId={datasetId}
          layoutPreset={layoutPreset}
          freshnessWarning={freshnessWarning}
          gatesReport={gatesReport}
          dataProfile={profile ?? undefined}
          charts={charts}
          approved={published !== null}
          onChangeLayout={setLayoutPreset}
          onUpdateChart={(cid, updated) => setCharts((prev) => prev.map((c) => (c.chartId === cid ? updated : c)))}
          onRemoveChart={(cid) => setCharts((prev) => prev.filter((c) => c.chartId !== cid))}
          onPublished={setPublished}
        />
      )}
      {published && published.embedded_uuid && (
        <Step4EmbeddedContainer
          embeddedUuid={published.embedded_uuid}
          datasetPk={published.dataset_pk}
          supersetDomain={initialEmbed.supersetDomain}
          rlsEnforced={true}
        />
      )}
    </main>
  );
}
