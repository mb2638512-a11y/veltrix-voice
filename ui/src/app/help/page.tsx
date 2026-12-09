"use client";

import {
  BookOpen,
  CheckCircle2,
  CreditCard,
  Headphones,
  KeyRound,
  Phone,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import React from "react";

import { Button } from "@/components/ui/button";

const GUIDES = [
  {
    icon: Sparkles,
    title: "1. Launch Your First Agent in 8 Guided Steps",
    body: "Open the 8-Step Setup Wizard, pick your industry (Clinic, Hotel, Restaurant, Academy, Real Estate, or General Business), review the pre-filled greeting and FAQs, test your assistant live in your browser, and publish.",
    href: "/setup",
    cta: "Open 8-Step Wizard",
  },
  {
    icon: Headphones,
    title: "2. Browser Voice Testing Before Connecting Telephony",
    body: "Use Browser Voice Lab to speak with your agent over Web Speech / SmallWebRTC, verify FAQ document grounding, inspect response latency, and record sandbox call transcripts—no phone carrier required.",
    href: "/voice-lab",
    cta: "Open Voice Lab",
  },
  {
    icon: Phone,
    title: "3. Connect Twilio, Telnyx, Vonage, Plivo, or SIP Trunks",
    body: "In Telephony Providers, enter your carrier credentials (stored encrypted server-side and masked on read). Provision or import an E.164 phone number and bind it to your voice agent for inbound & outbound PSTN calls.",
    href: "/telephony-configurations",
    cta: "Configure Telephony",
  },
  {
    icon: KeyRound,
    title: "4. Bring Your Own AI, STT & TTS Provider Keys (Optional)",
    body: "Connect OpenAI, Anthropic, Groq, Gemini, Deepgram, ElevenLabs, or Cartesia in Provider Keys & AI Models. Secrets are encrypted at rest and never exposed in browser payloads.",
    href: "/provider-connections",
    cta: "Manage Provider Keys",
  },
  {
    icon: CreditCard,
    title: "5. How Prepaid Wallet & Pay-As-You-Go Metering Work",
    body: "New workspaces receive $5.00 starter credit. Calls are metered in 6-second increments based on actual LLM + STT + TTS + carrier rates plus platform markup. When your wallet hits $0, paid calls pause automatically so you never get surprise bills.",
    href: "/wallet",
    cta: "View Wallet & Billing",
  },
  {
    icon: ShieldCheck,
    title: "6. Multi-Tenant Privacy, Recording Consent & RBAC",
    body: "Configure two-party recording permissions, automatic PII phone redaction, retention windows, and team roles (Owner, Admin, Operator, Billing, Viewer) in Workspace Settings.",
    href: "/workspace-settings",
    cta: "Workspace Settings",
  },
];

export default function HelpCenterPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-8 p-6 lg:p-8">
      <div className="rounded-3xl border border-cyan-500/30 bg-gradient-to-r from-cyan-950/50 via-slate-900 to-indigo-950/50 p-7">
        <div className="inline-flex items-center gap-2 rounded-full bg-cyan-500/15 px-3 py-1 text-xs font-semibold text-cyan-300">
          <BookOpen className="h-3.5 w-3.5" />
          VELTRIX AI Setup &amp; Operations Guide
        </div>
        <h1 className="mt-3 text-2xl font-extrabold sm:text-3xl">
          Help Center &amp; Non-Technical Setup Guidance
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Everything your team needs to configure voice receptionists, upload business FAQs, connect telephony trunks, and manage pay-as-you-go billing safely.
        </p>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        {GUIDES.map((g) => (
          <div
            key={g.title}
            className="flex flex-col justify-between rounded-2xl border border-border/70 bg-card p-6"
          >
            <div>
              <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-cyan-500/10 text-cyan-400">
                <g.icon className="h-5 w-5" />
              </div>
              <h2 className="font-bold">{g.title}</h2>
              <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{g.body}</p>
            </div>
            <div className="mt-5">
              <Button asChild size="sm" variant="outline">
                <Link href={g.href}>{g.cta}</Link>
              </Button>
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-border/70 bg-card p-6">
        <h3 className="text-lg font-bold">Provider Credentials Checklist for Live Production PSTN</h3>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 text-xs">
          {[
            "LLM Reasoning: OPENAI_API_KEY, ANTHROPIC_API_KEY, or GROQ_API_KEY",
            "Speech-to-Text (STT): DEEPGRAM_API_KEY or Cartesia / OpenAI Realtime",
            "Text-to-Speech (TTS): ELEVENLABS_API_KEY, CARTESIA_API_KEY, or OpenAI TTS",
            "PSTN Telephony: Twilio Account SID + Auth Token, Telnyx API Key, Vonage, or SIP Trunk",
            "Optional LiveKit SFU Cluster: LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET",
            "Hosted Card Payments: STRIPE_SECRET_KEY + STRIPE_WEBHOOK_SECRET (or Custom HMAC Gateway)",
          ].map((item) => (
            <div key={item} className="flex items-start gap-2 rounded-xl bg-background/50 p-3">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              <span>{item}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
