"use client";

import * as React from "react";
import { listConnectors, createConnector, deleteConnector, testConnector, getConnectorTypes } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { ConnectorResponse, ConnectorType } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

const CONNECTOR_CONFIGS: Record<string, { fields: { key: string; label: string; type: string; required: boolean }[] }> = {
  cloudwatch: {
    fields: [
      { key: "aws_access_key_id", label: "AWS Access Key ID", type: "text", required: true },
      { key: "aws_secret_access_key", label: "AWS Secret Access Key", type: "password", required: true },
      { key: "region", label: "AWS Region", type: "text", required: true },
      { key: "log_groups", label: "Log Groups (comma-separated)", type: "text", required: false },
    ],
  },
  datadog: {
    fields: [
      { key: "api_key", label: "Datadog API Key", type: "password", required: true },
      { key: "app_key", label: "Datadog App Key", type: "password", required: true },
      { key: "site", label: "Datadog Site (e.g., datadoghq.com)", type: "text", required: false },
    ],
  },
  prometheus: {
    fields: [
      { key: "url", label: "Prometheus URL", type: "text", required: true },
      { key: "username", label: "Username (optional)", type: "text", required: false },
      { key: "password", label: "Password (optional)", type: "password", required: false },
    ],
  },
};

export default function ConnectorsPage() {
  const [connectors, setConnectors] = React.useState<ConnectorResponse[]>([]);
  const [showForm, setShowForm] = React.useState(false);
  const [formType, setFormType] = React.useState("prometheus");
  const [formName, setFormName] = React.useState("");
  const [formConfig, setFormConfig] = React.useState<Record<string, string>>({});
  const [formInterval, setFormInterval] = React.useState(60);
  const [testResults, setTestResults] = React.useState<Record<string, { ok: boolean; msg: string }>>({});
  const [loading, setLoading] = React.useState(true);

  const load = React.useCallback(async () => {
    const res = await listConnectors();
    if (!isApiError(res)) setConnectors(res);
    setLoading(false);
  }, []);

  React.useEffect(() => { load(); }, [load]);

  const handleCreate = async () => {
    const config = { ...formConfig };
    // Parse log_groups from comma-separated to array
    if (config.log_groups) {
      (config as Record<string, unknown>).log_groups = config.log_groups.split(",").map((s: string) => s.trim()).filter(Boolean);
    }
    const res = await createConnector({
      connector_type: formType,
      name: formName || `${formType} connector`,
      config,
      poll_interval_seconds: formInterval,
    });
    if (!isApiError(res)) {
      setShowForm(false);
      setFormConfig({});
      setFormName("");
      load();
    }
  };

  const handleTest = async (id: string) => {
    setTestResults((prev) => ({ ...prev, [id]: { ok: false, msg: "Testing..." } }));
    const res = await testConnector(id);
    if (!isApiError(res)) {
      setTestResults((prev) => ({ ...prev, [id]: { ok: res.is_healthy, msg: res.message } }));
    }
  };

  const handleDelete = async (id: string) => {
    await deleteConnector(id);
    load();
  };

  if (loading) return <p className="text-sm text-muted-foreground">Loading connectors...</p>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-lg font-semibold">Monitoring Connectors</h2>
        <Button onClick={() => setShowForm(!showForm)}>
          {showForm ? "Cancel" : "Add Connector"}
        </Button>
      </div>

      {showForm && (
        <Card>
          <CardHeader>
            <CardTitle>Add Connector</CardTitle>
            <CardDescription>Connect to a monitoring system</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="text-sm font-medium">Type</label>
              <select
                className="w-full mt-1 rounded border p-2 text-sm bg-background"
                value={formType}
                onChange={(e) => { setFormType(e.target.value); setFormConfig({}); }}
              >
                <option value="prometheus">Prometheus</option>
                <option value="cloudwatch">AWS CloudWatch</option>
                <option value="datadog">Datadog</option>
              </select>
            </div>

            <div>
              <label className="text-sm font-medium">Name</label>
              <input
                className="w-full mt-1 rounded border p-2 text-sm bg-background"
                placeholder={`My ${formType} instance`}
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
              />
            </div>

            {CONNECTOR_CONFIGS[formType]?.fields.map((field) => (
              <div key={field.key}>
                <label className="text-sm font-medium">
                  {field.label} {field.required && <span className="text-red-500">*</span>}
                </label>
                <input
                  className="w-full mt-1 rounded border p-2 text-sm bg-background"
                  type={field.type}
                  value={formConfig[field.key] || ""}
                  onChange={(e) => setFormConfig({ ...formConfig, [field.key]: e.target.value })}
                />
              </div>
            ))}

            <div>
              <label className="text-sm font-medium">Poll Interval (seconds)</label>
              <input
                className="w-full mt-1 rounded border p-2 text-sm bg-background"
                type="number" min={30} max={3600}
                value={formInterval}
                onChange={(e) => setFormInterval(Number(e.target.value))}
              />
            </div>

            <Button onClick={handleCreate}>Create Connector</Button>
          </CardContent>
        </Card>
      )}

      {connectors.length === 0 && !showForm && (
        <Card>
          <CardContent className="py-8 text-center">
            <p className="text-muted-foreground">No connectors configured.</p>
            <p className="text-sm text-muted-foreground mt-1">
              Add a CloudWatch, Datadog, or Prometheus connector to start monitoring.
            </p>
          </CardContent>
        </Card>
      )}

      <div className="space-y-3">
        {connectors.map((c) => (
          <Card key={c.id}>
            <CardContent className="py-4 flex items-center justify-between">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-sm">{c.name}</span>
                  <Badge variant={c.is_active ? "low" : "medium"}>
                    {c.is_active ? "active" : "inactive"}
                  </Badge>
                  <Badge variant="medium">{c.connector_type}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  Polls every {c.poll_interval_seconds}s
                  {c.last_poll_at && ` · Last: ${new Date(c.last_poll_at).toLocaleTimeString()}`}
                  {c.last_error && ` · Error: ${c.last_error.slice(0, 50)}`}
                </p>
                {testResults[c.id] && (
                  <p className={`text-xs ${testResults[c.id].ok ? "text-green-600" : "text-red-600"}`}>
                    {testResults[c.id].msg}
                  </p>
                )}
              </div>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={() => handleTest(c.id)}>Test</Button>
                <Button variant="outline" size="sm" onClick={() => handleDelete(c.id)}>Remove</Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
