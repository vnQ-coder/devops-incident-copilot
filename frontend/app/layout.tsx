import type { Metadata } from "next";
import "./globals.css";
import { ApiStatus } from "@/components/api-status";
import { NavBar } from "@/components/nav-bar";

export const metadata: Metadata = {
  title: "DevOps Incident Copilot — Watchdog",
  description: "AI-powered monitoring: anomaly detection, root cause analysis, incident memory, and alerting",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-background font-sans antialiased">
        <div className="mx-auto min-h-screen max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
          <header className="mb-8">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-foreground">
                DevOps Incident Copilot
              </h1>
              <p className="mt-1 text-sm text-muted-foreground">
                AI watchdog — monitors your systems, detects anomalies, analyzes root cause, alerts your team
              </p>
            </div>
            <NavBar />
          </header>
          <main>{children}</main>
          <footer className="mt-12 pt-6 border-t border-border">
            <ApiStatus />
          </footer>
        </div>
      </body>
    </html>
  );
}
