"use client";

import * as React from "react";
import { listEvents, resolveEvent, getAnalysisStatus } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { AnomalyEventResponse, AnalysisStatusResponse } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ResultDashboard } from "@/components/result-dashboard";

function severityFromScore(score: number): string {
  if (score >= 0.8) return "critical";
  if (score >= 0.5) return "high";
  if (score >= 0.3) return "medium";
  return "low";
}

const SEVERITY_VARIANT: Record<string, "critical" | "high" | "medium" | "low"> = {
  critical: "critical", high: "high", medium: "medium", low: "low",
};

export default function IncidentsPage() {
  const [events, setEvents] = React.useState<AnomalyEventResponse[]>([]);
  const [total, setTotal] = React.useState(0);
  const [page, setPage] = React.useState(1);
  const [filter, setFilter] = React.useState<string | undefined>();
  const [loading, setLoading] = React.useState(true);
  const [selectedAnalysis, setSelectedAnalysis] = React.useState<AnalysisStatusResponse | null>(null);

  const load = React.useCallback(async (p: number, status?: string) => {
    setLoading(true);
    const res = await listEvents(p, status);
    if (!isApiError(res)) {
      setEvents(res.items);
      setTotal(res.total);
      setPage(res.page);
    }
    setLoading(false);
  }, []);

  React.useEffect(() => { load(1, filter); }, [load, filter]);

  const handleResolve = async (id: string) => {
    await resolveEvent(id);
    load(page, filter);
  };

  const viewAnalysis = async (id: string) => {
    const res = await getAnalysisStatus(id);
    if (!isApiError(res)) setSelectedAnalysis(res);
  };

  if (selectedAnalysis) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" onClick={() => setSelectedAnalysis(null)}>Back to incidents</Button>
        <ResultDashboard result={selectedAnalysis} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-lg font-semibold">Incident Timeline ({total})</h2>
        <div className="flex gap-2">
          {["all", "new", "analyzing", "alerted", "resolved"].map((s) => (
            <Button
              key={s}
              variant={filter === (s === "all" ? undefined : s) ? "default" : "outline"}
              size="sm"
              onClick={() => setFilter(s === "all" ? undefined : s)}
            >
              {s}
            </Button>
          ))}
        </div>
      </div>

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading...</p>
      ) : events.length === 0 ? (
        <Card>
          <CardContent className="py-8 text-center">
            <p className="text-muted-foreground">No incidents found.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2">
          {events.map((event) => {
            const severity = severityFromScore(event.severity_score);
            return (
              <Card key={event.id} className="hover:bg-muted/50 transition-colors">
                <CardContent className="py-3 flex items-center justify-between">
                  <div
                    className="flex-1 cursor-pointer space-y-0.5"
                    onClick={() => event.analysis_id && viewAnalysis(event.analysis_id)}
                  >
                    <div className="flex items-center gap-2">
                      <Badge variant={SEVERITY_VARIANT[severity]}>{severity}</Badge>
                      <span className="text-sm font-medium">{event.description.slice(0, 120)}</span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {event.service_name} · {event.detector_type.replace(/_/g, " ")} ·
                      {event.metric_name} ({event.current_value.toFixed(1)} vs baseline {event.baseline_value.toFixed(1)}) ·
                      {new Date(event.created_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 ml-4">
                    <Badge variant={event.status === "resolved" ? "low" : "medium"}>{event.status}</Badge>
                    {event.status !== "resolved" && (
                      <Button variant="outline" size="sm" onClick={() => handleResolve(event.id)}>
                        Resolve
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {total > 50 && (
        <div className="flex gap-2 justify-center">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => load(page - 1, filter)}>Previous</Button>
          <span className="text-sm text-muted-foreground py-2">Page {page}</span>
          <Button variant="outline" size="sm" disabled={page * 50 >= total} onClick={() => load(page + 1, filter)}>Next</Button>
        </div>
      )}
    </div>
  );
}
