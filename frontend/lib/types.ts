/** API types for DevOps Incident Copilot Watchdog */

export type Severity = "critical" | "high" | "medium" | "low";
export type AnalysisStatus = "pending" | "running" | "completed" | "failed";

// --- Analysis ---
export interface FixItem {
  title: string;
  description: string;
  command: string | null;
}

export interface AnalysisStatusResponse {
  id: string;
  status: AnalysisStatus;
  current_step: string | null;
  severity: string | null;
  confidence: number | null;
  summary: string | null;
  explanation_advanced: string | null;
  root_cause: string | null;
  fixes: FixItem[] | null;
  error_message: string | null;
  filename: string;
  file_size: number;
  created_at: string;
  completed_at: string | null;
}

export interface JobCreatedResponse {
  id: string;
  status: string;
  message: string;
}

// --- Connectors ---
export interface ConnectorResponse {
  id: string;
  connector_type: string;
  name: string;
  poll_interval_seconds: number;
  is_active: boolean;
  enabled_metrics: string[] | null;
  thresholds: Record<string, unknown> | null;
  config_masked: Record<string, unknown> | null;
  last_poll_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface ConnectorType {
  type: string;
  name: string;
}

// --- Incidents ---
export interface AnomalyEventResponse {
  id: string;
  connector_id: string;
  connector_type?: string;
  connector_name?: string;
  detector_type: string;
  metric_name: string;
  service_name: string;
  current_value: number;
  baseline_value: number;
  severity_score: number;
  description: string;
  status: string;
  analysis_id: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface IncidentSummary {
  total_events_24h: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  active_connectors: number;
  services_monitored: number;
}

export interface EventListResponse {
  items: AnomalyEventResponse[];
  total: number;
  page: number;
}

// --- Notifications ---
export interface NotificationChannelResponse {
  id: string;
  channel_type: string;
  name: string;
  severity_filter: string[] | null;
  is_active: boolean;
  created_at: string;
}

// --- Auth ---
export interface TokenResponse {
  access_token: string;
  token_type: string;
  user_id: string;
  org_id: string;
}

export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  role: string;
  org_id: string;
  org_name: string;
}

// --- History ---
export interface AnalysisListItem {
  id: string;
  status: AnalysisStatus;
  severity: string | null;
  filename: string;
  file_size: number;
  summary: string | null;
  created_at: string;
}

export interface AnalysisListResponse {
  items: AnalysisListItem[];
  total: number;
  page: number;
}

// --- Analytics ---
export interface MttrStats {
  overall_mttr_minutes: number | null;
  mttr_by_severity: Record<string, number | null>;
  mttr_trend: Array<{ period: string; mttr_minutes: number | null }>;
  total_incidents: number;
  total_resolved: number;
}

export interface IncidentTrends {
  daily_counts: Array<{
    date: string;
    total: number;
    critical: number;
    high: number;
    medium: number;
    low: number;
  }>;
  top_services: Array<{ service: string; count: number }>;
  top_detectors: Array<{ detector_type: string; count: number }>;
  by_connector: Array<{ connector_name: string; count: number }>;
}

export interface OverallHealth {
  status: "healthy" | "degraded" | "critical";
  uptime_pct: number;
  total_events_24h: number;
  critical_events_24h: number;
  active_connectors: number;
  avg_detection_to_alert_seconds: number | null;
  mttr_minutes: number | null;
  alerts_sent_24h: number;
}

// --- Service Map ---
export interface ServiceMapNode {
  id: string;
  service_name: string;
  depends_on: string[];
  team: string | null;
  slack_channel: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface ServiceGraphResponse {
  nodes: ServiceMapNode[];
  edges: Array<{ from: string; to: string }>;
}

export interface ImpactAnalysis {
  service: string;
  directly_affected: string[];
  transitively_affected: string[];
  total_impact: number;
}

// --- Errors ---
export interface ApiError {
  error: true;
  code: "VALIDATION_ERROR" | "RATE_LIMIT" | "ANALYSIS_FAILED" | "INTERNAL";
  message: string;
}

export function isApiError(r: unknown): r is ApiError {
  return typeof r === "object" && r !== null && "error" in r && (r as ApiError).error === true;
}

export function isJobCreated(r: unknown): r is JobCreatedResponse {
  return typeof r === "object" && r !== null && "id" in r && "status" in r && "message" in r;
}
