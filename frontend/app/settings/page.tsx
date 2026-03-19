"use client";

import * as React from "react";
import { listNotificationChannels, createNotificationChannel, deleteNotificationChannel, testNotificationChannel } from "@/lib/api";
import { isApiError } from "@/lib/types";
import type { NotificationChannelResponse } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

export default function SettingsPage() {
  const [channels, setChannels] = React.useState<NotificationChannelResponse[]>([]);
  const [showForm, setShowForm] = React.useState(false);
  const [formType, setFormType] = React.useState("slack");
  const [formName, setFormName] = React.useState("");
  const [formConfig, setFormConfig] = React.useState<Record<string, string>>({});
  const [formSeverity, setFormSeverity] = React.useState(["critical", "high"]);
  const [testResults, setTestResults] = React.useState<Record<string, { ok: boolean; msg: string }>>({});
  const [loading, setLoading] = React.useState(true);

  const load = React.useCallback(async () => {
    const res = await listNotificationChannels();
    if (!isApiError(res)) setChannels(res);
    setLoading(false);
  }, []);

  React.useEffect(() => { load(); }, [load]);

  const handleCreate = async () => {
    const res = await createNotificationChannel({
      channel_type: formType,
      name: formName || `${formType} channel`,
      config: formConfig,
      severity_filter: formSeverity,
    });
    if (!isApiError(res)) {
      setShowForm(false);
      setFormConfig({});
      setFormName("");
      load();
    }
  };

  const handleTest = async (id: string) => {
    setTestResults((p) => ({ ...p, [id]: { ok: false, msg: "Testing..." } }));
    const res = await testNotificationChannel(id);
    if (!isApiError(res)) setTestResults((p) => ({ ...p, [id]: { ok: res.success, msg: res.message } }));
  };

  if (loading) return <p className="text-sm text-muted-foreground">Loading...</p>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-lg font-semibold">Notification Channels</h2>
        <Button onClick={() => setShowForm(!showForm)}>
          {showForm ? "Cancel" : "Add Channel"}
        </Button>
      </div>

      {showForm && (
        <Card>
          <CardHeader>
            <CardTitle>Add Notification Channel</CardTitle>
            <CardDescription>Get alerted when anomalies are detected</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="text-sm font-medium">Type</label>
              <select className="w-full mt-1 rounded border p-2 text-sm bg-background" value={formType} onChange={(e) => { setFormType(e.target.value); setFormConfig({}); }}>
                <option value="slack">Slack</option>
                <option value="email">Email</option>
              </select>
            </div>

            <div>
              <label className="text-sm font-medium">Name</label>
              <input className="w-full mt-1 rounded border p-2 text-sm bg-background" value={formName} onChange={(e) => setFormName(e.target.value)} placeholder="e.g., #devops-alerts" />
            </div>

            {formType === "slack" && (
              <div>
                <label className="text-sm font-medium">Webhook URL <span className="text-red-500">*</span></label>
                <input className="w-full mt-1 rounded border p-2 text-sm bg-background" type="url" value={formConfig.webhook_url || ""} onChange={(e) => setFormConfig({ ...formConfig, webhook_url: e.target.value })} placeholder="https://hooks.slack.com/services/..." />
              </div>
            )}

            {formType === "email" && (
              <>
                <div>
                  <label className="text-sm font-medium">SMTP Host</label>
                  <input className="w-full mt-1 rounded border p-2 text-sm bg-background" value={formConfig.smtp_host || ""} onChange={(e) => setFormConfig({ ...formConfig, smtp_host: e.target.value })} placeholder="smtp.gmail.com" />
                </div>
                <div>
                  <label className="text-sm font-medium">SMTP User</label>
                  <input className="w-full mt-1 rounded border p-2 text-sm bg-background" value={formConfig.smtp_user || ""} onChange={(e) => setFormConfig({ ...formConfig, smtp_user: e.target.value })} />
                </div>
                <div>
                  <label className="text-sm font-medium">SMTP Password</label>
                  <input className="w-full mt-1 rounded border p-2 text-sm bg-background" type="password" value={formConfig.smtp_password || ""} onChange={(e) => setFormConfig({ ...formConfig, smtp_password: e.target.value })} />
                </div>
                <div>
                  <label className="text-sm font-medium">To Emails (comma-separated)</label>
                  <input className="w-full mt-1 rounded border p-2 text-sm bg-background" value={formConfig.to_emails || ""} onChange={(e) => setFormConfig({ ...formConfig, to_emails: e.target.value })} placeholder="team@company.com" />
                </div>
              </>
            )}

            <div>
              <label className="text-sm font-medium">Alert on severities</label>
              <div className="flex gap-2 mt-1">
                {["critical", "high", "medium", "low"].map((s) => (
                  <label key={s} className="flex items-center gap-1 text-sm">
                    <input type="checkbox" checked={formSeverity.includes(s)} onChange={(e) => {
                      if (e.target.checked) setFormSeverity([...formSeverity, s]);
                      else setFormSeverity(formSeverity.filter((x) => x !== s));
                    }} />
                    {s}
                  </label>
                ))}
              </div>
            </div>

            <Button onClick={handleCreate}>Create Channel</Button>
          </CardContent>
        </Card>
      )}

      {channels.length === 0 && !showForm && (
        <Card><CardContent className="py-8 text-center text-muted-foreground">No notification channels configured.</CardContent></Card>
      )}

      <div className="space-y-3">
        {channels.map((c) => (
          <Card key={c.id}>
            <CardContent className="py-4 flex items-center justify-between">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-sm">{c.name}</span>
                  <Badge variant={c.is_active ? "low" : "medium"}>{c.is_active ? "active" : "inactive"}</Badge>
                  <Badge variant="medium">{c.channel_type}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  Alerts on: {c.severity_filter?.join(", ") || "all severities"}
                </p>
                {testResults[c.id] && (
                  <p className={`text-xs ${testResults[c.id].ok ? "text-green-600" : "text-red-600"}`}>{testResults[c.id].msg}</p>
                )}
              </div>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={() => handleTest(c.id)}>Test</Button>
                <Button variant="outline" size="sm" onClick={() => deleteNotificationChannel(c.id).then(load)}>Remove</Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
