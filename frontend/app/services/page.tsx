"use client";

import * as React from "react";
import { getServiceGraph, createService, deleteService, getImpactAnalysis } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { ServiceMapNode, ServiceGraphResponse, ImpactAnalysis } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function ServiceMapPage() {
  const [graph, setGraph] = React.useState<ServiceGraphResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [showForm, setShowForm] = React.useState(false);
  const [impact, setImpact] = React.useState<ImpactAnalysis | null>(null);

  // Form state
  const [serviceName, setServiceName] = React.useState("");
  const [dependsOn, setDependsOn] = React.useState("");
  const [team, setTeam] = React.useState("");
  const [slackChannel, setSlackChannel] = React.useState("");

  const loadGraph = React.useCallback(async () => {
    const res = await getServiceGraph();
    if (!isApiError(res)) setGraph(res);
    setLoading(false);
  }, []);

  React.useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const handleCreate = async () => {
    if (!serviceName.trim()) return;
    const body = {
      service_name: serviceName.trim(),
      depends_on: dependsOn.split(",").map((s) => s.trim()).filter(Boolean),
      team: team || null,
      slack_channel: slackChannel || null,
    };
    const res = await createService(body);
    if (!isApiError(res)) {
      setServiceName("");
      setDependsOn("");
      setTeam("");
      setSlackChannel("");
      setShowForm(false);
      loadGraph();
    }
  };

  const handleDelete = async (name: string) => {
    await deleteService(name);
    loadGraph();
  };

  const handleImpact = async (name: string) => {
    const res = await getImpactAnalysis(name);
    if (!isApiError(res)) setImpact(res);
  };

  if (loading) {
    return <p className="text-sm text-muted-foreground py-8 text-center">Loading service map...</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Infrastructure Service Map</h1>
        <Button onClick={() => setShowForm(!showForm)}>
          {showForm ? "Cancel" : "+ Add Service"}
        </Button>
      </div>

      {/* Add Service Form */}
      {showForm && (
        <Card>
          <CardHeader>
            <CardTitle>Add Service</CardTitle>
            <CardDescription>Define a service and its dependencies for smarter root cause analysis</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <label className="text-sm font-medium">Service Name *</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={serviceName}
                onChange={(e) => setServiceName(e.target.value)}
                placeholder="payment-service"
              />
            </div>
            <div>
              <label className="text-sm font-medium">Depends On (comma-separated)</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={dependsOn}
                onChange={(e) => setDependsOn(e.target.value)}
                placeholder="redis, postgres, stripe-api"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-sm font-medium">Team</label>
                <input
                  className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={team}
                  onChange={(e) => setTeam(e.target.value)}
                  placeholder="payments"
                />
              </div>
              <div>
                <label className="text-sm font-medium">Slack Channel</label>
                <input
                  className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={slackChannel}
                  onChange={(e) => setSlackChannel(e.target.value)}
                  placeholder="#payments-oncall"
                />
              </div>
            </div>
            <Button onClick={handleCreate} disabled={!serviceName.trim()}>
              Add Service
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Impact Analysis Modal */}
      {impact && (
        <Card className="border-blue-500">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Impact Analysis: {impact.service}</CardTitle>
              <CardDescription>What happens if this service goes down?</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setImpact(null)}>Close</Button>
          </CardHeader>
          <CardContent>
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <h4 className="text-sm font-medium mb-2">Directly Affected ({impact.directly_affected.length})</h4>
                {impact.directly_affected.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No services depend on this</p>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {impact.directly_affected.map((s) => (
                      <Badge key={s} variant="high">{s}</Badge>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <h4 className="text-sm font-medium mb-2">
                  Total Blast Radius: {impact.total_impact} service{impact.total_impact !== 1 ? "s" : ""}
                </h4>
                {impact.transitively_affected.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No transitive dependencies</p>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {impact.transitively_affected.map((s) => (
                      <Badge key={s} variant="medium">{s}</Badge>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Service Graph */}
      {graph && graph.nodes.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-muted-foreground">No services defined yet.</p>
            <p className="text-sm text-muted-foreground mt-1">
              Add your infrastructure services to enable dependency-aware root cause analysis.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {graph?.nodes.map((node) => (
            <Card key={node.id} className="relative">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">{node.service_name}</CardTitle>
                {node.team && (
                  <CardDescription>Team: {node.team}</CardDescription>
                )}
              </CardHeader>
              <CardContent className="space-y-2">
                {node.depends_on.length > 0 && (
                  <div>
                    <p className="text-xs text-muted-foreground mb-1">Depends on:</p>
                    <div className="flex flex-wrap gap-1">
                      {node.depends_on.map((dep) => (
                        <Badge key={dep} variant="low" className="text-xs">{dep}</Badge>
                      ))}
                    </div>
                  </div>
                )}
                {node.slack_channel && (
                  <p className="text-xs text-muted-foreground">Slack: {node.slack_channel}</p>
                )}
                <div className="flex gap-2 pt-2">
                  <Button variant="outline" size="sm" onClick={() => handleImpact(node.service_name)}>
                    Impact Analysis
                  </Button>
                  <Button variant="ghost" size="sm" className="text-red-600" onClick={() => handleDelete(node.service_name)}>
                    Remove
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Dependency Edges */}
      {graph && graph.edges.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Dependency Graph</CardTitle>
            <CardDescription>{graph.edges.length} dependencies across {graph.nodes.length} services</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-1">
              {graph.edges.map((edge, i) => (
                <div key={i} className="flex items-center gap-2 text-sm">
                  <Badge variant="medium">{edge.from}</Badge>
                  <span className="text-muted-foreground">depends on</span>
                  <Badge variant="low">{edge.to}</Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
