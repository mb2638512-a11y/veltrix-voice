"use client";

import {
  CheckCircle2,
  Clock,
  FileText,
  Lock,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface CallRecord {
  id: number;
  name: string;
  workflow_id: number;
  agent_name: string;
  mode: string;
  direction: string;
  state: string;
  is_completed: boolean;
  duration_seconds: number;
  charge_usd: number;
  recording_permitted: boolean;
  recording_url: string | null;
  transcript: Array<{ role: string; text: string }>;
  created_at: string | null;
}

export default function CallHistoryPage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [loading, setLoading] = useState(true);
  const [recordingPolicy, setRecordingPolicy] = useState(true);
  const [retentionDays, setRetentionDays] = useState(90);
  const [analytics, setAnalytics] = useState({
    total_calls: 0,
    completed_calls: 0,
    completion_rate_pct: 0,
    average_duration_seconds: 0,
    total_duration_minutes: 0,
  });
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [selectedCall, setSelectedCall] = useState<CallRecord | null>(null);

  const loadCalls = useCallback(async () => {
    setLoading(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<{
        recording_policy_enabled: boolean;
        retention_days: number;
        analytics: typeof analytics;
        calls: CallRecord[];
      }>("/api/v1/veltrix/calls", {}, token);

      if (res.data) {
        setRecordingPolicy(res.data.recording_policy_enabled);
        setRetentionDays(res.data.retention_days);
        setAnalytics(res.data.analytics);
        setCalls(res.data.calls);
        if (res.data.calls.length > 0 && !selectedCall) {
          setSelectedCall(res.data.calls[0]);
        }
      }
    } finally {
      setLoading(false);
    }
  }, [getAccessToken, selectedCall]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadCalls();
    }
  }, [authLoading, user, loadCalls]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold">Call History, Transcripts &amp; Analytics</h1>
          <p className="text-sm text-muted-foreground">
            Inspect every inbound, outbound, and browser session with privacy-controlled recordings and per-call metering.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadCalls()}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> Refresh
          </Button>
          <Button asChild size="sm" className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400">
            <Link href="/voice-lab">Run Test Call</Link>
          </Button>
        </div>
      </div>

      {/* Analytics KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Total Calls</p>
          <p className="mt-1 text-2xl font-extrabold">{analytics.total_calls}</p>
        </div>
        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Completion Rate</p>
          <p className="mt-1 text-2xl font-extrabold text-emerald-400">
            {analytics.completion_rate_pct}%
          </p>
        </div>
        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Avg Call Duration</p>
          <p className="mt-1 text-2xl font-extrabold">{analytics.average_duration_seconds}s</p>
        </div>
        <div className="rounded-2xl border border-border/70 bg-card p-5">
          <p className="text-xs text-muted-foreground">Privacy &amp; Retention Policy</p>
          <p className="mt-1 flex items-center gap-1.5 text-sm font-bold">
            <ShieldCheck className="h-4 w-4 text-cyan-400" />
            {recordingPolicy ? "Recordings Permitted" : "Audio Redacted"} · {retentionDays}d
          </p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Call List */}
        <div className="space-y-2.5 lg:col-span-3">
          {loading ? (
            <div className="rounded-2xl border border-border/60 bg-card p-8 text-center text-sm text-muted-foreground">
              Loading call logs...
            </div>
          ) : calls.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border p-10 text-center">
              <PhoneCall className="mx-auto mb-3 h-9 w-9 text-cyan-400" />
              <h3 className="font-semibold">No calls recorded in this workspace yet</h3>
              <p className="mt-1 text-xs text-muted-foreground">
                Run a live browser call in Voice Lab or receive an inbound telephony call to see transcripts here.
              </p>
            </div>
          ) : (
            calls.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedCall(c)}
                className={`flex w-full items-center justify-between rounded-2xl border p-4 text-left transition ${
                  selectedCall?.id === c.id
                    ? "border-cyan-400 bg-cyan-500/10"
                    : "border-border/70 bg-card hover:border-cyan-500/40"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">{c.agent_name}</span>
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                      {c.direction} · {c.mode}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Run #{c.id} · {c.created_at ? new Date(c.created_at).toLocaleString() : ""}
                  </p>
                </div>
                <div className="text-right">
                  <p className="flex items-center justify-end gap-1 text-xs font-semibold">
                    <Clock className="h-3.5 w-3.5 text-cyan-400" /> {c.duration_seconds}s
                  </p>
                  <p className="mt-0.5 text-xs text-emerald-400">${c.charge_usd.toFixed(4)}</p>
                </div>
              </button>
            ))
          )}
        </div>

        {/* Transcript & Recording Drawer */}
        <div className="rounded-2xl border border-border/70 bg-card p-5 lg:col-span-2">
          {!selectedCall ? (
            <div className="py-16 text-center text-xs text-muted-foreground">
              Select a call on the left to inspect its transcript and recording status.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="border-b border-border/60 pb-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-bold">Call #{selectedCall.id} Inspector</h3>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                    <CheckCircle2 className="h-3 w-3" /> {selectedCall.state}
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Agent: {selectedCall.agent_name} · Metered: ${selectedCall.charge_usd.toFixed(4)}
                </p>
              </div>

              {/* Legal Recording Gate */}
              <div className="rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
                {!selectedCall.recording_permitted ? (
                  <p className="flex items-center gap-2 text-amber-300">
                    <Lock className="h-4 w-4 shrink-0" />
                    Call audio recording disabled by Workspace Privacy Policy.
                  </p>
                ) : selectedCall.recording_url ? (
                  <audio controls src={selectedCall.recording_url} className="w-full" />
                ) : (
                  <p className="text-muted-foreground">
                    Text/Web Speech session (no raw PSTN audio stream stored).
                  </p>
                )}
              </div>

              {/* Transcript */}
              <div>
                <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <FileText className="h-3.5 w-3.5" /> Conversation Transcript
                </p>
                <div className="max-h-96 space-y-2.5 overflow-y-auto rounded-xl bg-slate-950/60 p-3.5">
                  {selectedCall.transcript.length === 0 ? (
                    <p className="text-xs text-muted-foreground">No transcript lines stored.</p>
                  ) : (
                    selectedCall.transcript.map((line, idx) => (
                      <div key={idx} className="text-xs">
                        <span
                          className={`font-bold uppercase ${
                            line.role === "assistant" ? "text-cyan-400" : "text-amber-300"
                          }`}
                        >
                          {line.role}:{" "}
                        </span>
                        <span className="text-slate-200">{line.text}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
