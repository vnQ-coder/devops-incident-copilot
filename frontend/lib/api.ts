import type {
  AnalysisListResponse,
  AnalysisStatusResponse,
  ApiError,
  ConnectorResponse,
  ConnectorType,
  EventListResponse,
  ImpactAnalysis,
  IncidentSummary,
  IncidentTrends,
  JobCreatedResponse,
  MttrStats,
  NotificationChannelResponse,
  OverallHealth,
  ServiceGraphResponse,
  TokenResponse,
} from "./types";

const getBaseUrl = () =>
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function getAuthHeaders(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = localStorage.getItem("copilot_token");
  if (token) return { Authorization: `Bearer ${token}` };
  return {};
}

async function apiGet<T>(path: string): Promise<T | ApiError> {
  try {
    const res = await fetch(`${getBaseUrl()}${path}`, {
      headers: { Accept: "application/json", ...getAuthHeaders() },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return { error: true, code: "INTERNAL", message: data?.detail || data?.message || "Request failed" } as ApiError;
    return data as T;
  } catch (e) {
    return { error: true, code: "INTERNAL", message: String(e) } as ApiError;
  }
}

async function apiPost<T>(path: string, body: unknown): Promise<T | ApiError> {
  try {
    const res = await fetch(`${getBaseUrl()}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json", ...getAuthHeaders() },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return { error: true, code: "INTERNAL", message: data?.detail || data?.message || "Request failed" } as ApiError;
    return data as T;
  } catch (e) {
    return { error: true, code: "INTERNAL", message: String(e) } as ApiError;
  }
}

async function apiPut<T>(path: string, body: unknown): Promise<T | ApiError> {
  try {
    const res = await fetch(`${getBaseUrl()}${path}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Accept: "application/json", ...getAuthHeaders() },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return { error: true, code: "INTERNAL", message: data?.detail || data?.message || "Request failed" } as ApiError;
    return data as T;
  } catch (e) {
    return { error: true, code: "INTERNAL", message: String(e) } as ApiError;
  }
}

async function apiDelete(path: string): Promise<void | ApiError> {
  try {
    const res = await fetch(`${getBaseUrl()}${path}`, {
      method: "DELETE",
      headers: getAuthHeaders(),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      return { error: true, code: "INTERNAL", message: data?.detail || "Delete failed" } as ApiError;
    }
  } catch (e) {
    return { error: true, code: "INTERNAL", message: String(e) } as ApiError;
  }
}

// --- Auth ---
export async function register(email: string, password: string, fullName: string, orgName: string) {
  const res = await apiPost<TokenResponse>("/api/auth/register", { email, password, full_name: fullName, org_name: orgName });
  if (!("error" in res)) {
    localStorage.setItem("copilot_token", res.access_token);
    localStorage.setItem("copilot_user_id", res.user_id);
  }
  return res;
}

export async function login(email: string, password: string) {
  const res = await apiPost<TokenResponse>("/api/auth/login", { email, password });
  if (!("error" in res)) {
    localStorage.setItem("copilot_token", res.access_token);
    localStorage.setItem("copilot_user_id", res.user_id);
  }
  return res;
}

export function logout() {
  localStorage.removeItem("copilot_token");
  localStorage.removeItem("copilot_user_id");
}

export function isLoggedIn(): boolean {
  if (typeof window === "undefined") return false;
  return !!localStorage.getItem("copilot_token");
}

// --- Analysis ---
export async function submitAnalysis(file: File) {
  const formData = new FormData();
  formData.set("file", file);
  const controller = new AbortController();
  // POST /api/analyze is expected to return a JobCreatedResponse quickly (202),
  // but keep a generous timeout to avoid false client aborts during slow setups.
  const timeoutId = setTimeout(() => controller.abort(), 120_000);
  try {
    const res = await fetch(`${getBaseUrl()}/api/analyze`, {
      method: "POST", body: formData,
      headers: { Accept: "application/json", ...getAuthHeaders() },
      signal: controller.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return { error: true, code: data?.code || "INTERNAL", message: data?.message || "Failed" } as ApiError;
    return data as JobCreatedResponse;
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") {
      return { error: true, code: "INTERNAL", message: "Request timed out while starting analysis." } as ApiError;
    }
    throw e;
  } finally {
    clearTimeout(timeoutId);
  }
}

export const getAnalysisStatus = (id: string) => apiGet<AnalysisStatusResponse>(`/api/analysis/${id}`);

export function subscribeToAnalysis(id: string, onStep: (s: string) => void, onComplete: () => void, onError: (e: string) => void) {
  const es = new EventSource(`${getBaseUrl()}/api/analysis/${id}/stream`);
  es.addEventListener("step", (e) => {
    if (e.data === "completed") { onComplete(); es.close(); }
    else if (e.data === "failed") { onError("Analysis failed"); es.close(); }
    else onStep(e.data);
  });
  es.addEventListener("status", (e) => {
    if (e.data === "completed") { onComplete(); es.close(); }
    else if (e.data === "failed") { onError("Analysis failed"); es.close(); }
  });
  es.onerror = () => { es.close(); onError("Connection lost"); };
  return () => es.close();
}

// --- Connectors ---
export const getConnectorTypes = () => apiGet<ConnectorType[]>("/api/connectors/types");
export const listConnectors = () => apiGet<ConnectorResponse[]>("/api/connectors");
export const createConnector = (body: unknown) => apiPost<ConnectorResponse>("/api/connectors", body);
export const deleteConnector = (id: string) => apiDelete(`/api/connectors/${id}`);
export const testConnector = (id: string) => apiPost<{ is_healthy: boolean; message: string }>(`/api/connectors/${id}/test`, {});

// --- Incidents ---
export const getIncidentSummary = () => apiGet<IncidentSummary>("/api/incidents/summary");
export const listEvents = (page = 1, status?: string) =>
  apiGet<EventListResponse>(`/api/incidents/events?page=${page}${status ? `&status=${status}` : ""}`);
export const resolveEvent = (id: string) => apiPost<{ status: string }>(`/api/incidents/events/${id}/resolve`, {});

export function subscribeToIncidents(onEvent: (data: string) => void) {
  const es = new EventSource(`${getBaseUrl()}/api/incidents/stream`);
  es.addEventListener("incident", (e) => onEvent(e.data));
  es.onerror = () => { es.close(); };
  return () => es.close();
}

// --- Notifications ---
export const listNotificationChannels = () => apiGet<NotificationChannelResponse[]>("/api/notifications");
export const createNotificationChannel = (body: unknown) => apiPost<NotificationChannelResponse>("/api/notifications", body);
export const deleteNotificationChannel = (id: string) => apiDelete(`/api/notifications/${id}`);
export const testNotificationChannel = (id: string) => apiPost<{ success: boolean; message: string }>(`/api/notifications/${id}/test`, {});

// --- History ---
export const listAnalyses = (page = 1) =>
  apiGet<AnalysisListResponse>(`/api/analyses?page=${page}&page_size=20`);

// --- Analytics ---
export const getMttrStats = (days = 30) => apiGet<MttrStats>(`/api/analytics/mttr?days=${days}`);
export const getIncidentTrends = (days = 7) => apiGet<IncidentTrends>(`/api/analytics/trends?days=${days}`);
export const getOverallHealth = () => apiGet<OverallHealth>("/api/analytics/health");

// --- Service Map ---
export const getServiceGraph = () => apiGet<ServiceGraphResponse>("/api/service-map");
export const createService = (body: unknown) => apiPost<unknown>("/api/service-map", body);
export const updateService = (name: string, body: unknown) => apiPut<unknown>(`/api/service-map/${name}`, body);
export const deleteService = (name: string) => apiDelete(`/api/service-map/${name}`);
export const getImpactAnalysis = (name: string) => apiGet<ImpactAnalysis>(`/api/service-map/impact/${name}`);

// --- Health ---
export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${getBaseUrl()}/health`, { cache: "no-store" });
    return res.ok;
  } catch {
    return false;
  }
}
