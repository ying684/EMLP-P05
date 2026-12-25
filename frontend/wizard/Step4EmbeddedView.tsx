/**
 * Wizard Step 4 (owner: chau) - Superset Embedded View.
 * Consumes contracts/embed_publish_spec.v1.1.0.schema.json with EMLP_EMBEDDED_GUEST role and TTL 60..300s.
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
