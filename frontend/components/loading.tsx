"use client";

import { Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export interface LoadingProps {
  message?: string;
  /** Shown after a delay to indicate the request is still in progress (e.g. "Still analyzing…") */
  longWaitMessage?: string;
  className?: string;
}

export function Loading({
  message = "Analyzing log…",
  longWaitMessage,
  className,
}: LoadingProps) {
  return (
    <Card className={cn("overflow-hidden", className)}>
      <CardHeader className="pb-2">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <Loader2 className="h-5 w-5 animate-spin text-primary" />
            <span className="font-medium">{message}</span>
          </div>
          {longWaitMessage && (
            <p className="text-muted-foreground text-sm font-normal">{longWaitMessage}</p>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-4/5" />
        <Skeleton className="h-4 w-3/5" />
        <Skeleton className="h-20 w-full" />
      </CardContent>
    </Card>
  );
}
