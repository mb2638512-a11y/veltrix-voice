import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Globe2,
  GraduationCap,
  Headphones,
  Home as HomeIcon,
  Lock,
  PhoneCall,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  Utensils,
  Wallet,
  Workflow,
  Zap,
} from "lucide-react";
import Link from "next/link";

import { BrandLogo } from "@/components/BrandLogo";
import { Button } from "@/components/ui/button";
import { getServerUser } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

const TEMPLATES = [
  {
    name: "Medical & Dental Clinics",
    desc: "24/7 patient scheduling, specialty routing, clinic hours & insurance FAQs.",
    icon: Stethoscope,
  },
  {
    name: "Hotels & Hospitality",
    desc: "Multilingual room bookings, VIP guest services, check-in & shuttle inquiries.",
    icon: Building2,
  },
  {
    name: "Restaurants & Dining",
    desc: "Table reservations, allergy & dietary guidance, catering & rush-hour reception.",
    icon: Utensils,
  },
  {
    name: "Academies & Education",
    desc: "Admissions counseling, batch schedules, fee plans & campus tour booking.",
    icon: GraduationCap,
  },
  {
    name: "Real Estate & Property",
    desc: "Instant buyer/tenant qualification, budget screening & viewing appointments.",
    icon: HomeIcon,
  },
  {
    name: "General Business Reception",
    desc: "Inbound receptionist, FAQ knowledge base, lead capture & CRM sync.",
    icon: Sparkles,
  },
];

const SETUP_STEPS = [
  "1. Select Business Type",
  "2. Enter Business Details",
  "3. Pick Language & Voice",
  "4. Define AI Instructions",
  "5. Upload FAQs & Docs",
  "6. Test Live in Browser",
  "7. Connect Phone Number",
  "8. Review Rates & Activate",
];

export default async function LandingPage() {
  let isSignedIn = false;
  try {
    const user = await getServerUser();
    isSignedIn = Boolean(user);
  } catch {
    isSignedIn = false;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-50 border-b border-white/10 bg-slate-950/85 backdrop-blur-lg">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <Link href="/">
            <BrandLogo inverse className="h-8" />
          </Link>
          <nav className="hidden items-center gap-8 text-sm text-slate-300 md:flex">
            <a href="#templates" className="hover:text-white">
              Industry Templates
            </a>
            <a href="#how-it-works" className="hover:text-white">
              8-Step Setup
            </a>
            <a href="#pricing" className="hover:text-white">
              Pay-As-You-Go Pricing
            </a>
            <a href="#security" className="hover:text-white">
              Enterprise Security
            </a>
          </nav>
          <div className="flex items-center gap-3">
            {isSignedIn ? (
              <Button asChild className="bg-cyan-500 text-slate-950 hover:bg-cyan-400">
                <Link href="/dashboard">
                  Open Dashboard <ArrowRight className="ml-1.5 h-4 w-4" />
                </Link>
              </Button>
            ) : (
              <>
                <Button variant="ghost" asChild className="text-slate-200 hover:text-white">
                  <Link href="/auth/login">Sign In</Link>
                </Button>
                <Button asChild className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400">
                  <Link href="/auth/signup">
                    Start Free ($5 Credit) <ArrowRight className="ml-1.5 h-4 w-4" />
                  </Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-white/10 py-20 lg:py-28">
        <div
          aria-hidden
          className="pointer-events-none absolute left-1/2 top-0 h-[34rem] w-[62rem] -translate-x-1/2 rounded-full opacity-25 blur-3xl"
          style={{
            background: "radial-gradient(circle, #06b6d4 0%, #4f46e5 48%, transparent 72%)",
          }}
        />
        <div className="relative mx-auto max-w-6xl px-6 text-center">
          <div className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-4 py-1.5 text-xs font-semibold tracking-wider text-cyan-300 uppercase">
            <Zap className="h-3.5 w-3.5" /> Multi-Tenant AI Voice Automation Platform
          </div>
          <h1 className="mx-auto max-w-4xl text-4xl font-extrabold tracking-tight text-white sm:text-6xl">
            Human-Grade AI Phone &amp; WebRTC Agents—Live in{" "}
            <span className="bg-gradient-to-r from-cyan-400 via-sky-400 to-indigo-400 bg-clip-text text-transparent">
              Under 5 Minutes
            </span>
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-slate-300">
            Configure multilingual AI voice receptionists, connect Twilio, Telnyx, Vonage, Plivo, SIP or LiveKit, test directly in your browser, and pay strictly per second of usage.
          </p>

          <div className="mt-9 flex flex-wrap items-center justify-center gap-4">
            <Button
              size="lg"
              asChild
              className="h-12 bg-cyan-500 px-7 text-base font-bold text-slate-950 hover:bg-cyan-400"
            >
              <Link href={isSignedIn ? "/setup" : "/auth/signup"}>
                Launch Guided 8-Step Builder <ArrowRight className="ml-2 h-4 w-4" />
              </Link>
            </Button>
            <Button
              size="lg"
              variant="outline"
              asChild
              className="h-12 border-white/20 bg-white/5 px-7 text-base text-white hover:bg-white/10"
            >
              <a href="#pricing">Inspect Metered Rates</a>
            </Button>
          </div>

          {/* Metrics Strip */}
          <div className="mx-auto mt-14 grid max-w-4xl grid-cols-2 gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-6 sm:grid-cols-4">
            <div>
              <p className="text-2xl font-bold text-cyan-400">&lt; 480ms</p>
              <p className="mt-1 text-xs text-slate-400">Turn-to-Turn Voice Latency</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-white">8+ Languages</p>
              <p className="mt-1 text-xs text-slate-400">English, Arabic, Urdu, Spanish &amp; more</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-emerald-400">$0 / mo</p>
              <p className="mt-1 text-xs text-slate-400">No Seat Fees — Pure Pay-As-You-Go</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-indigo-400">100% Isolated</p>
              <p className="mt-1 text-xs text-slate-400">Multi-Tenant Workspace &amp; Ledger</p>
            </div>
          </div>
        </div>
      </section>

      {/* Industry Templates */}
      <section id="templates" className="mx-auto max-w-7xl px-6 py-20">
        <div className="mb-12 text-center">
          <h2 className="text-3xl font-bold text-white">Ready-to-Deploy Business Templates</h2>
          <p className="mt-2 text-slate-400">
            Pre-engineered prompts, conversation flows, and lead extraction variables for six core industries.
          </p>
        </div>
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {TEMPLATES.map((tpl) => {
            const Icon = tpl.icon;
            return (
              <div
                key={tpl.name}
                className="rounded-2xl border border-white/10 bg-slate-900/60 p-6 transition hover:border-cyan-500/40"
              >
                <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="text-lg font-semibold text-white">{tpl.name}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{tpl.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* 8-Step No-Code Guided Setup */}
      <section id="how-it-works" className="border-y border-white/10 bg-slate-900/40 py-20">
        <div className="mx-auto max-w-6xl px-6">
          <div className="mb-12 text-center">
            <h2 className="text-3xl font-bold text-white">Zero-Code 8-Step Guided Setup</h2>
            <p className="mt-2 text-slate-400">
              Non-technical teams go from signup to browser voice testing and phone activation without writing a single line of code.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {SETUP_STEPS.map((s) => (
              <div
                key={s}
                className="flex items-center gap-3 rounded-xl border border-white/10 bg-slate-950/80 px-4 py-4 text-sm font-medium text-slate-200"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0 text-cyan-400" />
                <span>{s}</span>
              </div>
            ))}
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-3">
            <div className="rounded-2xl border border-white/10 bg-slate-950 p-6">
              <Workflow className="mb-3 h-6 w-6 text-cyan-400" />
              <h3 className="font-semibold text-white">Visual Conversation Builder</h3>
              <p className="mt-1.5 text-sm text-slate-400">
                Inspect and customize multi-node call flows, tool calls, webhooks, and human call transfers visually on an interactive React Flow canvas.
              </p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-slate-950 p-6">
              <Headphones className="mb-3 h-6 w-6 text-emerald-400" />
              <h3 className="font-semibold text-white">Browser Voice Testing</h3>
              <p className="mt-1.5 text-sm text-slate-400">
                Speak with your AI assistant directly inside your browser using microphone speech recognition, live audio synthesis, or WebRTC before connecting PSTN numbers.
              </p>
            </div>
            <div className="rounded-2xl border border-white/10 bg-slate-950 p-6">
              <PhoneCall className="mb-3 h-6 w-6 text-indigo-400" />
              <h3 className="font-semibold text-white">Global Telephony &amp; SIP</h3>
              <p className="mt-1.5 text-sm text-slate-400">
                Bring your own Twilio, Telnyx, Vonage, Plivo, Exotel, Cloudonix, Asterisk ARI, or LiveKit SIP trunks with inbound &amp; outbound campaign support.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Transparent Pay-As-You-Go Pricing */}
      <section id="pricing" className="mx-auto max-w-6xl px-6 py-20">
        <div className="mb-12 text-center">
          <h2 className="text-3xl font-bold text-white">Transparent Pay-As-You-Go Pricing</h2>
          <p className="mt-2 text-slate-400">
            Top up your prepaid workspace wallet anytime. Metered in 6-second increments with immutable ledger receipts and downloadable CSV reports.
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-2xl border border-white/10 bg-slate-900/60 p-7">
            <p className="text-xs font-bold tracking-wider text-emerald-400 uppercase">
              Economy Voice Stack
            </p>
            <div className="mt-3 flex items-baseline gap-1">
              <span className="text-4xl font-extrabold text-white">$0.084</span>
              <span className="text-sm text-slate-400">/ minute</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              Groq LPU + Deepgram Nova-3 STT + Deepgram Aura TTS + Telnyx SIP
            </p>
            <ul className="mt-6 space-y-2.5 text-sm text-slate-300">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" /> $5.00 Free Starter Credit
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" /> 6-Second Billing Increments
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" /> Unlimited Agents &amp; FAQs
              </li>
            </ul>
          </div>

          <div className="relative rounded-2xl border-2 border-cyan-400 bg-slate-900 p-7 shadow-2xl shadow-cyan-950/40">
            <span className="absolute -top-3 right-6 rounded-full bg-cyan-400 px-3 py-0.5 text-xs font-bold text-slate-950">
              MOST POPULAR
            </span>
            <p className="text-xs font-bold tracking-wider text-cyan-400 uppercase">
              Standard Executive Voice
            </p>
            <div className="mt-3 flex items-baseline gap-1">
              <span className="text-4xl font-extrabold text-white">$0.145</span>
              <span className="text-sm text-slate-400">/ minute</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              OpenAI GPT-4.1 + Deepgram Nova-3 + ElevenLabs Flash v2.5 + Twilio Voice
            </p>
            <ul className="mt-6 space-y-2.5 text-sm text-slate-200">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-cyan-400" /> Ultra-Realistic Multilingual Voices
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-cyan-400" /> Automatic Low-Balance Alerts &amp; Hard Cap
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-cyan-400" /> Full Transcripts, CRM &amp; Invoices
              </li>
            </ul>
            <Button
              asChild
              className="mt-7 w-full bg-cyan-500 font-bold text-slate-950 hover:bg-cyan-400"
            >
              <Link href={isSignedIn ? "/wallet" : "/auth/signup"}>
                Create Prepaid Workspace
              </Link>
            </Button>
          </div>

          <div className="rounded-2xl border border-white/10 bg-slate-900/60 p-7">
            <p className="text-xs font-bold tracking-wider text-indigo-400 uppercase">
              Enterprise &amp; BYOK
            </p>
            <div className="mt-3 flex items-baseline gap-1">
              <span className="text-4xl font-extrabold text-white">$0.025</span>
              <span className="text-sm text-slate-400">/ min platform fee</span>
            </div>
            <p className="mt-2 text-xs text-slate-400">
              Bring Your Own Provider Keys (OpenAI, ElevenLabs, Twilio, LiveKit SFU)
            </p>
            <ul className="mt-6 space-y-2.5 text-sm text-slate-300">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-indigo-400" /> Multi-Workspace RBAC &amp; Audit Trail
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-indigo-400" /> Configurable Audio Retention &amp; PII Masking
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-indigo-400" /> Custom SIP PBX &amp; Webhook Signatures
              </li>
            </ul>
          </div>
        </div>
      </section>

      {/* Security & Multi-Tenant Architecture */}
      <section id="security" className="border-t border-white/10 bg-slate-900/40 py-16">
        <div className="mx-auto grid max-w-6xl gap-6 px-6 md:grid-cols-3">
          <div className="flex items-start gap-3">
            <ShieldCheck className="mt-1 h-6 w-6 shrink-0 text-cyan-400" />
            <div>
              <h3 className="font-semibold text-white">Strict Tenant Isolation</h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                Database-level organization scoping across agents, calls, contacts, documents, phone numbers, and wallets.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <Lock className="mt-1 h-6 w-6 shrink-0 text-emerald-400" />
            <div>
              <h3 className="font-semibold text-white">Zero Raw Card Storage</h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                Pluggable hosted payment adapter with HMAC webhook verification and append-only PostgreSQL financial ledger triggers.
              </p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <Globe2 className="mt-1 h-6 w-6 shrink-0 text-indigo-400" />
            <div>
              <h3 className="font-semibold text-white">Privacy &amp; Legal Controls</h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                Per-workspace call recording opt-out, automatic phone PII redaction, and customizable retention windows.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-white/10 py-10 text-center text-xs text-slate-500">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 sm:flex-row">
          <BrandLogo inverse className="h-6" />
          <p>© 2026 VELTRIX AI — Multi-Tenant Voice AI Automation Platform. Built on open-source foundations (BSD-2 / Apache-2.0).</p>
          <div className="flex gap-4">
            <Link href="/auth/login" className="hover:text-slate-300">
              Sign In
            </Link>
            <Link href="/auth/signup" className="hover:text-slate-300">
              Get Started
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
