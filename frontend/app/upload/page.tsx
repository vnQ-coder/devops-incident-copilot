"use client";

import * as React from "react";
import { submitAnalysis, getAnalysisStatus, subscribeToAnalysis } from "@/lib/api";
import { isApiError, isJobCreated } from "@/lib/types";
import type { AnalysisStatusResponse } from "@/lib/types";
import { UploadZone } from "@/components/upload";
import { Loading } from "@/components/loading";
import { ErrorState } from "@/components/error-state";
import { ResultDashboard } from "@/components/result-dashboard";

const POLL_INTERVAL_MS = 2000;

export default function UploadPage() {
  const [status, setStatus] = React.useState<"idle" | "loading" | "success" | "error">("idle");
  const [result, setResult] = React.useState<AnalysisStatusResponse | null>(null);
  const [errorMessage, setErrorMessage] = React.useState("");
  const [currentStep, setCurrentStep] = React.useState<string | null>(null);
  const cleanupRef = React.useRef<(() => void) | null>(null);
  const settledRef = React.useRef(false);
  const pollTimerRef = React.useRef<number | null>(null);

  React.useEffect(() => () => { if (cleanupRef.current) cleanupRef.current(); }, []);

  const pollForResult = React.useCallback(async (id: string) => {
    // Celery task_time_limit is ~300s; give the UI the same headroom.
    const maxPolls = 150; // 150 * 2000ms ~= 300s
    for (let i = 0; i < maxPolls; i++) {
      if (settledRef.current) return;
      await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
      const res = await getAnalysisStatus(id);
      if (isApiError(res)) continue;
      setCurrentStep(res.current_step);
      if (res.status === "completed") {
        settledRef.current = true;
        if (pollTimerRef.current) window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
        setResult(res);
        setStatus("success");
        return;
      }
      if (res.status === "failed") {
        settledRef.current = true;
        if (pollTimerRef.current) window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
        setErrorMessage(res.error_message || "Failed");
        setStatus("error");
        return;
      }
    }
    if (!settledRef.current) {
      settledRef.current = true;
      setErrorMessage("Timed out");
      setStatus("error");
    }
  }, []);

  const handleFileSelect = React.useCallback(async (file: File) => {
    setStatus("loading"); setErrorMessage(""); setResult(null); setCurrentStep(null);
    settledRef.current = false;
    if (pollTimerRef.current) window.clearTimeout(pollTimerRef.current);
    pollTimerRef.current = null;
    try {
      const response = await submitAnalysis(file);
      if (isApiError(response)) { setErrorMessage(response.message); setStatus("error"); return; }
      if (!isJobCreated(response)) { setErrorMessage("Unexpected response"); setStatus("error"); return; }

      const cleanup = subscribeToAnalysis(
        response.id,
        (step) => setCurrentStep(step),
        async () => {
          if (settledRef.current) return;
          settledRef.current = true;
          if (pollTimerRef.current) window.clearTimeout(pollTimerRef.current);
          pollTimerRef.current = null;
          const full = await getAnalysisStatus(response.id);
          if (!isApiError(full)) { setResult(full); setStatus("success"); }
        },
        () => {
          // If SSE fails, fallback immediately.
          pollForResult(response.id);
        }
      );
      cleanupRef.current = cleanup;

      // Fallback: even if SSE never delivers "completed" (race/missed message),
      // ensure the UI eventually polls and shows a result.
      pollTimerRef.current = window.setTimeout(() => {
        if (!settledRef.current) pollForResult(response.id);
      }, 15_000);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Request failed");
      setStatus("error");
    }
  }, [pollForResult]);

  const handleReset = React.useCallback(() => {
    if (cleanupRef.current) { cleanupRef.current(); cleanupRef.current = null; }
    if (pollTimerRef.current) window.clearTimeout(pollTimerRef.current);
    pollTimerRef.current = null;
    settledRef.current = false;
    setStatus("idle"); setResult(null); setErrorMessage(""); setCurrentStep(null);
  }, []);

  return (
    <div className="space-y-8">
      <p className="text-sm text-muted-foreground">
        Manual log upload — for ad-hoc analysis. For automated monitoring, use Connectors.
      </p>
      {status === "idle" && <UploadZone onFileSelect={handleFileSelect} disabled={false} />}
      {status === "loading" && <Loading message={currentStep ? `Step: ${currentStep.replace(/_/g, " ")}` : "Analyzing..."} longWaitMessage="AI is analyzing your logs..." />}
      {status === "error" && <ErrorState title="Analysis failed" message={errorMessage} onRetry={handleReset} />}
      {status === "success" && result && <ResultDashboard result={result} onAnalyzeAnother={handleReset} />}
    </div>
  );
}
