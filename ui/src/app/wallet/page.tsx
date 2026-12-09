"use client";

import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CreditCard,
  Download,
  FileText,
  ShieldCheck,
  Wallet,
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

interface BillingSummary {
  wallet: {
    balance_usd: number;
    low_balance_threshold_usd: number;
    low_balance_alert_active: boolean;
    auto_stop_on_zero: boolean;
    calls_blocked_due_to_balance: boolean;
    total_topped_up_usd: number;
    total_debited_usd: number;
    total_refunded_usd: number;
  };
  pricing: {
    platform_fee_per_min_usd: number;
    markup_percent: number;
    billing_increment_seconds: number;
    standard_voice_per_min_usd: number;
  };
  usage_totals: {
    total_calls: number;
    total_billed_minutes: number;
    total_spend_usd: number;
  };
  gateways: Array<{
    id: string;
    name: string;
    configured: boolean;
    mode: string;
  }>;
  ledger: Array<{
    id: number;
    entry_type: string;
    delta_usd: number;
    balance_after_usd: number;
    description: string;
    created_at: string;
  }>;
  usage_records: Array<{
    id: number;
    agent_name: string;
    channel: string;
    duration_seconds: number;
    billed_minutes: number;
    provider_cost_usd: number;
    markup_usd: number;
    platform_fee_usd: number;
    total_charge_usd: number;
    created_at: string;
  }>;
  invoices: Array<{
    id: number;
    order_uuid: string;
    invoice_number: string;
    gateway: string;
    amount_usd: number;
    status: string;
    payment_method_summary: string | null;
    created_at: string;
  }>;
}

export default function WalletAndBillingPage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const [topupAmount, setTopupAmount] = useState("25");
  const [selectedGateway, setSelectedGateway] = useState("sandbox_instant");
  const [toppingUp, setToppingUp] = useState(false);

  const [thresholdInput, setThresholdInput] = useState("2.00");
  const [autoStop, setAutoStop] = useState(true);
  const [savingSettings, setSavingSettings] = useState(false);

  const [invoiceDetail, setInvoiceDetail] = useState<Record<string, unknown> | null>(null);

  const loadBilling = useCallback(async () => {
    setLoading(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<BillingSummary>("/api/v1/veltrix/billing/summary", {}, token);
      if (res.data) {
        setSummary(res.data);
        setThresholdInput(res.data.wallet.low_balance_threshold_usd.toFixed(2));
        setAutoStop(res.data.wallet.auto_stop_on_zero);
      }
    } finally {
      setLoading(false);
    }
  }, [getAccessToken]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadBilling();
    }
  }, [authLoading, user, loadBilling]);

  const handleTopup = async () => {
    const amountNum = Number(topupAmount);
    if (!Number.isFinite(amountNum) || amountNum < 5) {
      toast.error("Minimum top-up is $5.00 USD.");
      return;
    }
    setToppingUp(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<{
        ok: boolean;
        instant_settled: boolean;
        checkout_url?: string;
        invoice_number: string;
        balance_usd: number;
      }>(
        "/api/v1/veltrix/billing/topup",
        {
          method: "POST",
          body: JSON.stringify({
            amount_usd: amountNum,
            gateway: selectedGateway,
          }),
        },
        token
      );
      if (res.error || !res.data) {
        toast.error(res.error || "Top-up failed");
        return;
      }
      if (!res.data.instant_settled && res.data.checkout_url) {
        window.location.href = res.data.checkout_url;
        return;
      }
      toast.success(
        `Added $${amountNum.toFixed(2)} USD (${res.data.invoice_number}). New balance: $${res.data.balance_usd.toFixed(2)}`
      );
      window.dispatchEvent(new Event("veltrix-wallet-updated"));
      await loadBilling();
    } finally {
      setToppingUp(false);
    }
  };

  const handleSaveThreshold = async () => {
    setSavingSettings(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch(
        "/api/v1/veltrix/billing/settings",
        {
          method: "PATCH",
          body: JSON.stringify({
            low_balance_threshold_usd: Number(thresholdInput),
            auto_stop_on_zero: autoStop,
          }),
        },
        token
      );
      if (res.error) {
        toast.error(res.error);
        return;
      }
      toast.success("Wallet safety thresholds updated");
      window.dispatchEvent(new Event("veltrix-wallet-updated"));
      await loadBilling();
    } finally {
      setSavingSettings(false);
    }
  };

  const handleDownloadCsv = async () => {
    const token = await getAccessToken();
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const resp = await fetch("/api/v1/veltrix/billing/usage-report.csv", { headers });
    if (!resp.ok) {
      toast.error("Failed to download usage CSV report");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `veltrix-usage-report-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleOpenInvoice = async (orderUuid: string) => {
    const token = await getAccessToken();
    const res = await veltrixFetch<Record<string, unknown>>(
      `/api/v1/veltrix/billing/invoices/${orderUuid}`,
      {},
      token
    );
    if (res.data) {
      setInvoiceDetail(res.data);
    }
  };

  if (loading || !summary) {
    return (
      <div className="p-8 text-sm text-muted-foreground">
        Loading prepaid wallet and metered billing ledger...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold">Prepaid Wallet &amp; Pay-As-You-Go Billing</h1>
          <p className="text-sm text-muted-foreground">
            Gateway-agnostic wallet top-ups, immutable double-checked ledger, itemized usage metering, and downloadable CSV reports.
          </p>
        </div>
        <Button variant="outline" onClick={() => void handleDownloadCsv()}>
          <Download className="mr-1.5 h-4 w-4" /> Download Usage CSV
        </Button>
      </div>

      {summary.wallet.calls_blocked_due_to_balance && (
        <div className="flex items-center gap-3 rounded-xl border border-red-500/40 bg-red-950/40 p-4 text-xs text-red-200">
          <AlertTriangle className="h-5 w-5 shrink-0 text-red-400" />
          New paid calls are paused because your prepaid wallet balance is exhausted. Top up below to resume automated voice calls immediately.
        </div>
      )}

      {/* Top KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-emerald-500/30 bg-emerald-950/20 p-5">
          <p className="flex items-center justify-between text-xs text-emerald-200">
            <span>Available Balance</span>
            <Wallet className="h-4 w-4 text-emerald-400" />
          </p>
          <p className="mt-2 text-3xl font-extrabold text-emerald-300">
            ${summary.wallet.balance_usd.toFixed(2)}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Total topped up: ${summary.wallet.total_topped_up_usd.toFixed(2)}
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Metered Voice Spend</p>
          <p className="mt-2 text-3xl font-extrabold">
            ${summary.usage_totals.total_spend_usd.toFixed(3)}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {summary.usage_totals.total_billed_minutes.toFixed(2)} mins across{" "}
            {summary.usage_totals.total_calls} calls
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Standard Telephony Rate</p>
          <p className="mt-2 text-3xl font-extrabold text-cyan-300">
            ${summary.pricing.standard_voice_per_min_usd.toFixed(3)}
            <span className="text-xs font-normal text-muted-foreground">/min</span>
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {summary.pricing.billing_increment_seconds}s billing increments ·{" "}
            {summary.pricing.markup_percent}% markup
          </p>
        </div>

        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">PCI &amp; Card Security</p>
          <p className="mt-2 flex items-center gap-1.5 text-sm font-bold text-emerald-300">
            <ShieldCheck className="h-4 w-4" /> Zero Raw Card Storage
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Tokenized hosted checkout &amp; HMAC-verified webhooks only.
          </p>
        </div>
      </div>

      {/* Top-Up & Safety Controls */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6 lg:col-span-2">
          <h2 className="flex items-center gap-2 text-lg font-bold">
            <CreditCard className="h-5 w-5 text-cyan-400" />
            Add Prepaid Funds to Wallet
          </h2>
          <div className="flex flex-wrap gap-2">
            {["10", "25", "50", "100", "250"].map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setTopupAmount(preset)}
                className={`rounded-xl border px-4 py-2 text-xs font-bold transition ${
                  topupAmount === preset
                    ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                    : "border-border/70 bg-background/50 hover:border-cyan-500/40"
                }`}
              >
                +${preset} USD
              </button>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label>Custom Amount (USD, min $5)</Label>
              <Input
                type="number"
                min={5}
                step={1}
                value={topupAmount}
                onChange={(e) => setTopupAmount(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Payment Gateway Adapter</Label>
              <select
                value={selectedGateway}
                onChange={(e) => setSelectedGateway(e.target.value)}
                className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm"
              >
                {summary.gateways.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} ({g.configured ? "Active" : "Needs API Key"})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <Button
            disabled={toppingUp}
            onClick={() => void handleTopup()}
            className="bg-cyan-500 font-bold text-slate-950 hover:bg-cyan-400"
          >
            {toppingUp ? "Processing Top-Up..." : `Fund Wallet +$${Number(topupAmount || 0).toFixed(2)} USD`}
          </Button>
        </div>

        <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-6">
          <h2 className="text-lg font-bold">Balance Safeguards</h2>
          <div className="space-y-1.5">
            <Label>Low-Balance Alert Threshold ($ USD)</Label>
            <Input
              type="number"
              step="0.50"
              value={thresholdInput}
              onChange={(e) => setThresholdInput(e.target.value)}
            />
          </div>
          <label className="flex items-center justify-between rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
            <span>Auto-stop paid calls when balance hits $0</span>
            <input
              type="checkbox"
              checked={autoStop}
              onChange={(e) => setAutoStop(e.target.checked)}
            />
          </label>
          <Button
            variant="outline"
            disabled={savingSettings}
            onClick={() => void handleSaveThreshold()}
            className="w-full"
          >
            {savingSettings ? "Saving..." : "Save Safeguards"}
          </Button>
        </div>
      </div>

      {/* Immutable Ledger & Invoices */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="overflow-hidden rounded-2xl border border-border/70 bg-card lg:col-span-2">
          <div className="border-b border-border/60 px-5 py-4">
            <h3 className="font-bold">Immutable Financial Transaction Ledger</h3>
            <p className="text-xs text-muted-foreground">
              Protected by PostgreSQL immutability trigger (`veltrix_ledger_immutable_trg`) &amp; idempotency keys.
            </p>
          </div>
          <div className="max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border/60 bg-muted/40 text-[11px] uppercase text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Description</th>
                  <th className="px-4 py-2.5 text-right">Delta</th>
                  <th className="px-4 py-2.5 text-right">Balance After</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {summary.ledger.map((row) => (
                  <tr key={row.id}>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 font-medium capitalize">
                        {row.delta_usd >= 0 ? (
                          <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <ArrowUpRight className="h-3.5 w-3.5 text-amber-400" />
                        )}
                        {row.entry_type.replace("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted-foreground">{row.description}</td>
                    <td
                      className={`px-4 py-3 text-right font-mono font-semibold ${
                        row.delta_usd >= 0 ? "text-emerald-400" : "text-amber-300"
                      }`}
                    >
                      {row.delta_usd >= 0 ? "+" : ""}
                      ${row.delta_usd.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono">
                      ${row.balance_after_usd.toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Invoices */}
        <div className="overflow-hidden rounded-2xl border border-border/70 bg-card">
          <div className="border-b border-border/60 px-5 py-4">
            <h3 className="font-bold">Invoices &amp; Top-Up Orders</h3>
          </div>
          <div className="divide-y divide-border/50">
            {summary.invoices.length === 0 ? (
              <div className="p-6 text-center text-xs text-muted-foreground">
                Top up your wallet to generate itemized invoices.
              </div>
            ) : (
              summary.invoices.map((inv) => (
                <div key={inv.id} className="flex items-center justify-between px-4 py-3 text-xs">
                  <div>
                    <p className="font-semibold">{inv.invoice_number}</p>
                    <p className="text-[11px] text-muted-foreground">
                      ${inv.amount_usd.toFixed(2)} · {inv.status}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void handleOpenInvoice(inv.order_uuid)}
                  >
                    <FileText className="mr-1 h-3.5 w-3.5" /> View
                  </Button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Invoice Modal */}
      <Dialog open={Boolean(invoiceDetail)} onOpenChange={(o) => !o && setInvoiceDetail(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              VELTRIX Tax/Billing Invoice — {String(invoiceDetail?.invoice_number || "")}
            </DialogTitle>
          </DialogHeader>
          {invoiceDetail && (
            <div className="space-y-2 rounded-xl border border-border/70 bg-background/50 p-4 text-xs">
              <p>
                <strong>Issuer:</strong> VELTRIX AI Inc. (billing@veltrix.ai)
              </p>
              <p>
                <strong>Workspace:</strong> {String(invoiceDetail.workspace_name)}
              </p>
              <p>
                <strong>Amount Paid:</strong> ${Number(invoiceDetail.amount_usd || 0).toFixed(2)} USD
              </p>
              <p>
                <strong>Gateway:</strong> {String(invoiceDetail.gateway)} (
                {String(invoiceDetail.payment_method_summary || "Tokenized")})
              </p>
              <p>
                <strong>Status:</strong> {String(invoiceDetail.status).toUpperCase()}
              </p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => window.print()}>
              Print Invoice
            </Button>
            <Button onClick={() => setInvoiceDetail(null)}>Close</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
