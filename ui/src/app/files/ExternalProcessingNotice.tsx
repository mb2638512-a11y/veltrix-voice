"use client";

import { ShieldCheck } from "lucide-react";

export default function ExternalProcessingNotice() {
  return (
    <div className="flex gap-3 rounded-lg border border-cyan-500/30 bg-cyan-950/20 p-3">
      <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
      <div className="text-xs text-cyan-100">
        <p className="font-medium">Tenant-Isolated Knowledge Processing</p>
        <p className="mt-1 text-muted-foreground">
          Uploaded documents are validated, scoped strictly to your active workspace, and stored in encrypted VELTRIX storage + PostgreSQL pgvector.
        </p>
      </div>
    </div>
  );
}
