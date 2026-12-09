"use client";

import {
  AudioLines,
  BookOpen,
  Brain,
  Building2,
  ChevronLeft,
  ChevronRight,
  Contact,
  Database,
  Headphones,
  HelpCircle,
  Key,
  LayoutDashboard,
  LogOut,
  type LucideIcon,
  Megaphone,
  Phone,
  Plug,
  Settings,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Wallet,
  Workflow,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useEffect, useState } from "react";

import { BrandLogo } from "@/components/BrandLogo";
import ThemeToggle from "@/components/ThemeSwitcher";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { LocalUser } from "@/lib/auth";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { veltrixFetch } from "@/veltrix/api";

type SidebarNavItem = {
  title: string;
  url: string;
  icon: LucideIcon;
  badge?: string;
};

type SidebarNavSection = {
  label?: string;
  items: SidebarNavItem[];
};

const NAV_SECTIONS: SidebarNavSection[] = [
  {
    items: [
      {
        title: "Dashboard",
        url: "/dashboard",
        icon: LayoutDashboard,
      },
      {
        title: "8-Step Agent Setup",
        url: "/setup",
        icon: Sparkles,
        badge: "Easy",
      },
    ],
  },
  {
    label: "VOICE AI STUDIO",
    items: [
      {
        title: "Voice Agents & Flows",
        url: "/workflow",
        icon: Workflow,
      },
      {
        title: "Browser Voice Lab",
        url: "/voice-lab",
        icon: Headphones,
      },
      {
        title: "Knowledge Base",
        url: "/files",
        icon: BookOpen,
      },
      {
        title: "Phone & Telephony",
        url: "/telephony-configurations",
        icon: Phone,
      },
      {
        title: "Outbound Campaigns",
        url: "/campaigns",
        icon: Megaphone,
      },
      {
        title: "Tools & Webhooks",
        url: "/tools",
        icon: Wrench,
      },
    ],
  },
  {
    label: "CRM & ANALYTICS",
    items: [
      {
        title: "Call History & Logs",
        url: "/calls",
        icon: AudioLines,
      },
      {
        title: "Contacts & Leads",
        url: "/contacts",
        icon: Contact,
      },
      {
        title: "Wallet & Billing",
        url: "/wallet",
        icon: Wallet,
      },
      {
        title: "Agent Runs (Raw)",
        url: "/usage",
        icon: TrendingUp,
      },
    ],
  },
  {
    label: "WORKSPACE & AI KEYS",
    items: [
      {
        title: "Workspace & RBAC",
        url: "/workspace-settings",
        icon: Building2,
      },
      {
        title: "AI Provider Keys",
        url: "/provider-connections",
        icon: Plug,
      },
      {
        title: "Model Catalog",
        url: "/model-configurations",
        icon: Brain,
      },
      {
        title: "API Keys",
        url: "/api-keys",
        icon: Key,
      },
      {
        title: "Help & Setup Guide",
        url: "/help",
        icon: HelpCircle,
      },
    ],
  },
];

export function AppSidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { state, isMobile, setOpenMobile } = useSidebar();
  const { logout, user, loading: authLoading, getAccessToken } = useAuth();
  const [isSuperuser, setIsSuperuser] = useState(false);

  const isCollapsed = !isMobile && state === "collapsed";

  useEffect(() => {
    if (authLoading || !user) return;
    let active = true;
    (async () => {
      try {
        const tok = await getAccessToken();
        const res = await veltrixFetch<{ is_superuser: boolean }>(
          "/api/v1/veltrix/workspaces",
          {},
          tok
        );
        if (active && res.data?.is_superuser) {
          setIsSuperuser(true);
        }
      } catch {
        // ignore
      }
    })();
    return () => {
      active = false;
    };
  }, [authLoading, user, getAccessToken]);

  const isActive = (path: string) =>
    pathname === path || (path !== "/dashboard" && pathname.startsWith(path));

  const handleMobileNavClick = () => {
    if (isMobile) {
      setOpenMobile(false);
    }
  };

  const SidebarLink = ({ item }: { item: SidebarNavItem }) => {
    const isItemActive = isActive(item.url);
    const Icon = item.icon;

    return (
      <SidebarMenuButton
        asChild
        tooltip={item.title}
        className={cn(
          "rounded-xl transition-colors hover:bg-accent hover:text-accent-foreground",
          isItemActive &&
            "bg-cyan-500/15 font-semibold text-foreground hover:bg-cyan-500/20"
        )}
      >
        <Link
          href={item.url}
          onClick={handleMobileNavClick}
          className={cn("relative", isCollapsed && "justify-center")}
        >
          {isItemActive && !isCollapsed && (
            <span
              className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-cyan-400"
              aria-hidden
            />
          )}
          <Icon
            className={cn(
              "h-4 w-4 shrink-0",
              isItemActive && "text-cyan-400"
            )}
          />
          <span
            className={cn("min-w-0 flex-1 truncate text-xs", isCollapsed && "sr-only")}
          >
            {item.title}
          </span>
          {item.badge && !isCollapsed && (
            <span className="rounded-full bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
              {item.badge}
            </span>
          )}
        </Link>
      </SidebarMenuButton>
    );
  };

  const displayIdentity =
    user?.displayName ||
    (user as { primaryEmail?: string } | undefined)?.primaryEmail ||
    (user as LocalUser | undefined)?.email ||
    "";
  const userInitials =
    displayIdentity
      .split(/[\s@]/)
      .filter(Boolean)
      .slice(0, 2)
      .map((s: string) => s[0]?.toUpperCase())
      .join("") || "VX";

  return (
    <Sidebar collapsible="icon" variant="floating" className="app-sidebar-dock py-3">
      <SidebarHeader className="px-2.5 py-2.5">
        <div className="flex items-center justify-between">
          <div className={cn("flex items-center gap-2", isCollapsed && "hidden")}>
            <Link href="/dashboard" className="flex items-center gap-2 px-1">
              <BrandLogo mark className="h-6" />
            </Link>
          </div>
          <SidebarTrigger className={cn("hover:bg-accent", isCollapsed && "mx-auto")}>
            {isCollapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </SidebarTrigger>
        </div>
      </SidebarHeader>

      <SidebarContent className={cn(isCollapsed && "px-0")}>
        {NAV_SECTIONS.map((section, index) => (
          <SidebarGroup
            key={section.label ?? "primary"}
            className={index === 0 ? "mt-1" : "mt-3"}
          >
            {section.label && (
              <SidebarGroupLabel
                className={cn(
                  "text-[10px] font-bold uppercase tracking-wider text-muted-foreground/80",
                  isCollapsed && "hidden"
                )}
              >
                {section.label}
              </SidebarGroupLabel>
            )}
            <SidebarMenu>
              {section.items.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarLink item={item} />
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        ))}

        {isSuperuser && (
          <SidebarGroup className="mt-3">
            <SidebarGroupLabel
              className={cn(
                "text-[10px] font-bold uppercase tracking-wider text-cyan-400",
                isCollapsed && "hidden"
              )}
            >
              PLATFORM ADMIN
            </SidebarGroupLabel>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarLink
                  item={{
                    title: "Super-Admin Console",
                    url: "/admin",
                    icon: ShieldAlert,
                  }}
                />
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroup>
        )}
      </SidebarContent>

      <SidebarFooter className={cn("p-3", isCollapsed && "p-2")}>
        <div className="flex items-center justify-between gap-2 rounded-full border border-border/60 bg-muted/30 px-2 py-1">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 gap-2 rounded-full px-1.5 text-xs"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-cyan-500/20 text-[11px] font-bold text-cyan-300">
                  {userInitials}
                </span>
                {!isCollapsed && (
                  <span className="max-w-[115px] truncate text-xs text-muted-foreground">
                    {displayIdentity || "Account"}
                  </span>
                )}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent side="top" align="start" className="w-56">
              <DropdownMenuLabel className="font-normal">
                <p className="truncate text-xs font-medium">{displayIdentity}</p>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onClick={() => router.push("/workspace-settings")}
                className="cursor-pointer text-xs"
              >
                <Building2 className="mr-2 h-4 w-4" />
                Workspace &amp; Privacy
              </DropdownMenuItem>
              <DropdownMenuItem
                onClick={() => router.push("/settings")}
                className="cursor-pointer text-xs"
              >
                <Settings className="mr-2 h-4 w-4" />
                Telemetry Settings
              </DropdownMenuItem>
              <DropdownMenuItem
                onClick={() => router.push("/")}
                className="cursor-pointer text-xs"
              >
                <Database className="mr-2 h-4 w-4" />
                Public Landing &amp; Pricing
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onClick={() => void logout()}
                className="cursor-pointer text-xs text-red-400"
              >
                <LogOut className="mr-2 h-4 w-4" />
                Sign out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <Tooltip>
            <TooltipTrigger asChild>
              <div>
                <ThemeToggle showLabel={false} className="h-7 w-7 rounded-full" />
              </div>
            </TooltipTrigger>
            <TooltipContent side={isCollapsed ? "right" : "top"}>
              <p>Toggle theme</p>
            </TooltipContent>
          </Tooltip>
        </div>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
