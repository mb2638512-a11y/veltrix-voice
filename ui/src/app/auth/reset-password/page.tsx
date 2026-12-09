"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { AuthShell } from "@/components/auth/AuthShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function ResetPasswordPage() {
  const [step, setStep] = useState<"request" | "confirm">("request");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [devTokenNotice, setDevTokenNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await fetch("/api/v1/veltrix/auth/password-reset/request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) {
        toast.error(data.detail || "Failed to request password reset.");
        return;
      }
      if (data.dev_reset_token) {
        setToken(data.dev_reset_token);
        setDevTokenNotice(
          "Local/Dev mode (SMTP not configured): single-use reset token pre-filled below."
        );
      }
      toast.success("Password reset token generated.");
      setStep("confirm");
    } catch {
      toast.error("Network error while requesting password reset.");
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPassword.length < 8) {
      toast.error("New password must be at least 8 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await fetch("/api/v1/veltrix/auth/password-reset/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) {
        toast.error(data.detail || "Invalid or expired reset token.");
        return;
      }
      toast.success("Password updated! Redirecting to sign in...");
      setTimeout(() => {
        window.location.href = "/auth/login";
      }, 900);
    } catch {
      toast.error("Network error while resetting password.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell>
      <div className="space-y-1.5 text-center">
        <h1 className="text-2xl font-semibold tracking-tight">Reset your password</h1>
        <p className="text-sm text-muted-foreground">
          {step === "request"
            ? "Enter your account email to receive a single-use reset token"
            : "Enter your reset token and choose a new password"}
        </p>
      </div>

      {step === "request" ? (
        <form onSubmit={handleRequest} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="reset-email">Work Email</Label>
            <Input
              id="reset-email"
              type="email"
              placeholder="you@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Issuing token..." : "Send reset instructions"}
          </Button>
          <div className="text-center">
            <button
              type="button"
              onClick={() => setStep("confirm")}
              className="text-xs text-muted-foreground hover:text-foreground hover:underline"
            >
              Already have a reset token?
            </button>
          </div>
        </form>
      ) : (
        <form onSubmit={handleConfirm} className="space-y-4">
          {devTokenNotice && (
            <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 p-3 text-xs text-cyan-200">
              {devTokenNotice}
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="reset-token">Reset Token</Label>
            <Input
              id="reset-token"
              type="text"
              placeholder="vx_rst_..."
              value={token}
              onChange={(e) => setToken(e.target.value)}
              required
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="new-password">New Password</Label>
            <Input
              id="new-password"
              type="password"
              placeholder="Minimum 8 characters"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              minLength={8}
              required
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Updating password..." : "Update password"}
          </Button>
        </form>
      )}

      <p className="text-center text-sm text-muted-foreground">
        Remembered your password?{" "}
        <Link href="/auth/login" className="font-medium text-cyan-400 hover:underline">
          Back to sign in
        </Link>
      </p>
    </AuthShell>
  );
}
