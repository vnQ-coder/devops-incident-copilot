"use client";

import * as React from "react";
import Link from "next/link";
import { listAnalyses, getAnalysisStatus } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { AnalysisListItem, AnalysisStatusResponse } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ResultDashboard } from "@/components/result-dashboard";

const SEVERITY_VARIANT: Record<string, "critical" | "high" | "medium" | "low"> = {
  critical: "critical",
  high: "high",
  medium: "medium",
  low: "low",
};

export default function HistoryPage() {
  const [items, setItems] = React.useState<AnalysisListItem[]>([]);
  const [total, setTotal] = React.useState(0);
  const [page, setPage] = React.useState(1);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState("");
  const [selected, setSelected] = React.useState<AnalysisStatusResponse | null>(null);

  const loadPage = React.useCallback(async (p: number) => {
    setLoading(true);
    setError("");
    const res = await listAnalyses(p);
    if (isApiError(res)) {
      setError(res.message);
    } else {
      setItems(res.items);
      setTotal(res.total);
      setPage(res.page);
    }
    setLoading(false);
  }, []);

  React.useEffect(() => {
    loadPage(1);
  }, [loadPage]);

  const viewAnalysis = async (id: string) => {
    const res = await getAnalysisStatus(id);
    if (!isApiError(res)) {
      setSelected(res);
    }
  };

  if (selected) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" onClick={() => setSelected(null)}>
          Back to history
        </Button>
        <ResultDashboard result={selected} />
      </div>
    );
  }

  if (loading) {
    return <p className="text-sm text-muted-foreground">Loading history...</p>;
  }

  if (error) {
    return (
      <Card>
        <CardContent className="py-6">
          <p className="text-sm text-destructive">{error}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            You need to be logged in to view analysis history.
          </p>
        </CardContent>
      </Card>
    );
  }

  if (items.length === 0) {
    return (
      <Card>
        <CardContent className="py-6 text-center">
          <p className="text-sm text-muted-foreground">No analyses yet.</p>
          <Link href="/" className="mt-2 inline-block text-sm text-primary hover:underline">
            Upload your first log
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Analysis History ({total} total)</h2>

      <div className="space-y-2">
        {items.map((item) => (
          <Card
            key={item.id}
            className="cursor-pointer hover:bg-muted/50 transition-colors"
            onClick={() => viewAnalysis(item.id)}
          >
            <CardContent className="py-3 flex items-center justify-between">
              <div className="space-y-0.5">
                <p className="text-sm font-medium">{item.filename}</p>
                <p className="text-xs text-muted-foreground">
                  {new Date(item.created_at).toLocaleString()}
                  {" · "}
                  {(item.file_size / 1024).toFixed(1)} KB
                  {item.summary && ` · ${item.summary.slice(0, 80)}...`}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {item.severity && (
                  <Badge variant={SEVERITY_VARIANT[item.severity] || "medium"}>
                    {item.severity}
                  </Badge>
                )}
                <Badge
                  variant={
                    item.status === "completed"
                      ? "low"
                      : item.status === "failed"
                        ? "critical"
                        : "medium"
                  }
                >
                  {item.status}
                </Badge>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {total > 20 && (
        <div className="flex gap-2 justify-center">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => loadPage(page - 1)}
          >
            Previous
          </Button>
          <span className="text-sm text-muted-foreground py-2">Page {page}</span>
          <Button
            variant="outline"
            size="sm"
            disabled={page * 20 >= total}
            onClick={() => loadPage(page + 1)}
          >
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
