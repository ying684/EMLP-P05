/**
 * Phase 0 stub (owner: chau) - Wizard Step 4: Superset Embedded View.
 * Consumes contracts/embedded_response.schema.json with rls_enforced=true and TTL <= 300s.
 * Never transmits tenant_id from the browser client.
 */

export interface Step4EmbeddedViewProps {
  readonly embeddedUuid: string;
  readonly supersetDomain: string;
  readonly rlsEnforced: true;
}

export function Step4EmbeddedView(_props: Step4EmbeddedViewProps): null {
  return null;
}
