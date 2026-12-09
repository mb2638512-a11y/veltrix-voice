import React from "react";

import { cn } from "@/lib/utils";

/**
 * VELTRIX AI — Vector Brand Identity Mark & Wordmark
 * Clean geometric waveform crest + crisp executive typography.
 */
export function BrandLogo({
  className,
  inverse = false,
  mark = false,
}: {
  className?: string;
  inverse?: boolean;
  mark?: boolean;
}) {
  const icon = (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="h-full w-auto shrink-0"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="veltrixGrad" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#06B6D4" />
          <stop offset="55%" stopColor="#3B82F6" />
          <stop offset="100%" stopColor="#6366F1" />
        </linearGradient>
      </defs>
      <rect width="36" height="36" rx="10" fill="url(#veltrixGrad)" />
      <path
        d="M10.5 11.5L16.4 25.2C17.0 26.5 19.0 26.5 19.6 25.2L25.5 11.5"
        stroke="white"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 8.5V16.5M14.2 11.2V14.8M21.8 11.2V14.8"
        stroke="#CFFAFE"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
    </svg>
  );

  if (mark) {
    return (
      <span className={cn("inline-flex items-center gap-2 select-none", className)}>
        {icon}
        <span className="text-sm font-extrabold tracking-[0.14em] text-foreground">
          VELTRIX
        </span>
      </span>
    );
  }

  return (
    <span className={cn("inline-flex items-center gap-2.5 select-none", className)}>
      {icon}
      <span
        className={cn(
          "text-lg font-extrabold tracking-[0.16em]",
          inverse ? "text-white" : "text-foreground"
        )}
      >
        VELTRIX
        <span className="ml-1.5 rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-cyan-400">
          AI
        </span>
      </span>
    </span>
  );
}
