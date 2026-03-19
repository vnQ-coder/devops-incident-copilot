"use client";

import * as React from "react";
import { Copy, Check, ChevronRight } from "lucide-react";
import type { AnalysisStatusResponse, FixItem, Severity } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

const SEVERITY_VARIANT: Record<string, "critical" | "high" | "medium" | "low"> = {
  critical: "critical",
  high: "high",
  medium: "medium",
  low: "low",
};

export interface ResultDashboardProps {
  result: AnalysisStatusResponse;
  onAnalyzeAnother?: () => void;
  className?: string;
}

export function ResultDashboard({ result, onAnalyzeAnother, className }: ResultDashboardProps) {
  const confidencePct = Math.round((result.confidence || 0) * 100);
  const severityVariant = SEVERITY_VARIANT[result.severity || "medium"] || "medium";
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const rawFixes = (Array.isArray(result.fixes) ? result.fixes : []) as any[];
  const fixes: FixItem[] = rawFixes.map((f) => ({
    title: String(f?.title || "Fix"),
    description: String(f?.description || ""),
    command: f?.command ? String(f.command) : null,
  }));

  return (
    <div className={cn("space-y-6", className)}>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <div className="space-y-1.5">
            <CardTitle>Analysis result</CardTitle>
            <CardDescription>
              {result.filename} · {(result.file_size / 1024).toFixed(1)} KB
              {result.completed_at && (
                <span className="ml-2">
                  · Completed {new Date(result.completed_at).toLocaleTimeString()}
                </span>
              )}
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant={severityVariant}>{result.severity || "medium"}</Badge>
            <span className="text-sm text-muted-foreground">{confidencePct}% confidence</span>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <h3 className="mb-1 text-sm font-medium text-muted-foreground">Summary</h3>
            <p className="text-sm leading-relaxed">{result.summary}</p>
          </div>

          {result.explanation_advanced && (
            <Collapsible defaultOpen={false}>
              <CollapsibleTrigger asChild>
                <Button variant="ghost" size="sm" className="group -ml-2 flex items-center gap-1">
                  <ChevronRight className="h-4 w-4 transition-transform group-data-[state=open]:rotate-90" />
                  Advanced explanation
                </Button>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="mt-2 rounded-md border bg-muted/30 p-4">
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">
                    {result.explanation_advanced}
                  </p>
                </div>
              </CollapsibleContent>
            </Collapsible>
          )}

          {result.root_cause && result.root_cause !== result.summary && (
            <div>
              <h3 className="mb-1 text-sm font-medium text-muted-foreground">Root cause</h3>
              <p className="text-sm leading-relaxed">{result.root_cause}</p>
            </div>
          )}
        </CardContent>
      </Card>

      {fixes.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Suggested fixes</CardTitle>
            <CardDescription>Apply these steps to resolve the issue</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {fixes.map((fix, i) => (
              <FixCard key={i} fix={fix} index={i + 1} />
            ))}
          </CardContent>
        </Card>
      )}

      {onAnalyzeAnother && (
        <Button variant="outline" onClick={onAnalyzeAnother} className="w-full sm:w-auto">
          Analyze another log
        </Button>
      )}
    </div>
  );
}

function FixCard({ fix, index }: { fix: FixItem; index: number }) {
  const [copied, setCopied] = React.useState(false);
  const copyCommand = () => {
    if (!fix.command) return;
    void navigator.clipboard.writeText(fix.command);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="rounded-lg border bg-card p-4 space-y-2">
      <div className="flex items-start justify-between gap-2">
        <h4 className="font-medium text-sm">
          {index}. {fix.title}
        </h4>
      </div>
      <p className="text-sm text-muted-foreground">{fix.description}</p>
      {fix.command && (
        <div className="flex items-center gap-2">
          <pre className="flex-1 overflow-x-auto rounded bg-muted px-3 py-2 text-xs font-mono">
            {fix.command}
          </pre>
          <Button
            variant="ghost"
            size="icon"
            className="shrink-0 h-8 w-8"
            onClick={copyCommand}
            title="Copy command"
          >
            {copied ? <Check className="h-4 w-4 text-green-600" /> : <Copy className="h-4 w-4" />}
          </Button>
        </div>
      )}
    </div>
  );
}
