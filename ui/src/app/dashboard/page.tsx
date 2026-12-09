"use client";

import {
  AudioLines,
  Bot,
  CheckCircle2,
  Copy,
  Edit3,
  ExternalLink,
  Headphones,
  Phone,
  Plus,
  Sparkles,
  Trash2,
  Users,
  Wallet,
  Workflow,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface AgentItem {
  id: number;
  name: string;
  business_name: string;
  business_type: string;
  language: string;
  voice_id: string;
  greeting: string;
  phone_numbers: string[];
  total_runs: number;
}

interface DashboardSummary {
  agents: AgentItem[];
  walletBalance: number;
  totalCalls: number;
  totalMinutes: number;
  totalSpend: number;
  contactsCount: number;
  onboardingCompleted: boolean;
  workspaceName: string;
}

export default function VeltrixDashboardPage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);

  // Quick Personality/Instruction Editor Modal state
  const [editingAgent, setEditingAgent] = useState<AgentItem | null>(null);
  const [editName, setEditName] = useState("");
  const [editGreeting, setEditGreeting] = useState("");
  const [editPersonality, setEditPersonality] = useState("");
  const [editInstructions, setEditInstructions] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const loadDashboard = useCallback(async () => {
    if (authLoading || !user) return;
    setLoading(true);
    try {
      const token = await getAccessToken();
      const [agentsRes, billingRes, contactsRes, wsRes] = await Promise.all([
        veltrixFetch<{ agents: AgentItem[] }>("/api/v1/veltrix/agents", {}, token),
        veltrixFetch<{
          wallet: { balance_usd: number };
          usage_totals: {
            total_calls: number;
            total_billed_minutes: number;
            total_spend_usd: number;
          };
        }>("/api/v1/veltrix/billing/summary", {}, token),
        veltrixFetch<{ contacts: unknown[] }>("/api/v1/veltrix/contacts", {}, token),
        veltrixFetch<{ name: string; onboarding_completed: boolean }>(
          "/api/v1/veltrix/workspaces/current",
          {},
          token
        ),
      ]);

      setSummary({
        agents: agentsRes.data?.agents || [],
        walletBalance: billingRes.data?.wallet?.balance_usd ?? 0,
        totalCalls: billingRes.data?.usage_totals?.total_calls ?? 0,
        totalMinutes: billingRes.data?.usage_totals?.total_billed_minutes ?? 0,
        totalSpend: billingRes.data?.usage_totals?.total_spend_usd ?? 0,
        contactsCount: contactsRes.data?.contacts?.length ?? 0,
        onboardingCompleted: Boolean(wsRes.data?.onboarding_completed),
        workspaceName: wsRes.data?.name || "Workspace",
      });
    } finally {
      setLoading(false);
    }
  }, [authLoading, user, getAccessToken]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const openQuickEditor = async (agent: AgentItem) => {
    setEditingAgent(agent);
    setEditName(agent.name);
    setEditGreeting(agent.greeting);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<{ prompt: string }>(
        `/api/v1/veltrix/agents/${agent.id}/quick-config`,
        {},
        token
      );
      setEditPersonality("Warm, executive, concise AI voice assistant.");
      setEditInstructions(res.data?.prompt || "");
    } catch {
      // ignore
    }
  };

  const handleSaveQuickEdit = async () => {
    if (!editingAgent) return;
    setSavingEdit(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch(
        `/api/v1/veltrix/agents/${editingAgent.id}/quick-config`,
        {
          method: "PATCH",
          body: JSON.stringify({
            agent_name: editName,
            greeting: editGreeting,
            personality: editPersonality,
            instructions: editInstructions,
          }),
        },
        token
      );
      if (res.error) {
        toast.error(res.error);
        return;
      }
      toast.success("Voice agent personality & instructions updated");
      setEditingAgent(null);
      void loadDashboard();
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDuplicate = async (agentId: number) => {
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/agents/${agentId}/duplicate`,
      { method: "POST" },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Voice agent duplicated");
    void loadDashboard();
  };

  const handleDelete = async (agentId: number, name: string) => {
    if (!window.confirm(`Archive voice agent "${name}"?`)) return;
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/agents/${agentId}`,
      { method: "DELETE" },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Voice agent archived");
    void loadDashboard();
  };

  if (loading && !summary) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading VELTRIX AI Workspace...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8 p-6 lg:p-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-cyan-400">
            {summary?.workspaceName}
          </p>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
            Voice AI Operations Center
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage AI voice assistants, test live in your browser, monitor calls, and control metered billing.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button asChild className="gap-2 bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400">
            <Link href="/setup">
              <Sparkles className="h-4 w-4" />
              New Agent (8-Step Guided Setup)
            </Link>
          </Button>
          <Button variant="outline" asChild className="gap-2">
            <Link href="/workflow">
              <Workflow className="h-4 w-4" />
              Visual Flow Studio
            </Link>
          </Button>
        </div>
      </div>

      {/* Onboarding Banner for First-Time Users */}
      {summary && summary.agents.length === 0 && (
        <div className="rounded-2xl border border-cyan-500/30 bg-gradient-to-r from-cyan-950/50 via-slate-900 to-indigo-950/40 p-6">
          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-cyan-300">
                <CheckCircle2 className="h-4 w-4" /> First-Time Setup Wizard Ready
              </div>
              <h2 className="text-lg font-bold text-white">
                Create your first AI Voice Assistant in 8 guided steps—zero coding required
              </h2>
              <p className="text-sm text-slate-300">
                Choose a clinic, hotel, restaurant, academy, real estate, or general receptionist template, test it live in your browser, and activate.
              </p>
            </div>
            <Button asChild size="lg" className="shrink-0 bg-cyan-500 font-bold text-slate-950 hover:bg-cyan-400">
              <Link href="/setup">
                Start 8-Step Wizard →
              </Link>
            </Button>
          </div>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Prepaid Wallet Balance</span>
            <Wallet className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-2 text-2xl font-bold">${(summary?.walletBalance ?? 0).toFixed(2)}</p>
          <Link href="/wallet" className="mt-2 inline-block text-xs text-cyan-400 hover:underline">
            Top up or view ledger →
          </Link>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Active Voice Agents</span>
            <Bot className="h-4 w-4 text-cyan-400" />
          </div>
          <p className="mt-2 text-2xl font-bold">{summary?.agents.length ?? 0}</p>
          <Link href="/setup" className="mt-2 inline-block text-xs text-cyan-400 hover:underline">
            + Create new agent →
          </Link>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Metered Voice Usage</span>
            <AudioLines className="h-4 w-4 text-indigo-400" />
          </div>
          <p className="mt-2 text-2xl font-bold">
            {(summary?.totalMinutes ?? 0).toFixed(2)} <span className="text-sm font-normal text-muted-foreground">min</span>
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {summary?.totalCalls ?? 0} billed calls (${(summary?.totalSpend ?? 0).toFixed(3)} total)
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>CRM Contacts &amp; Leads</span>
            <Users className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-2 text-2xl font-bold">{summary?.contactsCount ?? 0}</p>
          <Link href="/contacts" className="mt-2 inline-block text-xs text-cyan-400 hover:underline">
            Manage leads &amp; CSV import →
          </Link>
        </div>
      </div>

      {/* Voice Agents List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Configured Voice Assistants</h2>
          <Button size="sm" variant="outline" asChild>
            <Link href="/setup">
              <Plus className="mr-1.5 h-3.5 w-3.5" /> Add Voice Agent
            </Link>
          </Button>
        </div>

        {summary && summary.agents.length > 0 ? (
          <div className="grid gap-4 md:grid-cols-2">
            {summary.agents.map((ag) => (
              <div
                key={ag.id}
                className="flex flex-col justify-between rounded-2xl border border-border/70 bg-card p-5 transition hover:border-cyan-500/40"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="font-semibold text-foreground">{ag.name}</h3>
                        <span className="rounded-full bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-cyan-300">
                          {ag.business_type.replace("_", " ")}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {ag.business_name} · Lang: {ag.language} · Voice: {ag.voice_id}
                      </p>
                    </div>
                    <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                      Active
                    </span>
                  </div>

                  <p className="line-clamp-2 rounded-lg bg-muted/50 p-2.5 text-xs italic text-muted-foreground">
                    &ldquo;{ag.greeting}&rdquo;
                  </p>

                  <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                    <span className="inline-flex items-center gap-1">
                      <Phone className="h-3.5 w-3.5" />
                      {ag.phone_numbers.length > 0
                        ? ag.phone_numbers.join(", ")
                        : "No phone linked yet"}
                    </span>
                    <span>·</span>
                    <span>{ag.total_runs} test/live runs</span>
                  </div>
                </div>

                <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-4">
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" asChild className="h-8 gap-1.5 bg-cyan-500 text-xs font-semibold text-slate-950 hover:bg-cyan-400">
                      <Link href={`/voice-lab?agentId=${ag.id}`}>
                        <Headphones className="h-3.5 w-3.5" /> Test Voice
                      </Link>
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-8 gap-1.5 text-xs"
                      onClick={() => void openQuickEditor(ag)}
                    >
                      <Edit3 className="h-3.5 w-3.5" /> Personality
                    </Button>
                    <Button size="sm" variant="outline" asChild className="h-8 gap-1.5 text-xs">
                      <Link href={`/workflow/${ag.id}`}>
                        <ExternalLink className="h-3.5 w-3.5" /> Flow Builder
                      </Link>
                    </Button>
                  </div>

                  <div className="flex items-center gap-1">
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8"
                      title="Duplicate Agent"
                      onClick={() => void handleDuplicate(ag.id)}
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8 text-red-400 hover:text-red-300"
                      title="Delete / Archive Agent"
                      onClick={() => void handleDelete(ag.id, ag.name)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-border p-10 text-center text-sm text-muted-foreground">
            No voice agents configured yet. Click <strong>New Agent (8-Step Guided Setup)</strong> above to launch your first assistant.
          </div>
        )}
      </div>

      {/* Quick Personality & Instruction Editor Dialog */}
      <Dialog open={Boolean(editingAgent)} onOpenChange={(o) => !o && setEditingAgent(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>Edit AI Personality &amp; Instructions</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label>Assistant Name</Label>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Opening Greeting</Label>
              <Textarea
                rows={2}
                value={editGreeting}
                onChange={(e) => setEditGreeting(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>AI Personality &amp; Tone</Label>
              <Input
                value={editPersonality}
                onChange={(e) => setEditPersonality(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Core Call Instructions &amp; Guardrails</Label>
              <Textarea
                rows={7}
                value={editInstructions}
                onChange={(e) => setEditInstructions(e.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setEditingAgent(null)}>
                Cancel
              </Button>
              <Button onClick={() => void handleSaveQuickEdit()} disabled={savingEdit}>
                {savingEdit ? "Saving..." : "Save Changes"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
