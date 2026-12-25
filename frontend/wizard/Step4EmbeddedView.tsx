/**
 * Wizard Step 4 (owner: chau) - Superset 6.1.0 Embedded Dashboard View.
 * Integrates @superset-ui/embedded-sdk (0.4.0) with EMLP_EMBEDDED_GUEST role (TTL 60..300s).
 * Never transmits tenant_id or user_id from the browser client; server derives tenant from session.
 */

import { embedDashboard } from "@superset-ui/embedded-sdk";

export type EmbedViewStatus = "idle" | "loading" | "mounted" | "error" | "timeout";

export interface Step4EmbeddedViewProps {
  readonly embeddedUuid: string;
  readonly datasetPk: number;
  readonly supersetDomain: string;
  readonly guestTokenEndpoint?: string;
  readonly timeoutMs?: number;
  readonly rlsEnforced: true;
  readonly onStatusChange?: (status: EmbedViewStatus, errorMessage?: string) => void;
}

export interface EmbeddedMountHandle {
  readonly unmount: () => void;
}

const DEFAULT_GUEST_TOKEN_ENDPOINT = "/api/v1/embed/guest-token";
const DEFAULT_TIMEOUT_MS = 10_000;

export async function fetchGuestTokenFromBackend(
  embeddedUuid: string,
  datasetPk: number,
  endpoint: string = DEFAULT_GUEST_TOKEN_ENDPOINT,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
): Promise<string> {
  const controller = new AbortController();
  const timerId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(endpoint, {
      method: "POST",
      credentials: "include",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      // Strictly omit tenant_id / user_id; backend extracts them from server session.
      body: JSON.stringify({
        embedded_uuid: embeddedUuid,
        dataset_pk: datasetPk,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`Guest token request failed with HTTP ${response.status}`);
    }

    const payload = (await response.json()) as { readonly token?: unknown };
    if (typeof payload.token !== "string" || payload.token.trim().length === 0) {
      throw new Error("Guest token response did not include a valid token string");
    }
    return payload.token;
  } catch (err: unknown) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error(`Guest token request timed out after ${timeoutMs}ms`);
    }
    throw err;
  } finally {
    globalThis.clearTimeout(timerId);
  }
}

export async function mountSupersetEmbeddedDashboard(
  mountPoint: HTMLElement,
  props: Step4EmbeddedViewProps,
): Promise<EmbeddedMountHandle> {
  const endpoint = props.guestTokenEndpoint ?? DEFAULT_GUEST_TOKEN_ENDPOINT;
  const timeoutMs = props.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  props.onStatusChange?.("loading");

  try {
    const mounted = await embedDashboard({
      id: props.embeddedUuid,
      supersetDomain: props.supersetDomain,
      mountPoint,
      fetchGuestToken: () =>
        fetchGuestTokenFromBackend(props.embeddedUuid, props.datasetPk, endpoint, timeoutMs),
      dashboardUiConfig: {
        hideTitle: false,
        hideChartControls: true,
      },
    });
    props.onStatusChange?.("mounted");
    return {
      unmount: () => {
        if (mounted && typeof mounted.unmount === "function") {
          mounted.unmount();
        }
      },
    };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Failed to mount Superset dashboard";
    const status: EmbedViewStatus = message.includes("timed out") ? "timeout" : "error";
    props.onStatusChange?.(status, message);
    throw err;
  }
}

export function Step4EmbeddedView(props: Step4EmbeddedViewProps): {
  readonly embeddedUuid: string;
  readonly supersetDomain: string;
  readonly dashboardUiConfig: { readonly hideTitle: false; readonly hideChartControls: true };
  readonly fetchGuestToken: () => Promise<string>;
} {
  const endpoint = props.guestTokenEndpoint ?? DEFAULT_GUEST_TOKEN_ENDPOINT;
  const timeoutMs = props.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  return {
    embeddedUuid: props.embeddedUuid,
    supersetDomain: props.supersetDomain,
    dashboardUiConfig: {
      hideTitle: false,
      hideChartControls: true,
    },
    fetchGuestToken: () =>
      fetchGuestTokenFromBackend(props.embeddedUuid, props.datasetPk, endpoint, timeoutMs),
  };
}
