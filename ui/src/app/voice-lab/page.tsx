"use client";

import {
  Activity,
  Bot,
  Headphones,
  Mic,
  PhoneOff,
  Play,
  Radio,
  Send,
  Volume2,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface AgentOption {
  id: number;
  name: string;
  business_type: string;
  language: string;
  voice_id: string;
}

interface TurnEntry {
  role: "assistant" | "user";
  text: string;
  intent?: string;
  latency_ms?: number;
  sources?: string[];
}

function VoiceLabInner() {
  const searchParams = useSearchParams();
  const initialAgentId = searchParams.get("agentId");
  const { user, loading: authLoading, getAccessToken } = useAuth();

  const [agents, setAgents] = useState<AgentOption[]>([]);
  const [selectedAgentId, setSelectedAgentId] = useState<number | null>(
    initialAgentId ? Number(initialAgentId) : null
  );
  const [runId, setRunId] = useState<number | null>(null);
  const [language, setLanguage] = useState("en-US");
  const [speechEnabled, setSpeechEnabled] = useState(true);
  const [billSession, setBillSession] = useState(true);
  const [isListening, setIsListening] = useState(false);
  const [sending, setSending] = useState(false);
  const [inputText, setInputText] = useState("");
  const [turns, setTurns] = useState<TurnEntry[]>([]);
  const [livekitInfo, setLivekitInfo] = useState<{
    configured: boolean;
    transport_mode: string;
    ws_url?: string;
  } | null>(null);
  const startTimeRef = useRef<number | null>(null);

  const loadAgents = useCallback(async () => {
    const token = await getAccessToken();
    const res = await veltrixFetch<{ agents: AgentOption[] }>("/api/v1/veltrix/agents", {}, token);
    if (res.data?.agents) {
      setAgents(res.data.agents);
      if (!selectedAgentId && res.data.agents.length > 0) {
        setSelectedAgentId(res.data.agents[0].id);
      }
    }
  }, [getAccessToken, selectedAgentId]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadAgents();
    }
  }, [authLoading, user, loadAgents]);

  const speak = (text: string, langCode = language) => {
    if (!speechEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = langCode;
      window.speechSynthesis.speak(u);
    } catch {
      // ignore browser restrictions
    }
  };

  const handleStartCall = async () => {
    if (!selectedAgentId) {
      toast.error("Please select or create a voice agent first.");
      return;
    }
    const token = await getAccessToken();
    const res = await veltrixFetch<{
      workflow_run_id: number;
      greeting: string;
      language: string;
      livekit: { configured: boolean; transport_mode: string; ws_url?: string };
    }>(`/api/v1/veltrix/agents/${selectedAgentId}/browser-test/start`, { method: "POST" }, token);

    if (res.error || !res.data) {
      toast.error(res.error || "Unable to start browser voice session");
      return;
    }

    startTimeRef.current = Date.now();
    setRunId(res.data.workflow_run_id);
    setLanguage(res.data.language || "en-US");
    setLivekitInfo(res.data.livekit);
    setTurns([{ role: "assistant", text: res.data.greeting, intent: "greeting" }]);
    speak(res.data.greeting, res.data.language);
  };

  const handleSendTurn = async (textOverride?: string) => {
    const msg = (textOverride ?? inputText).trim();
    if (!msg || !selectedAgentId || !runId) return;
    setInputText("");
    setSending(true);
    const nextHistory = [...turns, { role: "user" as const, text: msg }];
    setTurns(nextHistory);

    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<{
        reply: string;
        detected_intent: string;
        latency_ms: number;
        matched_knowledge_sources: string[];
      }>(
        `/api/v1/veltrix/agents/${selectedAgentId}/browser-test/turn`,
        {
          method: "POST",
          body: JSON.stringify({
            message: msg,
            history: turns.map((t) => ({ role: t.role, content: t.text })),
            workflow_run_id: runId,
          }),
        },
        token
      );
      if (res.error || !res.data) {
        toast.error(res.error || "Turn failed");
        return;
      }
      setTurns((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.data!.reply,
          intent: res.data!.detected_intent,
          latency_ms: res.data!.latency_ms,
          sources: res.data!.matched_knowledge_sources,
        },
      ]);
      speak(res.data.reply);
    } finally {
      setSending(false);
    }
  };

  const handleEndAndSaveCall = async () => {
    if (!selectedAgentId || !runId) return;
    const elapsedSec = startTimeRef.current
      ? Math.max(6, (Date.now() - startTimeRef.current) / 1000)
      : 15;

    const token = await getAccessToken();
    const res = await veltrixFetch<{
      ok: boolean;
      usage?: { billed_minutes: number; total_charge_usd: number } | null;
    }>(
      `/api/v1/veltrix/agents/${selectedAgentId}/browser-test/complete`,
      {
        method: "POST",
        body: JSON.stringify({
          workflow_run_id: runId,
          duration_seconds: elapsedSec,
          transcript: turns.map((t) => ({ role: t.role, text: t.text })),
          bill_to_wallet: billSession,
        }),
      },
      token
    );

    if (res.error) {
      toast.error(res.error);
      return;
    }
    if (res.data?.usage) {
      toast.success(
        `Session saved to Call History (${res.data.usage.billed_minutes.toFixed(2)} min · $${res.data.usage.total_charge_usd.toFixed(4)} metered).`
      );
    } else {
      toast.success("Sandbox session saved to Call History.");
    }
    setRunId(null);
    window.dispatchEvent(new Event("veltrix-wallet-updated"));
  };

  const handleMicCapture = () => {
    if (typeof window === "undefined") return;
    type BrowserRecInstance = {
      lang: string;
      interimResults: boolean;
      onresult: ((ev: { results?: ArrayLike<ArrayLike<{ transcript?: string }>> }) => void) | null;
      onerror: (() => void) | null;
      onend: (() => void) | null;
      start: () => void;
    };
    const w = window as unknown as {
      SpeechRecognition?: new () => BrowserRecInstance;
      webkitSpeechRecognition?: new () => BrowserRecInstance;
    };
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;

    if (!SR) {
      toast.info("Web Speech API microphone recognition not supported in this browser; type below.");
      return;
    }
    const rec = new SR();
    rec.lang = language;
    rec.interimResults = false;
    setIsListening(true);
    rec.onresult = (e) => {
      const t = e.results?.[0]?.[0]?.transcript || "";
      setIsListening(false);
      if (t) void handleSendTurn(t);
    };
    rec.onerror = () => setIsListening(false);
    rec.onend = () => setIsListening(false);
    rec.start();
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <Headphones className="h-6 w-6 text-cyan-400" />
            Browser Voice Lab
          </h1>
          <p className="text-sm text-muted-foreground">
            Test any voice agent live in your browser with microphone speech, Knowledge Base grounding, and call metering inspection.
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link href="/calls">View Saved Call Logs</Link>
        </Button>
      </div>

      {agents.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center">
          <Bot className="mx-auto mb-3 h-10 w-10 text-cyan-400" />
          <h3 className="font-semibold">No voice agents available to test yet</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            Launch the 8-step setup wizard to build your first AI voice receptionist.
          </p>
          <Button asChild className="mt-4 bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400">
            <Link href="/setup">Open 8-Step Setup Wizard</Link>
          </Button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Left Controls */}
          <div className="space-y-4 rounded-2xl border border-border/70 bg-card p-5">
            <div className="space-y-2">
              <Label>Select Voice Agent</Label>
              <select
                value={selectedAgentId ?? ""}
                disabled={Boolean(runId)}
                onChange={(e) => setSelectedAgentId(Number(e.target.value))}
                className="w-full rounded-xl border border-border bg-background px-3 py-2.5 text-sm"
              >
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.language})
                  </option>
                ))}
              </select>
            </div>

            <label className="flex items-center justify-between rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
              <span>Spoken Browser TTS Audio</span>
              <input
                type="checkbox"
                checked={speechEnabled}
                onChange={(e) => setSpeechEnabled(e.target.checked)}
              />
            </label>

            <label className="flex items-center justify-between rounded-xl border border-border/60 bg-background/50 p-3 text-xs">
              <span>Record Metered Usage to Wallet</span>
              <input
                type="checkbox"
                checked={billSession}
                onChange={(e) => setBillSession(e.target.checked)}
              />
            </label>

            {!runId ? (
              <Button
                onClick={() => void handleStartCall()}
                className="w-full gap-2 bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
              >
                <Play className="h-4 w-4" /> Start Live Browser Call
              </Button>
            ) : (
              <Button
                variant="destructive"
                onClick={() => void handleEndAndSaveCall()}
                className="w-full gap-2"
              >
                <PhoneOff className="h-4 w-4" /> Hang Up &amp; Save Transcript
              </Button>
            )}

            {livekitInfo && (
              <div className="rounded-xl border border-border/60 bg-background/40 p-3 text-[11px] text-muted-foreground">
                <p className="flex items-center gap-1.5 font-semibold text-foreground">
                  <Radio className="h-3.5 w-3.5 text-cyan-400" />
                  Transport: {livekitInfo.configured ? "LiveKit SFU Ready" : "Browser Web Speech + Pipecat SmallWebRTC"}
                </p>
                <p className="mt-1">
                  {livekitInfo.configured
                    ? `Connected cluster: ${livekitInfo.ws_url}`
                    : "Configure LIVEKIT_URL & keys in server env to enable external LiveKit SFU rooms."}
                </p>
              </div>
            )}
          </div>

          {/* Right Live Conversation Console */}
          <div className="flex flex-col rounded-2xl border border-border/70 bg-card p-5 lg:col-span-2">
            <div className="mb-3 flex items-center justify-between border-b border-border/60 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Activity className={`h-4 w-4 ${runId ? "animate-pulse text-emerald-400" : "text-muted-foreground"}`} />
                {runId ? `Live Session #${runId}` : "Ready to start session"}
              </div>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setSpeechEnabled((v) => !v)}
              >
                <Volume2 className="mr-1 h-4 w-4" />
                {speechEnabled ? "Voice On" : "Muted"}
              </Button>
            </div>

            <div className="h-96 flex-1 space-y-3 overflow-y-auto rounded-xl bg-slate-950/60 p-4">
              {turns.length === 0 ? (
                <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
                  Click &ldquo;Start Live Browser Call&rdquo; to hear your agent&apos;s greeting and speak with it.
                </div>
              ) : (
                turns.map((t, idx) => (
                  <div
                    key={idx}
                    className={`flex ${t.role === "user" ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[82%] rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                        t.role === "user"
                          ? "bg-cyan-500 font-medium text-slate-950"
                          : "border border-white/10 bg-slate-900 text-slate-100"
                      }`}
                    >
                      <p>{t.text}</p>
                      {t.role === "assistant" && (t.intent || t.latency_ms) && (
                        <div className="mt-2 flex flex-wrap gap-2 border-t border-white/10 pt-1.5 text-[10px] text-cyan-300/80">
                          {t.intent && <span>Intent: {t.intent}</span>}
                          {t.latency_ms !== undefined && <span>Latency: {t.latency_ms}ms</span>}
                          {t.sources && t.sources.length > 0 && (
                            <span>KB Grounded: {t.sources.join(", ")}</span>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="mt-4 flex gap-2">
              <Button
                type="button"
                disabled={!runId || sending}
                variant={isListening ? "destructive" : "secondary"}
                onClick={handleMicCapture}
                className="shrink-0 gap-1.5"
              >
                <Mic className="h-4 w-4" />
                {isListening ? "Listening..." : "Push to Talk"}
              </Button>
              <Input
                disabled={!runId || sending}
                placeholder={
                  runId
                    ? "Speak via mic or type a caller question..."
                    : "Start the live browser call first..."
                }
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void handleSendTurn();
                  }
                }}
              />
              <Button
                type="button"
                disabled={!runId || sending || !inputText.trim()}
                onClick={() => void handleSendTurn()}
              >
                <Send className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function VoiceLabPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading Voice Lab...</div>}>
      <VoiceLabInner />
    </Suspense>
  );
}
