/**
 * Wizard Step 3 (owner: nhan) - Human-in-the-loop Draft Review & Pass-2 Backend Approval.
 * Validates against DashboardSpec v1.1.0; delegates editor & postWizardApprove to Step3ChartEditor.
 */

import type { ReactElement } from "react";
import { Step3DraftReviewView, type Step3DraftReviewProps } from "./Step3ChartEditor";
import type { ChartDraftEdit, LayoutPreset, SafeAggregate, SafeVizType, SimpleMetricDraft } from "./wizardTypes";

export type { ChartDraftEdit, LayoutPreset, SafeAggregate, SafeVizType, SimpleMetricDraft, Step3DraftReviewProps };

export function Step3DraftReview(props: Step3DraftReviewProps): ReactElement {
  return <Step3DraftReviewView {...props} />;
}
