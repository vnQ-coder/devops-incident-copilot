"use client";

import * as React from "react";
import { checkHealth } from "@/lib/api";
import { cn } from "@/lib/utils";

export function ApiStatus({ className }: { className?: string }) {
  const [ok, setOk] = React.useState<boolean | null>(null);

  React.useEffect(() => {
    let cancelled = false;
    checkHealth().then((healthy) => {
      if (!cancelled) setOk(healthy);
    });
    return () => { cancelled = true; };
  }, []);

  if (ok === null) return null;
  return (
    <p
      className={cn(
        "text-xs text-muted-foreground flex items-center gap-1.5",
        className
      )}
      title={ok ? "Backend API is reachable" : "Cannot reach backend API"}
    >
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          ok ? "bg-green-500" : "bg-amber-500"
        )}
        aria-hidden
      />
      {ok ? "Backend connected" : "Backend unreachable"}
    </p>
  );
}
