"use client";

import * as React from "react";
import { getMttrStats, getIncidentTrends, getOverallHealth } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { MttrStats, IncidentTrends, OverallHealth } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const STATUS_COLOR: Record<string, string> = {
  healthy: "bg-green-500",
  degraded: "bg-yellow-500",
  critical: "bg-red-500",
};

export default function AnalyticsPage() {
  const [health, setHealth] = React.useState<OverallHealth | null>(null);
  const [mttr, setMttr] = React.useState<MttrStats | null>(null);
  const [trends, setTrends] = React.useState<IncidentTrends | null>(null);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    Promise.all([getOverallHealth(), getMttrStats(30), getIncidentTrends(7)]).then(
      ([h, m, t]) => {
        if (!isApiError(h)) setHealth(h);
        if (!isApiError(m)) setMttr(m);
        if (!isApiError(t)) setTrends(t);
        setLoading(false);
      }
    );
  }, []);

  if (loading) {
    return <p className="text-sm text-muted-foreground py-8 text-center">Loading analytics...</p>;
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Analytics & Insights</h1>

      {/* Overall Health */}
      {health && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card>
            <CardContent className="pt-4 text-center">
              <div className="flex items-center justify-center gap-2 mb-1">
                <span className={`h-3 w-3 rounded-full ${STATUS_COLOR[health.status]}`} />
                <span className="text-lg font-bold capitalize">{health.status}</span>
              </div>
              <p className="text-xs text-muted-foreground">System Status</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4 text-center">
              <p className="text-3xl font-bold">{health.uptime_pct.toFixed(0)}%</p>
              <p className="text-xs text-muted-foreground">Uptime (24h)</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4 text-center">
              <p className="text-3xl font-bold">{health.mttr_minutes ? `${health.mttr_minutes}m` : "—"}</p>
              <p className="text-xs text-muted-foreground">Avg MTTR (7d)</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4 text-center">
              <p className="text-3xl font-bold">{health.alerts_sent_24h}</p>
              <p className="text-xs text-muted-foreground">Alerts Sent (24h)</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* MTTR by Severity */}
      {mttr && (
        <Card>
          <CardHeader>
            <CardTitle>Mean Time To Resolve</CardTitle>
            <CardDescription>
              {mttr.total_resolved} of {mttr.total_incidents} incidents resolved (last 30 days)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {(["critical", "high", "medium", "low"] as const).map((sev) => (
                <div key={sev} className="text-center p-3 rounded-lg border">
                  <Badge variant={sev} className="mb-2">{sev}</Badge>
                  <p className="text-2xl font-bold">
                    {mttr.mttr_by_severity[sev] ? `${mttr.mttr_by_severity[sev]}m` : "—"}
                  </p>
                </div>
              ))}
            </div>

            {/* MTTR Trend */}
            {mttr.mttr_trend.length > 0 && (
              <div className="mt-6">
                <h4 className="text-sm font-medium mb-3">Weekly MTTR Trend</h4>
                <div className="flex items-end gap-1 h-32">
                  {mttr.mttr_trend.map((point, i) => {
                    const maxMttr = Math.max(...mttr.mttr_trend.map((p) => p.mttr_minutes || 0), 1);
                    const height = point.mttr_minutes ? (point.mttr_minutes / maxMttr) * 100 : 0;
                    return (
                      <div key={i} className="flex-1 flex flex-col items-center gap-1">
                        <div
                          className="w-full bg-blue-500 rounded-t"
                          style={{ height: `${Math.max(height, 2)}%` }}
                          title={`${point.period}: ${point.mttr_minutes ? `${point.mttr_minutes}m` : "N/A"}`}
                        />
                        <span className="text-[9px] text-muted-foreground truncate w-full text-center">
                          {point.period.slice(5)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Incident Trends */}
      {trends && (
        <div className="grid md:grid-cols-2 gap-4">
          {/* Daily chart */}
          <Card>
            <CardHeader>
              <CardTitle>Daily Incidents (7 days)</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex items-end gap-1 h-40">
                {trends.daily_counts.map((day, i) => {
                  const maxCount = Math.max(...trends.daily_counts.map((d) => d.total), 1);
                  const totalH = (day.total / maxCount) * 100;
                  const critH = (day.critical / maxCount) * 100;
                  return (
                    <div key={i} className="flex-1 flex flex-col items-center gap-1">
                      <div className="w-full relative" style={{ height: `${Math.max(totalH, 2)}%` }}>
                        <div className="absolute bottom-0 w-full bg-red-500 rounded-t" style={{ height: `${critH}%` }} />
                        <div className="absolute bottom-0 w-full bg-blue-400 rounded-t opacity-50" style={{ height: "100%" }} />
                      </div>
                      <span className="text-[9px] text-muted-foreground">{day.date.slice(5)}</span>
                      <span className="text-[9px] font-medium">{day.total}</span>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>

          {/* Top Services */}
          <Card>
            <CardHeader>
              <CardTitle>Top Services by Incidents</CardTitle>
            </CardHeader>
            <CardContent>
              {trends.top_services.length === 0 ? (
                <p className="text-sm text-muted-foreground text-center py-4">No data yet</p>
              ) : (
                <div className="space-y-2">
                  {trends.top_services.slice(0, 5).map((s) => {
                    const maxCount = trends.top_services[0]?.count || 1;
                    return (
                      <div key={s.service} className="space-y-1">
                        <div className="flex justify-between text-sm">
                          <span className="font-medium truncate">{s.service || "(unknown)"}</span>
                          <span className="text-muted-foreground">{s.count}</span>
                        </div>
                        <div className="h-2 bg-muted rounded-full overflow-hidden">
                          <div
                            className="h-full bg-blue-500 rounded-full"
                            style={{ width: `${(s.count / maxCount) * 100}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Top Detectors */}
          <Card>
            <CardHeader>
              <CardTitle>Detection Methods</CardTitle>
            </CardHeader>
            <CardContent>
              {trends.top_detectors.length === 0 ? (
                <p className="text-sm text-muted-foreground text-center py-4">No data yet</p>
              ) : (
                <div className="space-y-2">
                  {trends.top_detectors.map((d) => (
                    <div key={d.detector_type} className="flex justify-between p-2 rounded border text-sm">
                      <span className="font-medium">{d.detector_type.replace(/_/g, " ")}</span>
                      <Badge variant="medium">{d.count}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* By Connector */}
          <Card>
            <CardHeader>
              <CardTitle>Incidents by Connector</CardTitle>
            </CardHeader>
            <CardContent>
              {trends.by_connector.length === 0 ? (
                <p className="text-sm text-muted-foreground text-center py-4">No data yet</p>
              ) : (
                <div className="space-y-2">
                  {trends.by_connector.map((c) => (
                    <div key={c.connector_name} className="flex justify-between p-2 rounded border text-sm">
                      <span className="font-medium">{c.connector_name}</span>
                      <Badge variant="medium">{c.count}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
