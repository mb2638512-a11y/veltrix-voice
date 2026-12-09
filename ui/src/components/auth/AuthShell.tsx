import type { ReactNode } from "react";

import { BrandLogo } from "@/components/BrandLogo";

const HIGHLIGHTS = [
  "Sub-500ms Real-Time Voice",
  "Multi-Tenant Isolation",
  "Pay-As-You-Go Wallet",
  "Twilio · Telnyx · SIP · LiveKit",
];

export function AuthShell({
  children,
  enterpriseSlot,
}: {
  children: ReactNode;
  enterpriseSlot?: ReactNode;
}) {
  return (
    <div className="grid min-h-screen w-full bg-background lg:grid-cols-[54%_46%]">
      <main className="flex min-h-screen flex-col overflow-y-auto">
        <div className="flex min-h-full items-center justify-center p-6 sm:p-10">
          <div className="w-full max-w-md space-y-6 rounded-2xl border border-border/70 bg-card p-6 shadow-xl sm:p-8">
            <div className="lg:hidden">
              <BrandLogo className="h-8" />
            </div>
            {children}
          </div>
        </div>
      </main>

      <aside className="relative hidden flex-col justify-between overflow-hidden border-l border-border/60 bg-slate-950 p-10 lg:flex xl:p-14">
        <div
          aria-hidden
          className="pointer-events-none absolute -right-24 top-1/4 size-[30rem] rounded-full opacity-25 blur-3xl"
          style={{
            background: "radial-gradient(circle, #06b6d4, #4f46e5 55%, transparent 75%)",
          }}
        />

        <div className="relative">
          <BrandLogo inverse className="h-8" />
        </div>

        <div className="relative max-w-md space-y-5">
          <p className="inline-flex items-center rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-semibold tracking-wider text-cyan-300 uppercase">
            AI Voice Automation Platform
          </p>
          <h1 className="text-3xl font-semibold leading-tight tracking-tight text-slate-50 xl:text-4xl">
            Deploy intelligent AI phone &amp; WebRTC voice agents in minutes.
          </h1>
          <p className="text-sm leading-relaxed text-slate-400">
            Configure clinic receptionists, hotel concierges, restaurant hosts, and property advisors with zero coding—backed by transparent metered billing.
          </p>
          <ul className="flex flex-wrap gap-2">
            {HIGHLIGHTS.map((point) => (
              <li
                key={point}
                className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs font-medium text-slate-200"
              >
                {point}
              </li>
            ))}
          </ul>
        </div>

        <div className="relative mb-8 max-w-md space-y-3 rounded-xl border border-white/10 bg-white/[0.03] p-5">
          <h2 className="text-sm font-semibold text-slate-100">
            Enterprise Compliance &amp; Dedicated SIP Trunks
          </h2>
          <p className="text-xs leading-relaxed text-slate-400">
            Strict tenant isolation, encrypted provider credentials, configurable audio retention, and audited financial ledgers built in.
          </p>
          {enterpriseSlot}
        </div>
      </aside>
    </div>
  );
}
