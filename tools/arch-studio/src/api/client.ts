import type { ArchGraph, ExampleResponse, SliceResponse } from "../types/graph";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function sanitizeLoopbackApiBase(raw: string | null | undefined): string {
  const fallback = "http://127.0.0.1:8765";
  if (!raw) return fallback;
  try {
    const parsed = new URL(raw);
    const allowedHost = parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost";
    if (parsed.protocol === "http:" && allowedHost && parsed.port) {
      return `${parsed.protocol}//${parsed.hostname}:${parsed.port}`;
    }
  } catch {
    return fallback;
  }
  return fallback;
}

async function parseErrorDetail(resp: Response): Promise<string> {
  try {
    const body = (await resp.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
  } catch {
    // Fallback to HTTP status text
  }
  return `HTTP ${resp.status} ${resp.statusText}`;
}

export class StudioApiClient {
  private readonly baseUrl: string;
  private readonly token: string;

  constructor(baseUrl: string, token: string) {
    this.baseUrl = sanitizeLoopbackApiBase(baseUrl);
    this.token = token.trim();
  }

  private headers(includeJsonContentType = false): HeadersInit {
    const h: Record<string, string> = {
      Authorization: `Bearer ${this.token}`,
    };
    if (includeJsonContentType) {
      h["Content-Type"] = "application/json";
    }
    return h;
  }

  async getGraph(): Promise<ArchGraph> {
    const resp = await fetch(`${this.baseUrl}/api/graph`, {
      method: "GET",
      headers: this.headers(),
    });
    if (!resp.ok) {
      throw new ApiError(resp.status, await parseErrorDetail(resp));
    }
    return (await resp.json()) as ArchGraph;
  }

  async putGraph(graph: ArchGraph): Promise<ArchGraph> {
    const resp = await fetch(`${this.baseUrl}/api/graph`, {
      method: "PUT",
      headers: this.headers(true),
      body: JSON.stringify(graph),
    });
    if (!resp.ok) {
      throw new ApiError(resp.status, await parseErrorDetail(resp));
    }
    return (await resp.json()) as ArchGraph;
  }

  async getExample(path: string): Promise<ExampleResponse> {
    const qs = new URLSearchParams({ path }).toString();
    const resp = await fetch(`${this.baseUrl}/api/example?${qs}`, {
      method: "GET",
      headers: this.headers(),
    });
    if (!resp.ok) {
      throw new ApiError(resp.status, await parseErrorDetail(resp));
    }
    return (await resp.json()) as ExampleResponse;
  }

  async sliceNode(nodeId: string, role: "coder" | "reviewer"): Promise<SliceResponse> {
    const qs = new URLSearchParams({ role }).toString();
    const resp = await fetch(
      `${this.baseUrl}/api/slice/${encodeURIComponent(nodeId)}?${qs}`,
      {
        method: "POST",
        headers: this.headers(),
      }
    );
    if (!resp.ok) {
      throw new ApiError(resp.status, await parseErrorDetail(resp));
    }
    return (await resp.json()) as SliceResponse;
  }
}
