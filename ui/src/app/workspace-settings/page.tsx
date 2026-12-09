"use client";

import {
  Building2,
  Plus,
  Shield,
  UserPlus,
  Users,
} from "lucide-react";
import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface MemberRow {
  id: number;
  user_id: number;
  email: string;
  display_name: string;
  role: string;
  status: string;
}

interface AuditRow {
  id: number;
  actor_email: string;
  action: string;
  target_type: string;
  created_at: string;
}

export default function WorkspaceSettingsPage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [wsName, setWsName] = useState("");
  const [country, setCountry] = useState("US");
  const [timezone, setTimezone] = useState("UTC");
  const [recordingEnabled, setRecordingEnabled] = useState(true);
  const [piiRedaction, setPiiRedaction] = useState(false);
  const [retentionDays, setRetentionDays] = useState(90);
  const [myRole, setMyRole] = useState("owner");

  const [members, setMembers] = useState<MemberRow[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditRow[]>([]);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("operator");

  const [newWsName, setNewWsName] = useState("");
  const [newWsType, setNewWsType] = useState("clinic");

  const loadWorkspaceData = useCallback(async () => {
    const token = await getAccessToken();
    const [curRes, memRes, audRes] = await Promise.all([
      veltrixFetch<{
        name: string;
        country: string;
        timezone: string;
        recording_enabled: boolean;
        pii_redaction_enabled: boolean;
        retention_days: number;
        role: string;
      }>("/api/v1/veltrix/workspaces/current", {}, token),
      veltrixFetch<{ members: MemberRow[] }>("/api/v1/veltrix/workspaces/current/members", {}, token),
      veltrixFetch<{ audit_logs: AuditRow[] }>("/api/v1/veltrix/workspaces/current/audit-logs", {}, token),
    ]);

    if (curRes.data) {
      setWsName(curRes.data.name);
      setCountry(curRes.data.country);
      setTimezone(curRes.data.timezone);
      setRecordingEnabled(curRes.data.recording_enabled);
      setPiiRedaction(curRes.data.pii_redaction_enabled);
      setRetentionDays(curRes.data.retention_days);
      setMyRole(curRes.data.role);
    }
    if (memRes.data?.members) setMembers(memRes.data.members);
    if (audRes.data?.audit_logs) setAuditLogs(audRes.data.audit_logs);
  }, [getAccessToken]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadWorkspaceData();
    }
  }, [authLoading, user, loadWorkspaceData]);

  const handleSaveWorkspace = async () => {
    const token = await getAccessToken();
    const res = await veltrixFetch(
      "/api/v1/veltrix/workspaces/current",
      {
        method: "PATCH",
        body: JSON.stringify({
          name: wsName,
          country,
          timezone,
          recording_enabled: recordingEnabled,
          pii_redaction_enabled: piiRedaction,
          retention_days: Number(retentionDays),
        }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Workspace profile & privacy policy saved");
    window.dispatchEvent(new Event("veltrix-wallet-updated"));
    await loadWorkspaceData();
  };

  const handleInviteMember = async () => {
    if (!inviteEmail.trim()) return;
    const token = await getAccessToken();
    const res = await veltrixFetch(
      "/api/v1/veltrix/workspaces/current/members",
      {
        method: "POST",
        body: JSON.stringify({
          email: inviteEmail.trim(),
          role: inviteRole,
        }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success(`Added ${inviteEmail} as ${inviteRole}`);
    setInviteEmail("");
    await loadWorkspaceData();
  };

  const handleUpdateRole = async (memberId: number, role: string) => {
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/workspaces/current/members/${memberId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ role }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Member RBAC role updated");
    await loadWorkspaceData();
  };

  const handleCreateNewWorkspace = async () => {
    if (newWsName.trim().length < 2) {
      toast.error("Enter a workspace name (at least 2 characters).");
      return;
    }
    const token = await getAccessToken();
    const res = await veltrixFetch<{ name: string }>(
      "/api/v1/veltrix/workspaces",
      {
        method: "POST",
        body: JSON.stringify({
          name: newWsName.trim(),
          business_type: newWsType,
        }),
      },
      token
    );
    if (res.error || !res.data) {
      toast.error(res.error || "Failed to create workspace");
      return;
    }
    toast.success(`Created & switched to "${res.data.name}"`);
    window.location.reload();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6 lg:p-8">
      <div>
        <h1 className="text-2xl font-bold">Workspace, RBAC &amp; Privacy Settings</h1>
        <p className="text-sm text-muted-foreground">
          Manage multi-tenant isolation, role-based access (`owner`, `admin`, `operator`, `billing`, `viewer`), call recording legality, and audit logs.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* General & Privacy Policy */}
        <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Shield className="h-5 w-5 text-cyan-400" />
            Workspace Profile &amp; Legal Privacy Policy
          </h2>
          <div className="space-y-2">
            <Label>Workspace Name</Label>
            <Input value={wsName} onChange={(e) => setWsName(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-2">
              <Label>Jurisdiction Country Code</Label>
              <Input value={country} onChange={(e) => setCountry(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label>Retention Period (Days)</Label>
              <Input
                type="number"
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
              />
            </div>
          </div>

          <label className="flex items-center justify-between rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
            <span>Permit Call Audio Recording (Disable for strict two-party jurisdictions)</span>
            <input
              type="checkbox"
              checked={recordingEnabled}
              onChange={(e) => setRecordingEnabled(e.target.checked)}
            />
          </label>

          <label className="flex items-center justify-between rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
            <span>Automatic PII Phone Number Redaction in Transcripts</span>
            <input
              type="checkbox"
              checked={piiRedaction}
              onChange={(e) => setPiiRedaction(e.target.checked)}
            />
          </label>

          <Button
            onClick={() => void handleSaveWorkspace()}
            className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Save Workspace &amp; Privacy Settings
          </Button>
          <p className="text-[11px] text-muted-foreground">
            Your active workspace role: <strong className="uppercase">{myRole}</strong>
          </p>
        </div>

        {/* Create Additional Isolated Workspace */}
        <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Building2 className="h-5 w-5 text-cyan-400" />
            Create Additional Multi-Tenant Workspace
          </h2>
          <p className="text-xs text-muted-foreground">
            Agencies and multi-location brands can spin up strictly isolated workspaces—each with its own prepaid wallet, agents, CRM, and API keys.
          </p>
          <div className="space-y-2">
            <Label>New Workspace Name</Label>
            <Input
              placeholder="e.g., Downtown Dental Branch"
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label>Industry Template</Label>
            <select
              value={newWsType}
              onChange={(e) => setNewWsType(e.target.value)}
              className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm"
            >
              <option value="clinic">Medical / Dental Clinic</option>
              <option value="hotel">Hotel &amp; Hospitality</option>
              <option value="restaurant">Restaurant &amp; Dining</option>
              <option value="academy">Academy &amp; Education</option>
              <option value="real_estate">Real Estate</option>
              <option value="general">General Business</option>
            </select>
          </div>
          <Button variant="outline" onClick={() => void handleCreateNewWorkspace()}>
            <Plus className="mr-1.5 h-4 w-4" /> Create Isolated Workspace
          </Button>
        </div>
      </div>

      {/* Team Members RBAC */}
      <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Users className="h-5 w-5 text-cyan-400" />
            Team Members &amp; Role-Based Access Control
          </h2>
          <div className="flex flex-wrap gap-2">
            <Input
              placeholder="teammate@company.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="w-56"
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="rounded-xl border border-border bg-background px-3 py-1.5 text-xs"
            >
              <option value="admin">Admin</option>
              <option value="operator">Operator</option>
              <option value="billing">Billing</option>
              <option value="viewer">Viewer</option>
            </select>
            <Button size="sm" onClick={() => void handleInviteMember()}>
              <UserPlus className="mr-1.5 h-4 w-4" /> Add Member
            </Button>
          </div>
        </div>

        <div className="divide-y divide-border/50">
          {members.map((m) => (
            <div key={m.id} className="flex items-center justify-between py-3 text-xs">
              <div>
                <p className="font-semibold">{m.display_name}</p>
                <p className="text-muted-foreground">{m.email}</p>
              </div>
              {m.role === "owner" ? (
                <span className="rounded-full bg-cyan-500/15 px-3 py-1 font-bold uppercase text-cyan-300">
                  Owner
                </span>
              ) : (
                <select
                  value={m.role}
                  onChange={(e) => void handleUpdateRole(m.id, e.target.value)}
                  className="rounded-lg border border-border bg-background px-2.5 py-1 text-xs capitalize"
                >
                  <option value="admin">Admin</option>
                  <option value="operator">Operator</option>
                  <option value="billing">Billing</option>
                  <option value="viewer">Viewer</option>
                </select>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Audit Log Tail */}
      {auditLogs.length > 0 && (
        <div className="rounded-2xl border border-border/70 bg-card p-6">
          <h3 className="mb-3 font-bold">Recent Workspace Security Audit Trail</h3>
          <div className="max-h-60 space-y-2 overflow-y-auto text-xs">
            {auditLogs.map((a) => (
              <div
                key={a.id}
                className="flex items-center justify-between rounded-lg bg-background/50 px-3 py-2"
              >
                <span>
                  <strong>{a.action}</strong> by {a.actor_email || "system"} ({a.target_type})
                </span>
                <span className="text-muted-foreground">
                  {new Date(a.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
