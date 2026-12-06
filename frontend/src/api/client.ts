import type {
  AnalyticsSummaryResponse,
  AuditResult,
  AuditSummaryListResponse,
  CallAuditDetailResponse,
  ComplianceCategory,
  DatabaseHealthResponse,
  DetectionMethod,
  HealthResponse,
  HumanReviewDecisionRequest,
  RedisHealthResponse,
  ReviewDetailResponse,
  ReviewQueueResponse,
  RuleCatalogItem,
  Severity,
  Verdict,
  ViolationExplorerResponse,
} from "../types/vigil";

export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") || "/api/v1";

export class ApiClientError extends Error {
  status: number;
  code: string;
  requestId?: string;
  details?: unknown;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    requestId?: string,
    details?: unknown,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code = "HTTP_ERROR";
    let requestId: string | undefined;
    let details: unknown;
    try {
      const payload = await response.json();
      if (payload?.error) {
        message = payload.error.message || message;
        code = payload.error.code || code;
        requestId = payload.error.request_id;
        details = payload.error.details;
      } else if (payload?.detail) {
        message = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
      }
    } catch {
      // Ignore JSON parsing failure on non-JSON errors.
    }
    throw new ApiClientError(message, response.status, code, requestId, details);
  }

  return (await response.json()) as T;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export const vigilApi = {
  getHealth: () => requestJson<HealthResponse>("/health"),
  getDbHealth: () => requestJson<DatabaseHealthResponse>("/health/db"),
  getRedisHealth: () => requestJson<RedisHealthResponse>("/health/redis"),

  listAudits: (params?: {
    verdict?: Verdict | "";
    agent_id?: string;
    policy_version?: string;
    search?: string;
    limit?: number;
    offset?: number;
  }) =>
    requestJson<AuditSummaryListResponse>(
      `/audits${buildQuery({
        verdict: params?.verdict || undefined,
        agent_id: params?.agent_id,
        policy_version: params?.policy_version,
        search: params?.search,
        limit: params?.limit ?? 50,
        offset: params?.offset ?? 0,
      })}`,
    ),

  listViolations: (params?: {
    severity?: Severity | "";
    category?: ComplianceCategory | "";
    rule_id?: string;
    detection_method?: DetectionMethod | "";
    call_id?: string;
    search?: string;
    limit?: number;
    offset?: number;
  }) =>
    requestJson<ViolationExplorerResponse>(
      `/audits/violations${buildQuery({
        severity: params?.severity || undefined,
        category: params?.category || undefined,
        rule_id: params?.rule_id,
        detection_method: params?.detection_method || undefined,
        call_id: params?.call_id,
        search: params?.search,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`,
    ),

  listRuleCatalog: () => requestJson<RuleCatalogItem[]>("/audits/rules"),

  getAnalyticsSummary: (policyVersion?: string) =>
    requestJson<AnalyticsSummaryResponse>(
      `/audits/analytics${buildQuery({ policy_version: policyVersion })}`,
    ),

  getCallDetail: (callId: string, policyVersion?: string) =>
    requestJson<CallAuditDetailResponse>(
      `/calls/${encodeURIComponent(callId)}/detail${buildQuery({ policy_version: policyVersion })}`,
    ),

  ingestCall: (payload: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>("/calls/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runSyncAudit: (callId: string, force = false) =>
    requestJson<AuditResult>(
      `/calls/${encodeURIComponent(callId)}/audit${buildQuery({ force })}`,
      { method: "POST" },
    ),

  listReviews: (params?: {
    pending_only?: boolean;
    verdict?: Verdict | "";
    agent_id?: string;
    policy_version?: string;
    limit?: number;
    offset?: number;
  }) =>
    requestJson<ReviewQueueResponse>(
      `/reviews${buildQuery({
        pending_only: params?.pending_only ?? true,
        verdict: params?.verdict || undefined,
        agent_id: params?.agent_id,
        policy_version: params?.policy_version,
        limit: params?.limit ?? 50,
        offset: params?.offset ?? 0,
      })}`,
    ),

  getReviewDetail: (callId: string, policyVersion?: string) =>
    requestJson<ReviewDetailResponse>(
      `/reviews/${encodeURIComponent(callId)}${buildQuery({ policy_version: policyVersion })}`,
    ),

  submitReviewDecision: (callId: string, body: HumanReviewDecisionRequest) =>
    requestJson<ReviewDetailResponse>(`/reviews/${encodeURIComponent(callId)}/decision`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
