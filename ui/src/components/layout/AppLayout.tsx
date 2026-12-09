"use client";

import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Building2,
  Check,
  ChevronDown,
  HelpCircle,
  Menu,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { ReactNode, useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SidebarInset, SidebarProvider, useSidebar } from "@/components/ui/sidebar";
import { useAppConfig } from "@/context/AppConfigContext";
import { LeadFormsProvider } from "@/context/LeadFormsContext";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

import { AppSidebar } from "./AppSidebar";

interface WorkspaceItem {
  organization_id: number;
  name: string;
  role: string;
  status: string;
  balance_usd: number;
  is_selected: boolean;
}

interface WorkspaceListPayload {
  selected_organization_id: number | null;
  is_superuser: boolean;
  workspaces: WorkspaceItem[];
}

interface CurrentWorkspacePayload {
  status: string;
  suspension_reason: string | null;
  wallet: {
    balance_usd: number;
    low_balance_alert_active: boolean;
  };
  notifications: Array<{
    id: number;
    severity: string;
    title: string;
    message: string;
    is_read: boolean;
  }>;
}

function AppHeader() {
  const { toggleSidebar } = useSidebar();
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const [wsData, setWsData] = useState<WorkspaceListPayload | null>(null);
  const [currentWs, setCurrentWs] = useState<CurrentWorkspacePayload | null>(null);

  const loadWorkspaceStatus = useCallback(async () => {
    if (authLoading || !user) return;
    try {
      const token = await getAccessToken();
      const [listRes, curRes] = await Promise.all([
        veltrixFetch<WorkspaceListPayload>("/api/v1/veltrix/workspaces", {}, token),
        veltrixFetch<CurrentWorkspacePayload>("/api/v1/veltrix/workspaces/current", {}, token),
      ]);
      if (listRes.data) setWsData(listRes.data);
      if (curRes.data) setCurrentWs(curRes.data);
    } catch {
      // silent
    }
  }, [authLoading, user, getAccessToken]);

  useEffect(() => {
    void loadWorkspaceStatus();
  }, [loadWorkspaceStatus]);

  const handleSwitchWorkspace = async (orgId: number) => {
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch(
        "/api/v1/veltrix/workspaces/switch",
        {
          method: "POST",
          body: JSON.stringify({ organization_id: orgId }),
        },
        token
      );
      if (res.error) {
        toast.error(res.error);
        return;
      }
      toast.success("Switched workspace");
      window.location.reload();
    } catch {
      toast.error("Failed to switch workspace");
    }
  };

  const activeWs = wsData?.workspaces.find((w) => w.is_selected) || wsData?.workspaces[0];
  const balance = currentWs?.wallet?.balance_usd ?? activeWs?.balance_usd ?? 0;
  const unreadNotifs = (currentWs?.notifications || []).filter((n) => !n.is_read);

  return (
    <>
      <header className="sticky top-0 z-50 flex items-center justify-between border-b border-border/60 bg-background/80 px-4 py-2.5 backdrop-blur-md">
        <div className="flex items-center gap-3">
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleSidebar}
            aria-label="Open menu"
            className="md:hidden"
          >
            <Menu className="h-5 w-5" />
          </Button>

          {/* Multi-Tenant Workspace Switcher */}
          {activeWs && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  size="sm"
                  className="h-8 gap-2 border-border/70 bg-card/70 text-xs font-medium"
                >
                  <Building2 className="h-3.5 w-3.5 text-cyan-400" />
                  <span className="max-w-[180px] truncate">{activeWs.name}</span>
                  <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                    {activeWs.role}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 opacity-60" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-64">
                <DropdownMenuLabel className="text-xs text-muted-foreground">
                  Switch Workspace
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                {wsData?.workspaces.map((ws) => (
                  <DropdownMenuItem
                    key={ws.organization_id}
                    onClick={() => void handleSwitchWorkspace(ws.organization_id)}
                    className="flex cursor-pointer items-center justify-between text-xs"
                  >
                    <span className="truncate font-medium">{ws.name}</span>
                    <span className="flex items-center gap-1.5 text-muted-foreground">
                      ${ws.balance_usd.toFixed(2)}
                      {ws.is_selected && <Check className="h-3.5 w-3.5 text-cyan-400" />}
                    </span>
                  </DropdownMenuItem>
                ))}
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild className="cursor-pointer text-xs">
                  <Link href="/workspace-settings">
                    <Plus className="mr-2 h-3.5 w-3.5" />
                    Create or Manage Workspaces
                  </Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>

        <div className="flex items-center gap-2.5">
          {/* Quick Setup Wizard CTA */}
          <Button
            size="sm"
            variant="outline"
            asChild
            className="hidden h-8 gap-1.5 border-cyan-500/30 bg-cyan-500/10 text-xs text-cyan-300 hover:bg-cyan-500/20 sm:inline-flex"
          >
            <Link href="/setup">
              <Sparkles className="h-3.5 w-3.5" />
              Guided Agent Setup
            </Link>
          </Button>

          {/* Live Wallet Balance Pill */}
          <Link
            href="/wallet"
            className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-semibold transition-colors ${
              balance <= 0.2
                ? "border-red-500/50 bg-red-500/10 text-red-300 hover:bg-red-500/20"
                : currentWs?.wallet?.low_balance_alert_active
                  ? "border-amber-500/40 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20"
                  : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
            }`}
          >
            <Wallet className="h-3.5 w-3.5" />
            <span>${balance.toFixed(2)}</span>
          </Link>

          {/* Notifications Bell */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" className="relative h-8 w-8">
                <Bell className="h-4 w-4" />
                {unreadNotifs.length > 0 && (
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-amber-400" />
                )}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-80">
              <DropdownMenuLabel className="text-xs">Workspace Alerts</DropdownMenuLabel>
              <DropdownMenuSeparator />
              {currentWs?.notifications && currentWs.notifications.length > 0 ? (
                currentWs.notifications.slice(0, 5).map((n) => (
                  <div key={n.id} className="border-b border-border/40 px-3 py-2 last:border-0">
                    <p className="text-xs font-semibold">{n.title}</p>
                    <p className="mt-0.5 text-[11px] text-muted-foreground">{n.message}</p>
                  </div>
                ))
              ) : (
                <div className="px-3 py-4 text-center text-xs text-muted-foreground">
                  All clear — no active billing or system alerts.
                </div>
              )}
            </DropdownMenuContent>
          </DropdownMenu>

          {wsData?.is_superuser && (
            <Button size="sm" variant="secondary" asChild className="h-8 gap-1.5 text-xs">
              <Link href="/admin">
                <ShieldAlert className="h-3.5 w-3.5 text-cyan-400" />
                <span className="hidden md:inline">Admin</span>
              </Link>
            </Button>
          )}

          <Button variant="ghost" size="icon" asChild className="h-8 w-8" title="Help Center">
            <Link href="/help">
              <HelpCircle className="h-4 w-4" />
            </Link>
          </Button>
        </div>
      </header>

      {currentWs?.status === "suspended" && (
        <div className="border-b border-red-500/40 bg-red-950/50 px-4 py-2.5 text-xs text-red-200">
          <div className="flex items-center justify-between gap-2">
            <span>
              <strong>Workspace Suspended:</strong>{" "}
              {currentWs.suspension_reason || "Contact platform support to restore calling."}
            </span>
          </div>
        </div>
      )}

      {currentWs?.wallet?.low_balance_alert_active && currentWs.status !== "suspended" && (
        <div className="border-b border-amber-500/30 bg-amber-950/30 px-4 py-2 text-xs text-amber-200">
          <div className="flex items-center justify-between gap-2">
            <span>
              Low wallet balance (${balance.toFixed(2)}). Top up to prevent paid inbound/outbound call interruption.
            </span>
            <Link href="/wallet" className="inline-flex items-center gap-1 font-semibold underline">
              Add Funds <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
        </div>
      )}
    </>
  );
}

function BackendStatusBanner() {
  const { config, loading, refresh } = useAppConfig();

  if (!config || config.backendStatus === "reachable") {
    return null;
  }

  return (
    <div
      role="alert"
      className="border-b border-amber-300 bg-amber-50 px-4 py-3 text-amber-950 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-100"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
          <div className="min-w-0">
            <p className="text-sm font-semibold">VELTRIX API Connection Notice</p>
            <p className="break-words text-sm">
              {config.backendMessage || "Connecting to VELTRIX backend service..."}
            </p>
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={loading}
          className="h-8 shrink-0"
        >
          <RefreshCw className="h-4 w-4" />
          Retry
        </Button>
      </div>
    </div>
  );
}

interface AppLayoutProps {
  children: ReactNode;
}

const AppLayout: React.FC<AppLayoutProps> = ({ children }) => {
  const pathname = usePathname();

  const shouldShowSidebar =
    pathname !== "/" &&
    !pathname.startsWith("/pricing") &&
    !pathname.startsWith("/handler") &&
    !pathname.startsWith("/auth") &&
    !pathname.startsWith("/get-service-key") &&
    pathname !== "/connect";

  const isWorkflowEditor = /^\/workflow\/\d+$/.test(pathname);

  return (
    <SidebarProvider defaultOpen={true}>
      {shouldShowSidebar ? (
        <LeadFormsProvider>
          <div className="flex min-h-screen w-full">
            <AppSidebar />
            <SidebarInset className="flex-1">
              <BackendStatusBanner />
              {!isWorkflowEditor && <AppHeader />}
              <main className="app-surface flex-1">{children}</main>
            </SidebarInset>
          </div>
        </LeadFormsProvider>
      ) : (
        <div className="app-surface w-full flex-1">
          <BackendStatusBanner />
          {children}
        </div>
      )}
    </SidebarProvider>
  );
};

export default AppLayout;
