"use client";

import * as React from "react";
import Link from "next/link";
import { getIncidentSummary, listEvents, subscribeToIncidents, getAnalysisStatus, getOverallHealth } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { IncidentSummary, AnomalyEventResponse, AnalysisStatusResponse, OverallHealth } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ResultDashboard } from "@/components/result-dashboard";

const SEVERITY_VARIANT: Record<string, "critical" | "high" | "medium" | "low"> = {
  critical: "critical", high: "high", medium: "medium", low: "low",
};

const STATUS_COLORS: Record<string, string> = {
  healthy: "bg-green-500",
  degraded: "bg-yellow-500",
  critical: "bg-red-500",
};

function severityFromScore(score: number): string {
  if (score >= 0.8) return "critical";
  if (score >= 0.5) return "high";
  if (score >= 0.3) return "medium";
  return "low";
}

export default function DashboardPage() {
  const [summary, setSummary] = React.useState<IncidentSummary | null>(null);
  const [health, setHealth] = React.useState<OverallHealth | null>(null);
  const [events, setEvents] = React.useState<AnomalyEventResponse[]>([]);
  const [selectedAnalysis, setSelectedAnalysis] = React.useState<AnalysisStatusResponse | null>(null);
  const [loading, setLoading] = React.useState(true);

  const loadData = React.useCallback(async () => {
    const [sumRes, evtRes, hlthRes] = await Promise.all([
      getIncidentSummary(),
      listEvents(1),
      getOverallHealth(),
    ]);
    if (!isApiError(sumRes)) setSummary(sumRes);
    if (!isApiError(evtRes)) setEvents(evtRes.items);
    if (!isApiError(hlthRes)) setHealth(hlthRes);
    setLoading(false);
  }, []);

  React.useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 15_000);
    return () => clearInterval(interval);
  }, [loadData]);

  // SSE live feed
  React.useEffect(() => {
    const cleanup = subscribeToIncidents(() => {
      loadData();
    });
    return cleanup;
  }, [loadData]);

  const viewAnalysis = async (analysisId: string) => {
    const res = await getAnalysisStatus(analysisId);
    if (!isApiError(res)) setSelectedAnalysis(res);
  };

  if (selectedAnalysis) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" onClick={() => setSelectedAnalysis(null)}>
          ← Back to dashboard
        </Button>
        <ResultDashboard result={selectedAnalysis} />
      </div>
    );
  }

  if (loading) {
    return <p className="text-sm text-muted-foreground py-8 text-center">Loading dashboard...</p>;
  }

  return (
    <div className="space-y-6">
      {/* Health + Summary */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <Card>
          <CardContent className="pt-4 text-center">
            <div className="flex items-center justify-center gap-2 mb-1">
              <span className={`h-3 w-3 rounded-full ${STATUS_COLORS[health?.status || "healthy"]}`} />
              <span className="text-lg font-bold capitalize">{health?.status || "unknown"}</span>
            </div>
            <p className="text-xs text-muted-foreground">System Health</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4 text-center">
            <p className="text-3xl font-bold">{summary?.total_events_24h ?? 0}</p>
            <p className="text-xs text-muted-foreground">Events (24h)</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4 text-center">
            <p className="text-3xl font-bold text-red-600">{summary?.critical_count ?? 0}</p>
            <p className="text-xs text-muted-foreground">Critical</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4 text-center">
            <p className="text-3xl font-bold">{summary?.active_connectors ?? 0}</p>
            <p className="text-xs text-muted-foreground">Connectors</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4 text-center">
            <p className="text-3xl font-bold">{health?.mttr_minutes ? `${health.mttr_minutes}m` : "—"}</p>
            <p className="text-xs text-muted-foreground">Avg MTTR</p>
          </CardContent>
        </Card>
      </div>

      {/* Status indicator */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <span className="relative flex h-3 w-3">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-3 w-3 bg-green-500"></span>
            </span>
            Monitoring Active
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            {summary?.active_connectors
              ? `Watching ${summary.active_connectors} connector(s) across ${summary.services_monitored} service(s). Anomalies are detected automatically and correlated across systems.`
              : "No connectors configured. Go to Connectors to add CloudWatch, Datadog, or Prometheus."}
          </p>
          <div className="flex gap-2 mt-3">
            <Link href="/connectors">
              <Button variant="outline" size="sm">Manage Connectors</Button>
            </Link>
            <Link href="/analytics">
              <Button variant="outline" size="sm">View Analytics</Button>
            </Link>
            <Link href="/services">
              <Button variant="outline" size="sm">Service Map</Button>
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* Live event feed */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Recent Anomalies</CardTitle>
          <Link href="/incidents">
            <Button variant="ghost" size="sm">View all →</Button>
          </Link>
        </CardHeader>
        <CardContent>
          {events.length === 0 ? (
            <p className="text-sm text-muted-foreground py-4 text-center">
              No anomalies detected yet. The watchdog is monitoring your systems.
            </p>
          ) : (
            <div className="space-y-2">
              {events.slice(0, 10).map((event) => {
                const severity = severityFromScore(event.severity_score);
                return (
                  <div
                    key={event.id}
                    className="flex items-center justify-between p-3 rounded-lg border hover:bg-muted/50 cursor-pointer transition-colors"
                    onClick={() => event.analysis_id && viewAnalysis(event.analysis_id)}
                  >
                    <div className="space-y-0.5 flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <Badge variant={SEVERITY_VARIANT[severity]}>{severity}</Badge>
                        <span className="text-sm font-medium truncate">{event.description}</span>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {event.service_name} · {event.detector_type.replace(/_/g, " ")} · {new Date(event.created_at).toLocaleTimeString()}
                      </p>
                    </div>
                    <Badge
                      variant={event.status === "resolved" ? "low" : event.status === "alerted" ? "high" : "medium"}
                    >
                      {event.status}
                    </Badge>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
