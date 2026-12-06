export type Verdict = "PASS" | "FAIL" | "REVIEW";
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type DetectionMethod = "invariant" | "deterministic" | "ml" | "hybrid";
export type SemanticLabel =
  | "SAFE"
  | "THREAT"
  | "COERCION"
  | "MISREPRESENTATION"
  | "PRIVACY_RISK"
  | "ABUSIVE_LANGUAGE";

export type ComplianceCategory =
  | "IDENTITY_VERIFICATION"
  | "CREDENTIAL_SOLICITATION"
  | "PRIVACY_DISCLOSURE"
  | "THREAT_AND_INTIMIDATION"
  | "COERCION_AND_HARASSMENT"
  | "FINANCIAL_MISREPRESENTATION"
  | "MANDATORY_DISCLOSURE"
  | "PROHIBITED_COMMUNICATION";

export type CallStatus = "ingested" | "queued" | "processing" | "completed" | "failed";

export interface RuleCatalogItem {
  rule_id: string;
  invariant_id: string | null;
  name: string;
  description: string;
  category: ComplianceCategory;
  severity: Severity;
}

export interface Violation {
  rule_id: string;
  invariant_id: string | null;
  category: ComplianceCategory;
  severity: Severity;
  detection_method: DetectionMethod;
  utterance_index: number | null;
  speaker: string | null;
  timestamp: number | null;
  evidence_text: string;
  confidence: number;
  explanation: string;
  metadata: Record<string, unknown>;
}

export interface EventValidationIssue {
  invariant_id: string;
  issue_type: string;
  severity: string;
  message: string;
  event_types: string[];
  timestamps: number[];
}

export interface SemanticPrediction {
  utterance_index: number;
  speaker: string;
  timestamp: number;
  text: string;
  predicted_label: SemanticLabel;
  confidence: number;
  probabilities: Record<string, number>;
  requires_review: boolean;
}

export interface HumanReviewRecord {
  reviewer_id: string;
  decision: Verdict;
  comments: string;
  reviewed_at: string;
}

export interface AuditResult {
  audit_id: string;
  call_id: string;
  agent_id: string | null;
  verdict: Verdict;
  original_machine_verdict: Verdict;
  violations: Violation[];
  event_issues: EventValidationIssue[];
  semantic_predictions: SemanticPrediction[];
  review_reasons: string[];
  human_reviews: HumanReviewRecord[];
  policy_version: string;
  model_version: string;
  audit_timestamp: string;
  processing_time_ms: number | null;
}

export interface Utterance {
  speaker: string;
  text: string;
  timestamp: number;
  end_timestamp: number | null;
  utterance_id: string | null;
  speaker_id: string | null;
  asr_confidence: number | null;
  metadata: Record<string, unknown>;
}

export interface NormalizedUtterance extends Utterance {
  index: number;
  normalized_speaker: "agent" | "customer" | "system" | "unknown";
  normalized_text: string;
  raw_speaker: string;
  raw_text: string;
  is_malformed: boolean;
  anomaly_notes: string[];
}

export interface CallEvent {
  event_type: string;
  timestamp: number;
  event_id: string | null;
  source: string;
  verified: boolean | null;
  metadata: Record<string, unknown>;
}

export interface CallRecord {
  call_id: string;
  agent_id: string;
  customer_id: string | null;
  call_timestamp: string | null;
  policy_version: string;
  metadata: {
    channel: string;
    call_direction: string;
    language: string;
    region: string | null;
    queue: string | null;
    is_transfer: boolean;
    call_type: string;
    [key: string]: unknown;
  };
  utterances: Utterance[];
  events: CallEvent[];
  status: CallStatus;
  ingested_at: string;
  payload_hash: string | null;
  raw_payload: Record<string, unknown>;
}

export interface AuditSummaryItem {
  audit_id: string;
  call_id: string;
  agent_id: string | null;
  verdict: Verdict;
  original_machine_verdict: Verdict;
  policy_version: string;
  model_version: string;
  violation_count: number;
  event_issue_count: number;
  review_reasons: string[];
  human_review_count: number;
  utterance_count: number;
  duration_seconds: number;
  processing_time_ms: number | null;
  audit_timestamp: string;
  rule_ids: string[];
  categories: ComplianceCategory[];
  highest_severity: Severity | null;
  detection_methods: DetectionMethod[];
}

export interface AuditSummaryListResponse {
  items: AuditSummaryItem[];
  total: number;
  limit: number;
  offset: number;
  verdict_counts: Record<string, number>;
}

export interface ViolationExplorerItem {
  call_id: string;
  audit_id: string;
  agent_id: string | null;
  verdict: Verdict;
  policy_version: string;
  model_version: string;
  audit_timestamp: string;
  rule_id: string;
  rule_name: string | null;
  rule_description: string | null;
  invariant_id: string | null;
  category: ComplianceCategory;
  severity: Severity;
  detection_method: DetectionMethod;
  utterance_index: number | null;
  speaker: string | null;
  timestamp: number | null;
  evidence_text: string;
  confidence: number;
  explanation: string;
  ml_corroborated: boolean;
}

export interface ViolationExplorerResponse {
  items: ViolationExplorerItem[];
  total: number;
  limit: number;
  offset: number;
  severity_counts: Record<string, number>;
}

export interface CallAuditDetailResponse {
  call: CallRecord;
  normalized_utterances: NormalizedUtterance[];
  audit_result: AuditResult | null;
  rule_catalog: Record<string, RuleCatalogItem>;
}

export interface ReviewQueueItem {
  call_id: string;
  audit_id: string;
  agent_id: string | null;
  verdict: Verdict;
  original_machine_verdict: Verdict;
  policy_version: string;
  model_version: string;
  violation_count: number;
  review_reasons: string[];
  human_review_count: number;
  is_reviewed: boolean;
  latest_review: HumanReviewRecord | null;
  audit_timestamp: string;
}

export interface ReviewQueueResponse {
  items: ReviewQueueItem[];
  total: number;
  limit: number;
  offset: number;
  pending_count: number;
  reviewed_count: number;
}

export interface ReviewDetailResponse {
  call_id: string;
  audit_id: string;
  verdict: Verdict;
  original_machine_verdict: Verdict;
  policy_version: string;
  model_version: string;
  is_reviewed: boolean;
  latest_review: HumanReviewRecord | null;
  human_reviews: HumanReviewRecord[];
  audit_result: AuditResult;
  call: CallRecord | null;
}

export interface HumanReviewDecisionRequest {
  reviewer_id: string;
  decision: Verdict;
  comments: string;
  policy_version?: string;
}

export interface HealthResponse {
  status: string;
  application: string;
  version: string;
}

export interface DatabaseHealthResponse {
  storage_backend: string;
  database_connected: boolean | null;
  detail: string | null;
}

export interface RedisHealthResponse {
  job_store_backend: string;
  redis_connected: boolean | null;
  detail: string | null;
}

export interface CategoryDistributionItem {
  category: ComplianceCategory;
  count: number;
  percentage: number;
}

export interface RuleStatItem {
  rule_id: string;
  rule_name: string | null;
  severity: Severity;
  count: number;
}

export interface AgentStatItem {
  agent_id: string;
  total_calls: number;
  pass_count: number;
  fail_count: number;
  review_count: number;
  violation_count: number;
  fail_rate: number;
}

export interface DailyTrendItem {
  date: string;
  total_calls: number;
  pass_count: number;
  fail_count: number;
  review_count: number;
  violation_count: number;
}

export interface AnalyticsSummaryResponse {
  total_calls_ingested: number;
  total_calls_audited: number;
  total_violations: number;
  pass_rate: number;
  avg_processing_time_ms: number;
  pending_review_count: number;
  human_reviewed_count: number;
  verdict_distribution: Record<string, number>;
  detection_method_counts: Record<string, number>;
  category_distribution: CategoryDistributionItem[];
  top_violated_rules: RuleStatItem[];
  agent_stats: AgentStatItem[];
  daily_trends: DailyTrendItem[];
}
