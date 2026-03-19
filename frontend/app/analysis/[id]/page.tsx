"use client";

import * as React from "react";
import { useParams, useRouter } from "next/navigation";
import type { AnalysisStatusResponse as AnalysisResponse } from "@/lib/types";
import { ResultDashboard } from "@/components/result-dashboard";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/error-state";

const RESULT_STORAGE_KEY = "devops-copilot-result";

function getStoredResult(id: string): AnalysisResponse | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(RESULT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AnalysisResponse;
    return parsed.id === id ? parsed : null;
  } catch {
    return null;
  }
}

export default function AnalysisIdPage() {
  const params = useParams();
  const router = useRouter();
  const id = typeof params.id === "string" ? params.id : "";
  const [result, setResult] = React.useState<AnalysisResponse | null>(null);
  const [checked, setChecked] = React.useState(false);

  React.useEffect(() => {
    const stored = getStoredResult(id);
    setResult(stored);
    setChecked(true);
  }, [id]);

  const handleAnalyzeAnother = () => router.push("/");

  if (!checked) {
    return (
      <div className="flex items-center justify-center py-12">
        <p className="text-sm text-muted-foreground">Loading…</p>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Result not found"
          message="This analysis may have expired or the link is invalid. Run a new analysis from the home page."
          onRetry={handleAnalyzeAnother}
        />
        <Button variant="outline" onClick={handleAnalyzeAnother}>
          Back to upload
        </Button>
      </div>
    );
  }

  return (
    <ResultDashboard result={result} onAnalyzeAnother={handleAnalyzeAnother} />
  );
}
