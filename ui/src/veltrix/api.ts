"use client";

import { useAuth } from "@/lib/auth";

export async function veltrixFetch<T = unknown>(
  path: string,
  init: RequestInit = {},
  token?: string | null
): Promise<{ data?: T; error?: string; status: number }> {
  const headers = new Headers(init.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  try {
    const res = await fetch(path, {
      ...init,
      headers,
      cache: "no-store",
    });
    const status = res.status;
    const contentType = res.headers.get("content-type") || "";
    const parsed = contentType.includes("application/json")
      ? await res.json()
      : await res.text();

    if (!res.ok) {
      let msg = "Request failed";
      if (parsed && typeof parsed === "object" && "detail" in parsed) {
        const d = (parsed as { detail: unknown }).detail;
        if (typeof d === "string") msg = d;
        else if (Array.isArray(d)) {
          msg = d
            .map((x: { msg?: string }) => x?.msg || JSON.stringify(x))
            .join("; ");
        } else msg = JSON.stringify(d);
      } else if (typeof parsed === "string" && parsed) {
        msg = parsed;
      }
      return { error: msg, status };
    }
    return { data: parsed as T, status };
  } catch (err) {
    return {
      error: err instanceof Error ? err.message : "Network request failed",
      status: 0,
    };
  }
}

export function useVeltrixToken() {
  const auth = useAuth();
  return {
    user: auth.user,
    loading: auth.loading,
    getAccessToken: auth.getAccessToken,
  };
}
