/**
 * Phase 0 stub (owner: nhan) - Wizard Step 2: Output Intent selection.
 * Supports 3 dashboard layers: feature_store, model_prod, business_kpis.
 */

export type DashboardLayer = "feature_store" | "model_prod" | "business_kpis";

export interface Step2OutputIntentProps {
  readonly dashboardLayer: DashboardLayer;
  readonly businessGoal: string;
  readonly targetKpis: readonly string[];
}

export function Step2OutputIntent(_props: Step2OutputIntentProps): null {
  return null;
}
