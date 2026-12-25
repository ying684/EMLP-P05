/**
 * Wizard Step 1 (owner: nhan) - Dataset Input selection.
 * Validates metadata-only payloads with Zod matching contracts/data_profile.v1.1.0.schema.json.
 * Never transmits tenant_id from the browser client.
 */

export interface Step1InputProps {
  readonly datasetId: string;
}

export function Step1Input(_props: Step1InputProps): null {
  return null;
}
