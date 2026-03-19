"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const links = [
  { href: "/", label: "Dashboard" },
  { href: "/incidents", label: "Incidents" },
  { href: "/connectors", label: "Connectors" },
  { href: "/services", label: "Services" },
  { href: "/analytics", label: "Analytics" },
  { href: "/settings", label: "Alerts" },
  { href: "/upload", label: "Upload" },
  { href: "/history", label: "History" },
];

export function NavBar() {
  const pathname = usePathname();

  return (
    <nav className="mt-4 flex gap-4 border-b border-border pb-2 overflow-x-auto">
      {links.map((link) => (
        <Link
          key={link.href}
          href={link.href}
          className={cn(
            "text-sm font-medium transition-colors hover:text-foreground whitespace-nowrap",
            pathname === link.href
              ? "text-foreground border-b-2 border-foreground pb-1"
              : "text-muted-foreground"
          )}
        >
          {link.label}
        </Link>
      ))}
    </nav>
  );
}
