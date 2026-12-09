"use client";

import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  FileUp,
  GraduationCap,
  Headphones,
  Home,
  Mic,
  Phone,
  Plus,
  Send,
  Sparkles,
  Stethoscope,
  Trash2,
  Utensils,
  Volume2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface BusinessTemplate {
  id: string;
  name: string;
  tagline: string;
  default_greeting: string;
  default_personality: string;
  default_instructions: string;
  sample_faqs: Array<{ question: string; answer: string }>;
}

interface LanguageOption {
  code: string;
  name: string;
  region: string;
}

interface VoiceOption {
  id: string;
  name: string;
  gender: string;
  accent: string;
  provider: string;
  description: string;
}

const STEP_TITLES = [
  "1. Business Type",
  "2. Business Details",
  "3. Language & Voice",
  "4. AI Instructions",
  "5. FAQs & Docs",
  "6. Browser Test",
  "7. Phone Number",
  "8. Review & Activate",
];

function iconForTemplate(id: string) {
  switch (id) {
    case "clinic":
      return Stethoscope;
    case "hotel":
      return Building2;
    case "restaurant":
      return Utensils;
    case "academy":
      return GraduationCap;
    case "real_estate":
      return Home;
    default:
      return Sparkles;
  }
}

export default function GuidedSetupWizardPage() {
  const router = useRouter();
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [step, setStep] = useState(1);
  const [templates, setTemplates] = useState<BusinessTemplate[]>([]);
  const [languages, setLanguages] = useState<LanguageOption[]>([]);
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [pricingRate, setPricingRate] = useState(0.145);
  const [walletBalance, setWalletBalance] = useState(5.0);
  const [phoneNumbers, setPhoneNumbers] = useState<Array<{ id: number; phone_number: string }>>([]);

  // Wizard state across 8 steps
  const [businessType, setBusinessType] = useState("clinic");
  const [businessName, setBusinessName] = useState("");
  const [agentName, setAgentName] = useState("");
  const [businessDetails, setBusinessDetails] = useState("");
  const [language, setLanguage] = useState("en-US");
  const [voiceId, setVoiceId] = useState("veltrix-aria");
  const [greeting, setGreeting] = useState("");
  const [personality, setPersonality] = useState("");
  const [instructions, setInstructions] = useState("");
  const [faqs, setFaqs] = useState<Array<{ question: string; answer: string }>>([]);
  const [uploadedDocs, setUploadedDocs] = useState<Array<{ uuid: string; name: string }>>([]);
  const [uploadingDoc, setUploadingDoc] = useState(false);

  // Step 6 Live Browser Preview Tester
  const [testMessages, setTestMessages] = useState<Array<{ role: "assistant" | "user"; text: string }>>([]);
  const [testInput, setTestInput] = useState("");
  const [speechEnabled, setSpeechEnabled] = useState(true);
  const [isListening, setIsListening] = useState(false);

  // Step 7 & 8
  const [selectedPhoneId, setSelectedPhoneId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  const applyTemplateDefaults = useCallback((tpl: BusinessTemplate, currentBizName?: string) => {
    setBusinessType(tpl.id);
    setGreeting(tpl.default_greeting);
    setPersonality(tpl.default_personality);
    setInstructions(tpl.default_instructions);
    setFaqs(tpl.sample_faqs || []);
    if (!agentName) {
      setAgentName(`${currentBizName || tpl.name} AI Assistant`);
    }
  }, [agentName]);

  useEffect(() => {
    if (authLoading || !user) return;
    let active = true;
    (async () => {
      const token = await getAccessToken();
      const [catRes, billRes, telRes] = await Promise.all([
        veltrixFetch<{
          templates: BusinessTemplate[];
          languages: LanguageOption[];
          voices: VoiceOption[];
          pricing: { estimated_rates_per_min_usd: { standard_telephony: number } };
        }>("/api/v1/veltrix/catalog", {}, token),
        veltrixFetch<{ wallet: { balance_usd: number } }>("/api/v1/veltrix/billing/summary", {}, token),
        veltrixFetch<{ phone_numbers?: Array<{ id: number; phone_number: string }> }>(
          "/api/v1/telephony/phone-numbers",
          {},
          token
        ),
      ]);

      if (!active) return;
      if (catRes.data) {
        setTemplates(catRes.data.templates);
        setLanguages(catRes.data.languages);
        setVoices(catRes.data.voices);
        setPricingRate(catRes.data.pricing?.estimated_rates_per_min_usd?.standard_telephony ?? 0.145);
        const initialTpl = catRes.data.templates[0];
        if (initialTpl) {
          setGreeting(initialTpl.default_greeting);
          setPersonality(initialTpl.default_personality);
          setInstructions(initialTpl.default_instructions);
          setFaqs(initialTpl.sample_faqs);
        }
      }
      if (billRes.data?.wallet) {
        setWalletBalance(billRes.data.wallet.balance_usd);
      }
      if (telRes.data?.phone_numbers) {
        setPhoneNumbers(telRes.data.phone_numbers);
      }
    })();
    return () => {
      active = false;
    };
  }, [authLoading, user, getAccessToken]);

  const speakText = (text: string) => {
    if (!speechEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = language;
      window.speechSynthesis.speak(utter);
    } catch {
      // ignore browser speech restrictions
    }
  };

  // Initialize Step 6 browser preview greeting when entering Step 6
  useEffect(() => {
    if (step === 6 && testMessages.length === 0) {
      const rendered = greeting.replace("{{business_name}}", businessName || "our business");
      setTestMessages([{ role: "assistant", text: rendered }]);
      speakText(rendered);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  const handlePreviewVoiceSample = (v: VoiceOption) => {
    setVoiceId(v.id);
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const sample = `Hello, I am ${v.name.split("—")[0].trim()}, ready to assist callers at ${businessName || "your organization"}.`;
      const utter = new SpeechSynthesisUtterance(sample);
      utter.lang = language;
      window.speechSynthesis.speak(utter);
    }
  };

  const handleUploadDocument = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDoc(true);
    try {
      const token = await getAccessToken();
      const form = new FormData();
      form.append("file", file);
      form.append("title", file.name);
      const res = await veltrixFetch<{ document_uuid: string; filename: string }>(
        "/api/v1/veltrix/agents/knowledge/upload",
        { method: "POST", body: form },
        token
      );
      if (res.error || !res.data) {
        toast.error(res.error || "Upload failed");
        return;
      }
      setUploadedDocs((prev) => [...prev, { uuid: res.data!.document_uuid, name: res.data!.filename }]);
      toast.success(`Uploaded ${res.data.filename}`);
    } finally {
      setUploadingDoc(false);
      if (e.target) e.target.value = "";
    }
  };

  const simulateWizardTurn = (userText: string) => {
    const msg = userText.trim();
    if (!msg) return;
    const lower = msg.toLowerCase();
    let reply = `Thank you for calling ${businessName || "us"}. Could you share your name, phone number, and preferred time so I can confirm that right away?`;

    // Match wizard FAQs directly so customer hears their exact configured FAQs!
    for (const f of faqs) {
      const words = f.question
        .toLowerCase()
        .split(/\W+/)
        .filter((w) => w.length > 3);
      if (words.some((w) => lower.includes(w))) {
        reply = `${f.answer} Would you like me to help schedule or note down anything else?`;
        break;
      }
    }
    if (lower.includes("bye") || lower.includes("thank")) {
      reply = `It was a pleasure assisting you on behalf of ${businessName || "our team"}. Have a wonderful day!`;
    }

    setTestMessages((prev) => [
      ...prev,
      { role: "user", text: msg },
      { role: "assistant", text: reply },
    ]);
    setTestInput("");
    speakText(reply);
  };

  const toggleMicRecognition = () => {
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
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;

    if (!SpeechRec) {
      toast.info("Browser speech recognition unavailable here—type your test phrase below.");
      return;
    }
    const rec = new SpeechRec();
    rec.lang = language;
    rec.interimResults = false;
    setIsListening(true);
    rec.onresult = (ev) => {
      const spoken = ev.results?.[0]?.[0]?.transcript || "";
      if (spoken) simulateWizardTurn(spoken);
      setIsListening(false);
    };
    rec.onerror = () => setIsListening(false);
    rec.onend = () => setIsListening(false);
    rec.start();
  };

  const validateCurrentStep = (): boolean => {
    setValidationError(null);
    if (step === 2) {
      if (businessName.trim().length < 2) {
        setValidationError("Please enter your business or organization name (at least 2 characters).");
        return false;
      }
      if (!agentName.trim()) {
        setAgentName(`${businessName.trim()} Voice Receptionist`);
      }
    }
    if (step === 4) {
      if (instructions.trim().length < 10) {
        setValidationError("Please describe what your AI assistant should do (at least 10 characters).");
        return false;
      }
    }
    return true;
  };

  const goNext = () => {
    if (!validateCurrentStep()) return;
    setStep((s) => Math.min(8, s + 1));
  };

  const goBack = () => {
    setValidationError(null);
    setStep((s) => Math.max(1, s - 1));
  };

  const handleActivateAgent = async () => {
    if (!validateCurrentStep()) return;
    setCreating(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch<{ workflow_id: number; name: string }>(
        "/api/v1/veltrix/agents/guided-create",
        {
          method: "POST",
          body: JSON.stringify({
            agent_name: (agentName || `${businessName} AI Assistant`).trim(),
            business_type: businessType,
            business_name: businessName.trim(),
            business_details: businessDetails.trim(),
            language,
            voice_id: voiceId,
            greeting,
            personality,
            instructions,
            faqs: faqs.filter((f) => f.question.trim() && f.answer.trim()),
            document_uuids: uploadedDocs.map((d) => d.uuid),
            phone_number_id: selectedPhoneId,
            activate_immediately: true,
          }),
        },
        token
      );
      if (res.error || !res.data) {
        toast.error(res.error || "Failed to create voice agent");
        return;
      }
      toast.success(`Voice agent "${res.data.name}" is live!`);
      router.push(`/voice-lab?agentId=${res.data.workflow_id}`);
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6 lg:p-8">
      {/* Header & Progress */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-cyan-400">
              No-Code Guided Onboarding
            </p>
            <h1 className="text-2xl font-bold">Create Your AI Voice Assistant</h1>
          </div>
          <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-300">
            Step {step} of 8 ({Math.round((step / 8) * 100)}%)
          </span>
        </div>

        {/* Stepper Pills */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          {STEP_TITLES.map((title, idx) => {
            const num = idx + 1;
            const done = num < step;
            const current = num === step;
            return (
              <button
                key={title}
                type="button"
                onClick={() => {
                  if (num <= step || validateCurrentStep()) setStep(num);
                }}
                className={`flex items-center gap-1.5 rounded-xl border px-2.5 py-2 text-left text-[11px] font-medium transition ${
                  current
                    ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                    : done
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : "border-border/60 bg-card/50 text-muted-foreground"
                }`}
              >
                {done && <Check className="h-3 w-3 shrink-0" />}
                <span className="truncate">{title}</span>
              </button>
            );
          })}
        </div>
      </div>

      {validationError && (
        <div className="rounded-xl border border-red-500/40 bg-red-950/40 px-4 py-3 text-xs font-medium text-red-200">
          {validationError}
        </div>
      )}

      {/* Step Card */}
      <div className="rounded-2xl border border-border/70 bg-card p-6 shadow-lg sm:p-8">
        {/* STEP 1: Business Type */}
        {step === 1 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-xl font-bold">Step 1: Select your business type</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                VELTRIX pre-loads tailored call etiquette, lead capture fields, and sample FAQs for your industry.
              </p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {templates.map((tpl) => {
                const Icon = iconForTemplate(tpl.id);
                const selected = businessType === tpl.id;
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => applyTemplateDefaults(tpl, businessName)}
                    className={`flex flex-col items-start rounded-2xl border p-5 text-left transition ${
                      selected
                        ? "border-cyan-400 bg-cyan-500/10 ring-1 ring-cyan-400"
                        : "border-border/70 bg-background/50 hover:border-cyan-500/40"
                    }`}
                  >
                    <Icon className="mb-3 h-6 w-6 text-cyan-400" />
                    <h3 className="font-semibold">{tpl.name}</h3>
                    <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                      {tpl.tagline}
                    </p>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* STEP 2: Business Name & Details */}
        {step === 2 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-xl font-bold">Step 2: Enter business name &amp; details</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Tell your AI assistant who it represents, operating hours, location, and core offerings.
              </p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="biz-name">Business / Organization Name *</Label>
                <Input
                  id="biz-name"
                  placeholder="e.g., Lumina Dental Clinic or Grand Horizon Hotel"
                  value={businessName}
                  onChange={(e) => {
                    setBusinessName(e.target.value);
                    if (!agentName) setAgentName(`${e.target.value} AI Receptionist`);
                  }}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="agent-name">Voice Assistant Display Name</Label>
                <Input
                  id="agent-name"
                  placeholder="e.g., Lumina Front Desk AI"
                  value={agentName}
                  onChange={(e) => setAgentName(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="biz-details">Business Overview, Hours, Address &amp; Services</Label>
              <Textarea
                id="biz-details"
                rows={5}
                placeholder="Example: Located at 450 Park Ave, open Mon–Sat 9am–7pm. We provide general dentistry, Invisalign, whitening, and emergency care. Free patient parking in the rear lot."
                value={businessDetails}
                onChange={(e) => setBusinessDetails(e.target.value)}
              />
            </div>
          </div>
        )}

        {/* STEP 3: Language & Voice */}
        {step === 3 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-xl font-bold">Step 3: Select language &amp; voice</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Choose your primary caller language and click any voice card to preview its tone in your browser.
              </p>
            </div>

            <div className="space-y-2">
              <Label>Primary Language &amp; Dialect</Label>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {languages.map((l) => (
                  <button
                    key={l.code}
                    type="button"
                    onClick={() => setLanguage(l.code)}
                    className={`rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                      language === l.code
                        ? "border-cyan-400 bg-cyan-500/15 font-semibold text-cyan-200"
                        : "border-border/70 bg-background/50 hover:border-cyan-500/40"
                    }`}
                  >
                    <p>{l.name}</p>
                    <p className="text-[10px] text-muted-foreground">{l.region}</p>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <Label>AI Voice Persona (Click to Audition)</Label>
              <div className="grid gap-3 sm:grid-cols-2">
                {voices.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => handlePreviewVoiceSample(v)}
                    className={`flex items-start justify-between gap-3 rounded-2xl border p-4 text-left transition ${
                      voiceId === v.id
                        ? "border-cyan-400 bg-cyan-500/10 ring-1 ring-cyan-400"
                        : "border-border/70 bg-background/50 hover:border-cyan-500/40"
                    }`}
                  >
                    <div>
                      <p className="text-sm font-semibold">{v.name}</p>
                      <p className="mt-0.5 text-[11px] text-cyan-300">
                        {v.accent} · {v.provider.toUpperCase()}
                      </p>
                      <p className="mt-1.5 text-xs text-muted-foreground">{v.description}</p>
                    </div>
                    <Volume2 className="mt-1 h-4 w-4 shrink-0 text-cyan-400" />
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* STEP 4: Describe What the AI Should Do */}
        {step === 4 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-xl font-bold">Step 4: Describe what your AI assistant should do</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Customize the opening greeting, personality, and step-by-step call handling rules in plain English.
              </p>
            </div>

            <div className="space-y-2">
              <Label>Opening Phone Greeting</Label>
              <Textarea
                rows={2}
                value={greeting}
                onChange={(e) => setGreeting(e.target.value)}
              />
              <p className="text-[11px] text-muted-foreground">
                Tip: <code>{"{{business_name}}"}</code> is automatically replaced with{" "}
                <strong>{businessName || "your business name"}</strong>.
              </p>
            </div>

            <div className="space-y-2">
              <Label>Personality &amp; Speaking Style</Label>
              <Input
                value={personality}
                onChange={(e) => setPersonality(e.target.value)}
              />
            </div>

            <div className="space-y-2">
              <Label>Call Goals &amp; Instructions *</Label>
              <Textarea
                rows={6}
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
              />
            </div>
          </div>
        )}

        {/* STEP 5: FAQs & Business Documents */}
        {step === 5 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-xl font-bold">Step 5: Add FAQs &amp; business documents</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Ground your voice agent in accurate answers so it never guesses policies or prices.
              </p>
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <Label>Frequently Asked Questions</Label>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setFaqs((p) => [...p, { question: "", answer: "" }])}
                >
                  <Plus className="mr-1 h-3.5 w-3.5" /> Add FAQ Pair
                </Button>
              </div>
              {faqs.map((f, i) => (
                <div key={i} className="space-y-2 rounded-xl border border-border/60 bg-background/50 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <Input
                      placeholder="Caller question (e.g., Do you accept walk-ins?)"
                      value={f.question}
                      onChange={(e) =>
                        setFaqs((prev) =>
                          prev.map((item, idx) =>
                            idx === i ? { ...item, question: e.target.value } : item
                          )
                        )
                      }
                    />
                    <Button
                      type="button"
                      size="icon"
                      variant="ghost"
                      onClick={() => setFaqs((prev) => prev.filter((_, idx) => idx !== i))}
                    >
                      <Trash2 className="h-4 w-4 text-red-400" />
                    </Button>
                  </div>
                  <Textarea
                    rows={2}
                    placeholder="Approved assistant answer..."
                    value={f.answer}
                    onChange={(e) =>
                      setFaqs((prev) =>
                        prev.map((item, idx) =>
                          idx === i ? { ...item, answer: e.target.value } : item
                        )
                      )
                    }
                  />
                </div>
              ))}
            </div>

            {/* Hidden File Input per Dograh/VELTRIX convention */}
            <div className="rounded-xl border border-dashed border-border p-5">
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.md,.csv,.json,.pdf"
                className="hidden"
                onChange={(e) => void handleUploadDocument(e)}
              />
              <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
                <div>
                  <p className="text-sm font-medium">Knowledge Base Documents (Optional)</p>
                  <p className="text-xs text-muted-foreground">
                    Upload menus, price sheets, clinic policies, or brochures (.txt, .md, .csv, .json, .pdf up to 5 MB).
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  disabled={uploadingDoc}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <FileUp className="mr-2 h-4 w-4" />
                  {uploadingDoc ? "Uploading..." : "Choose Document"}
                </Button>
              </div>
              {uploadedDocs.length > 0 && (
                <ul className="mt-3 flex flex-wrap gap-2">
                  {uploadedDocs.map((d) => (
                    <li
                      key={d.uuid}
                      className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-3 py-1 text-xs text-emerald-300"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> {d.name}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}

        {/* STEP 6: Browser Voice Test */}
        {step === 6 && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xl font-bold">Step 6: Test your agent in the browser</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Speak with your microphone or type a caller question to verify your greeting and FAQs before publishing.
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setSpeechEnabled((v) => !v)}
              >
                <Volume2 className="mr-1.5 h-4 w-4" />
                Audio Voice: {speechEnabled ? "ON" : "MUTED"}
              </Button>
            </div>

            <div className="h-64 space-y-3 overflow-y-auto rounded-xl border border-border/70 bg-slate-950/70 p-4">
              {testMessages.map((m, i) => (
                <div
                  key={i}
                  className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-xs leading-relaxed ${
                      m.role === "user"
                        ? "bg-cyan-500 font-medium text-slate-950"
                        : "border border-white/10 bg-slate-900 text-slate-100"
                    }`}
                  >
                    <p className="mb-0.5 text-[10px] uppercase opacity-60">
                      {m.role === "user" ? "Caller (You)" : agentName || "VELTRIX Agent"}
                    </p>
                    {m.text}
                  </div>
                </div>
              ))}
            </div>

            <div className="flex gap-2">
              <Button
                type="button"
                variant={isListening ? "destructive" : "secondary"}
                onClick={toggleMicRecognition}
                className="shrink-0 gap-1.5"
              >
                <Mic className="h-4 w-4" />
                {isListening ? "Listening..." : "Speak"}
              </Button>
              <Input
                placeholder="Ask about hours, booking an appointment, or pricing..."
                value={testInput}
                onChange={(e) => setTestInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    simulateWizardTurn(testInput);
                  }
                }}
              />
              <Button type="button" onClick={() => simulateWizardTurn(testInput)}>
                <Send className="h-4 w-4" />
              </Button>
            </div>
          </div>
        )}

        {/* STEP 7: Connect Supported Phone Number */}
        {step === 7 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-xl font-bold">Step 7: Connect a supported phone number</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Attach an existing Twilio, Telnyx, Vonage, Plivo, or SIP trunk number—or skip for now and test over WebRTC first.
              </p>
            </div>

            {phoneNumbers.length > 0 ? (
              <div className="space-y-2">
                <Label>Select Workspace Phone Number</Label>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => setSelectedPhoneId(null)}
                    className={`rounded-xl border p-3.5 text-left text-xs ${
                      selectedPhoneId === null
                        ? "border-cyan-400 bg-cyan-500/15"
                        : "border-border/70 bg-background/50"
                    }`}
                  >
                    Browser / WebRTC Only (Assign number later)
                  </button>
                  {phoneNumbers.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => setSelectedPhoneId(n.id)}
                      className={`flex items-center gap-2 rounded-xl border p-3.5 text-left text-xs ${
                        selectedPhoneId === n.id
                          ? "border-cyan-400 bg-cyan-500/15 font-semibold"
                          : "border-border/70 bg-background/50"
                      }`}
                    >
                      <Phone className="h-4 w-4 text-cyan-400" />
                      {n.phone_number}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-border/70 bg-background/50 p-5 text-sm">
                <p className="font-medium">No PSTN phone numbers connected yet</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  You can activate your voice agent immediately for Browser Voice Testing &amp; Web Embeds, and connect Twilio, Telnyx, Vonage, Plivo, or SIP trunks anytime on the{" "}
                  <Link href="/telephony-configurations" className="text-cyan-400 underline">
                    Telephony Providers
                  </Link>{" "}
                  page.
                </p>
              </div>
            )}
          </div>
        )}

        {/* STEP 8: Review Pricing & Activate */}
        {step === 8 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-xl font-bold">Step 8: Review pricing &amp; activate</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Confirm your assistant configuration and pay-as-you-go metering before publishing live.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2 rounded-xl border border-border/70 bg-background/50 p-4 text-xs">
                <p className="font-bold uppercase tracking-wider text-cyan-400">
                  Assistant Summary
                </p>
                <p>
                  <strong>Name:</strong> {agentName || `${businessName} AI Assistant`}
                </p>
                <p>
                  <strong>Business:</strong> {businessName} ({businessType.replace("_", " ")})
                </p>
                <p>
                  <strong>Language &amp; Voice:</strong> {language} · {voiceId}
                </p>
                <p>
                  <strong>Knowledge Base:</strong> {faqs.length} FAQs + {uploadedDocs.length} uploaded docs
                </p>
              </div>

              <div className="space-y-2 rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-4 text-xs">
                <p className="font-bold uppercase tracking-wider text-emerald-400">
                  Pay-As-You-Go Metering
                </p>
                <p>
                  <strong>Estimated Voice Rate:</strong> ${pricingRate.toFixed(3)} / minute (billed in 6s increments)
                </p>
                <p>
                  <strong>Current Prepaid Wallet:</strong> ${walletBalance.toFixed(2)} USD
                </p>
                <p>
                  <strong>Auto-Stop Protection:</strong> Enabled (no surprise overdraft bills)
                </p>
              </div>
            </div>

            <Button
              type="button"
              size="lg"
              disabled={creating}
              onClick={() => void handleActivateAgent()}
              className="w-full gap-2 bg-cyan-500 font-bold text-slate-950 hover:bg-cyan-400"
            >
              <Headphones className="h-5 w-5" />
              {creating ? "Publishing Voice Agent..." : "Activate Voice Agent & Open Live Voice Lab"}
            </Button>
          </div>
        )}

        {/* Wizard Navigation Footer */}
        <div className="mt-8 flex items-center justify-between border-t border-border/50 pt-5">
          <Button type="button" variant="outline" onClick={goBack} disabled={step === 1}>
            <ArrowLeft className="mr-1.5 h-4 w-4" /> Previous
          </Button>
          {step < 8 ? (
            <Button
              type="button"
              onClick={goNext}
              className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Continue to Step {step + 1} <ArrowRight className="ml-1.5 h-4 w-4" />
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
