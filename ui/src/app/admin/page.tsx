"use client";

import {
  Activity,
  AlertOctagon,
  Ban,
  CheckCircle2,
  DollarSign,
  RefreshCw,
  Server,
  ShieldAlert,
  Sliders,
} from "lucide-react";
import React, { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface AdminOverview {
  metrics: {
    total_users: number;
    total_workspaces: number;
    total_agents: number;
    total_call_runs: number;
    billed_calls: number;
    billed_minutes: number;
    gross_usage_revenue_usd: number;
    provider_operating_cost_usd: number;
    net_operating_margin_usd: number;
    wallet_topups_usd: number;
    prepaid_wallet_liability_usd: number;
  };
  health: {
    status: string;
    uptime_seconds: number;
    database: string;
    storage_backend: string;
    payment_gateways: Array<{ id: string; name: string; configured: boolean }>;
    livekit: { configured: boolean; transport_mode: string };
  };
  pricing: {
    platform_fee_per_min_usd: number;
    markup_percent: number;
    billing_increment_seconds: number;
    starter_credit_usd: number;
    provider_rates_per_min_usd: Record<string, number>;
    provider_catalog: Record<string, Array<{ id: string; name: string; enabled: boolean }>>;
  };
  workspaces: Array<{
    organization_id: number;
    name: string;
    slug: string;
    business_type: string;
    status: string;
    suspension_reason: string | null;
    agents_count: number;
    members_count: number;
    balance_usd: number;
    total_debited_usd: number;
  }>;
  agents: Array<{
    id: number;
    name: string;
    organization_id: number;
    workspace_name: string;
    status: string;
    total_runs: number;
  }>;
  ledger: Array<{
    id: number;
    organization_id: number;
    entry_type: string;
    delta_usd: number;
    balance_after_usd: number;
    description: string;
    created_at: string;
  }>;
  payment_orders: Array<{
    id: number;
    order_uuid: string;
    organization_id: number;
    invoice_number: string;
    gateway: string;
    amount_usd: number;
    status: string;
    dispute_status: string;
  }>;
  audit_logs: Array<{
    id: number;
    actor_email: string;
    action: string;
    target_type: string;
    target_id: string;
    created_at: string;
  }>;
}

export default function SuperAdminConsolePage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [data, setData] = useState<AdminOverview | null>(null);
  const [accessDenied, setAccessDenied] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Pricing form
  const [platformFee, setPlatformFee] = useState("0.025");
  const [markupPct, setMarkupPct] = useState("35");
  const [starterCredit, setStarterCredit] = useState("5.00");
  const [catalogState, setCatalogState] = useState<
    Record<string, Array<{ id: string; name: string; enabled: boolean }>>
  >({});

  // Wallet Adjustment Modal
  const [adjustOrg, setAdjustOrg] = useState<{ id: number; name: string } | null>(null);
  const [adjustType, setAdjustType] = useState<"refund" | "admin_adjustment">("refund");
  const [adjustAmount, setAdjustAmount] = useState("10.00");
  const [adjustReason, setAdjustReason] = useState("");

  const loadAdmin = useCallback(async () => {
    setLoading(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<AdminOverview>("/api/v1/veltrix/admin/overview", {}, token);
      if (res.status === 403 || res.error) {
        setAccessDenied(res.error || "Super-Admin privileges required.");
        return;
      }
      if (res.data) {
        setData(res.data);
        setAccessDenied(null);
        setPlatformFee(String(res.data.pricing.platform_fee_per_min_usd));
        setMarkupPct(String(res.data.pricing.markup_percent));
        setStarterCredit(String(res.data.pricing.starter_credit_usd));
        setCatalogState(res.data.pricing.provider_catalog || {});
      }
    } finally {
      setLoading(false);
    }
  }, [getAccessToken]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadAdmin();
    }
  }, [authLoading, user, loadAdmin]);

  const handleToggleSuspend = async (orgId: number, currentStatus: string) => {
    const nextStatus = currentStatus === "suspended" ? "active" : "suspended";
    const reason =
      nextStatus === "suspended"
        ? "Suspended via Super-Admin Console policy enforcement"
        : "Reactivated by Super-Admin";
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/admin/workspaces/${orgId}/status`,
      {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus, reason }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success(`Workspace #${orgId} marked ${nextStatus}`);
    await loadAdmin();
  };

  const handleSubmitAdjustment = async () => {
    if (!adjustOrg) return;
    if (adjustReason.trim().length < 4) {
      toast.error("Please provide an audit reason (min 4 chars).");
      return;
    }
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/admin/workspaces/${adjustOrg.id}/wallet-adjust`,
      {
        method: "POST",
        body: JSON.stringify({
          entry_type: adjustType,
          amount_usd: Number(adjustAmount),
          reason: adjustReason.trim(),
        }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success(`Audited ${adjustType} applied to ${adjustOrg.name}`);
    setAdjustOrg(null);
    setAdjustReason("");
    await loadAdmin();
  };

  const handleSavePricingAndProviders = async () => {
    const token = await getAccessToken();
    const res = await veltrixFetch(
      "/api/v1/veltrix/admin/pricing",
      {
        method: "PUT",
        body: JSON.stringify({
          platform_fee_per_min_usd: Number(platformFee),
          markup_percent: Number(markupPct),
          starter_credit_usd: Number(starterCredit),
          provider_catalog: catalogState,
        }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Platform pricing, markup & global provider catalog updated");
    await loadAdmin();
  };

  const handleDisputeAction = async (
    orderUuid: string,
    resolution: "open" | "won" | "lost" | "refunded"
  ) => {
    const token = await getAccessToken();
    const res = await veltrixFetch(
      `/api/v1/veltrix/admin/payment-orders/${orderUuid}/dispute`,
      {
        method: "PATCH",
        body: JSON.stringify({
          resolution,
          notes: `Super-admin dispute resolution: ${resolution}`,
        }),
      },
      token
    );
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success(`Order ${orderUuid} dispute marked ${resolution}`);
    await loadAdmin();
  };

  if (accessDenied) {
    return (
      <div className="mx-auto max-w-xl p-12 text-center">
        <ShieldAlert className="mx-auto mb-3 h-12 w-12 text-amber-400" />
        <h1 className="text-xl font-bold">Super-Admin Access Restricted</h1>
        <p className="mt-2 text-sm text-muted-foreground">{accessDenied}</p>
      </div>
    );
  }

  if (loading || !data) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading VELTRIX Super-Admin Console...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8 p-6 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-3 py-0.5 text-[11px] font-bold uppercase text-amber-300">
            <ShieldAlert className="h-3.5 w-3.5" /> Super-Admin Operations Console
          </span>
          <h1 className="mt-2 text-2xl font-bold">
            Platform Revenue, Tenants, Pricing &amp; System Health
          </h1>
        </div>
        <Button variant="outline" size="sm" onClick={() => void loadAdmin()}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh Telemetry
        </Button>
      </div>

      {/* Platform Revenue & Operating Margin KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-emerald-500/30 bg-emerald-950/20 p-5">
          <p className="flex items-center justify-between text-xs text-emerald-200">
            <span>Gross Usage Revenue</span>
            <DollarSign className="h-4 w-4 text-emerald-400" />
          </p>
          <p className="mt-2 text-3xl font-extrabold text-emerald-300">
            ${data.metrics.gross_usage_revenue_usd.toFixed(4)}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Net Margin: ${data.metrics.net_operating_margin_usd.toFixed(4)} (Provider Cost: $
            {data.metrics.provider_operating_cost_usd.toFixed(4)})
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Wallet Top-Ups &amp; Liability</p>
          <p className="mt-2 text-3xl font-extrabold">
            ${data.metrics.wallet_topups_usd.toFixed(2)}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Prepaid Liability: ${data.metrics.prepaid_wallet_liability_usd.toFixed(2)}
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Tenants &amp; Voice Agents</p>
          <p className="mt-2 text-3xl font-extrabold">
            {data.metrics.total_workspaces} <span className="text-sm font-normal">orgs</span>
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {data.metrics.total_users} users · {data.metrics.total_agents} agents ·{" "}
            {data.metrics.billed_minutes} billed mins
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="flex items-center justify-between text-xs text-muted-foreground">
            <span>System Health</span>
            <Server className="h-4 w-4 text-cyan-400" />
          </p>
          <p className="mt-2 flex items-center gap-1.5 text-lg font-extrabold text-emerald-400">
            <Activity className="h-5 w-5" /> {data.health.status.toUpperCase()}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {data.health.database} · Uptime {Math.round(data.health.uptime_seconds / 60)}m
          </p>
        </div>
      </div>

      {/* Customer Workspaces Management */}
      <div className="overflow-hidden rounded-2xl border border-border/70 bg-card">
        <div className="border-b border-border/60 px-6 py-4">
          <h2 className="text-lg font-bold">Customer Workspaces &amp; Account Controls</h2>
          <p className="text-xs text-muted-foreground">
            Suspend or reactivate workspaces immediately, or issue audited wallet refunds and adjustments.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border/60 bg-muted/40 text-[11px] uppercase text-muted-foreground">
              <tr>
                <th className="px-4 py-3">Org ID &amp; Name</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Agents / Members</th>
                <th className="px-4 py-3 text-right">Wallet Balance</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {data.workspaces.map((ws) => (
                <tr key={ws.organization_id}>
                  <td className="px-4 py-3.5">
                    <p className="font-semibold">
                      #{ws.organization_id} — {ws.name}
                    </p>
                    <p className="text-muted-foreground">
                      {ws.business_type} · {ws.slug}
                    </p>
                  </td>
                  <td className="px-4 py-3.5">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold capitalize ${
                        ws.status === "suspended"
                          ? "bg-red-500/15 text-red-300"
                          : "bg-emerald-500/15 text-emerald-300"
                      }`}
                    >
                      {ws.status === "suspended" ? (
                        <Ban className="h-3 w-3" />
                      ) : (
                        <CheckCircle2 className="h-3 w-3" />
                      )}
                      {ws.status}
                    </span>
                  </td>
                  <td className="px-4 py-3.5">
                    {ws.agents_count} agents · {ws.members_count} members
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono font-semibold">
                    ${ws.balance_usd.toFixed(2)}
                  </td>
                  <td className="space-x-2 px-4 py-3.5 text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setAdjustOrg({ id: ws.organization_id, name: ws.name })}
                    >
                      Refund / Adjust
                    </Button>
                    <Button
                      size="sm"
                      variant={ws.status === "suspended" ? "secondary" : "destructive"}
                      onClick={() => void handleToggleSuspend(ws.organization_id, ws.status)}
                    >
                      {ws.status === "suspended" ? "Reactivate" : "Suspend"}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pricing Rules & Global AI/STT/TTS/Telephony Provider Catalog */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <Sliders className="h-5 w-5 text-cyan-400" />
            Pricing, Markup &amp; Metering Rules
          </h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label>Platform Fee ($/min)</Label>
              <Input value={platformFee} onChange={(e) => setPlatformFee(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Provider Markup (%)</Label>
              <Input value={markupPct} onChange={(e) => setMarkupPct(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>New Org Starter ($)</Label>
              <Input value={starterCredit} onChange={(e) => setStarterCredit(e.target.value)} />
            </div>
          </div>

          <div className="space-y-2 pt-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Supported AI, STT, TTS &amp; Telephony Providers
            </p>
            {Object.entries(catalogState).map(([category, items]) => (
              <div key={category} className="rounded-xl border border-border/60 bg-background/40 p-3">
                <p className="mb-2 text-xs font-bold uppercase text-cyan-400">{category}</p>
                <div className="flex flex-wrap gap-2">
                  {items.map((prov, idx) => (
                    <label
                      key={prov.id}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-border/60 bg-card px-2.5 py-1 text-xs"
                    >
                      <input
                        type="checkbox"
                        checked={prov.enabled}
                        onChange={(e) =>
                          setCatalogState((prev) => ({
                            ...prev,
                            [category]: prev[category].map((item, i) =>
                              i === idx ? { ...item, enabled: e.target.checked } : item
                            ),
                          }))
                        }
                      />
                      {prov.name}
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <Button
            onClick={() => void handleSavePricingAndProviders()}
            className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Save Pricing &amp; Provider Configuration
          </Button>
        </div>

        {/* Payment Disputes & Immutable Audit Trail */}
        <div className="space-y-6">
          <div className="rounded-2xl border border-border/70 bg-card p-6">
            <h2 className="flex items-center gap-2 text-lg font-bold">
              <AlertOctagon className="h-5 w-5 text-amber-400" />
              Payment Orders &amp; Dispute Management
            </h2>
            <div className="mt-3 max-h-56 divide-y divide-border/50 overflow-y-auto text-xs">
              {data.payment_orders.length === 0 ? (
                <p className="py-4 text-muted-foreground">No payment orders recorded yet.</p>
              ) : (
                data.payment_orders.map((ord) => (
                  <div key={ord.id} className="flex items-center justify-between py-2.5">
                    <div>
                      <p className="font-semibold">
                        {ord.invoice_number} (Org #{ord.organization_id})
                      </p>
                      <p className="text-muted-foreground">
                        ${ord.amount_usd.toFixed(2)} · Status: {ord.status} · Dispute:{" "}
                        {ord.dispute_status}
                      </p>
                    </div>
                    <div className="flex gap-1.5">
                      {ord.dispute_status === "none" ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleDisputeAction(ord.order_uuid, "open")}
                        >
                          Hold Dispute
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleDisputeAction(ord.order_uuid, "won")}
                        >
                          Release Hold
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-border/70 bg-card p-6">
            <h2 className="text-lg font-bold">Platform Security &amp; Admin Audit Log</h2>
            <div className="mt-3 max-h-56 space-y-2 overflow-y-auto text-xs">
              {data.audit_logs.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between rounded-lg bg-background/50 px-3 py-2"
                >
                  <span>
                    <strong>{a.action}</strong> ({a.actor_email || "system"})
                  </span>
                  <span className="text-muted-foreground">
                    {new Date(a.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Wallet Refund / Adjustment Dialog */}
      <Dialog open={Boolean(adjustOrg)} onOpenChange={(o) => !o && setAdjustOrg(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              Audited Wallet Adjustment — {adjustOrg?.name}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3 py-2">
            <div className="space-y-1.5">
              <Label>Ledger Entry Type</Label>
              <select
                value={adjustType}
                onChange={(e) => setAdjustType(e.target.value as "refund" | "admin_adjustment")}
                className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm"
              >
                <option value="refund">Customer Refund (+Credit)</option>
                <option value="admin_adjustment">Manual Credit / Debit Adjustment (+/-)</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label>Amount ($ USD)</Label>
              <Input
                type="number"
                step="0.50"
                value={adjustAmount}
                onChange={(e) => setAdjustAmount(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Mandatory Audit Reason *</Label>
              <Input
                placeholder="e.g., SLA credit for carrier drop on ticket #1042"
                value={adjustReason}
                onChange={(e) => setAdjustReason(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAdjustOrg(null)}>
              Cancel
            </Button>
            <Button
              onClick={() => void handleSubmitAdjustment()}
              className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Commit Audited Entry
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
