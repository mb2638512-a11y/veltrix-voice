"use client";

import {
  FileSpreadsheet,
  Phone,
  Plus,
  Search,
  Trash2,
  Users,
} from "lucide-react";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/lib/auth";
import { veltrixFetch } from "@/veltrix/api";

interface ContactRow {
  id: number;
  full_name: string;
  phone_number: string;
  email: string | null;
  company: string | null;
  lead_status: string;
  source: string;
  tags: string[];
  notes: string | null;
  created_at: string;
}

const LEAD_STATUSES = [
  "all",
  "new",
  "contacted",
  "qualified",
  "booked",
  "follow_up",
  "closed_won",
  "do_not_call",
];

export default function ContactsCrmPage() {
  const { user, loading: authLoading, getAccessToken } = useAuth();
  const csvInputRef = useRef<HTMLInputElement | null>(null);

  const [contacts, setContacts] = useState<ContactRow[]>([]);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [filterStatus, setFilterStatus] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);

  const [addModalOpen, setAddModalOpen] = useState(false);
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const loadContacts = useCallback(async () => {
    setLoading(true);
    try {
      const token = await getAccessToken();
      const params = new URLSearchParams();
      if (filterStatus !== "all") params.set("status", filterStatus);
      if (searchQuery.trim()) params.set("q", searchQuery.trim());
      const res = await veltrixFetch<{
        status_counts: Record<string, number>;
        contacts: ContactRow[];
      }>(`/api/v1/veltrix/contacts?${params.toString()}`, {}, token);
      if (res.data) {
        setContacts(res.data.contacts);
        setStatusCounts(res.data.status_counts || {});
      }
    } finally {
      setLoading(false);
    }
  }, [filterStatus, searchQuery, getAccessToken]);

  useEffect(() => {
    if (!authLoading && user) {
      void loadContacts();
    }
  }, [authLoading, user, loadContacts]);

  const handleCreateContact = async () => {
    if (!fullName.trim() || !phone.trim()) {
      toast.error("Name and phone number are required.");
      return;
    }
    setSaving(true);
    try {
      const token = await getAccessToken();
      const res = await veltrixFetch("/api/v1/veltrix/contacts", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim(),
          phone_number: phone.trim(),
          email: email.trim() || null,
          company: company.trim() || null,
          notes: notes.trim() || null,
          lead_status: "new",
        }),
      }, token);
      if (res.error) {
        toast.error(res.error);
        return;
      }
      toast.success("Contact added to workspace CRM");
      setAddModalOpen(false);
      setFullName("");
      setPhone("");
      setEmail("");
      setCompany("");
      setNotes("");
      await loadContacts();
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (contactId: number, nextStatus: string) => {
    const token = await getAccessToken();
    const res = await veltrixFetch(`/api/v1/veltrix/contacts/${contactId}`, {
      method: "PATCH",
      body: JSON.stringify({ lead_status: nextStatus }),
    }, token);
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Lead stage updated");
    await loadContacts();
  };

  const handleDelete = async (contactId: number) => {
    const token = await getAccessToken();
    const res = await veltrixFetch(`/api/v1/veltrix/contacts/${contactId}`, {
      method: "DELETE",
    }, token);
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Contact removed");
    await loadContacts();
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const token = await getAccessToken();
    const form = new FormData();
    form.append("file", file);
    const res = await veltrixFetch<{ imported_count: number }>(
      "/api/v1/veltrix/contacts/import-csv",
      { method: "POST", body: form },
      token
    );
    if (e.target) e.target.value = "";
    if (res.error || !res.data) {
      toast.error(res.error || "CSV import failed");
      return;
    }
    toast.success(`Imported ${res.data.imported_count} leads into workspace CRM`);
    await loadContacts();
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold">Contacts &amp; Lead CRM</h1>
          <p className="text-sm text-muted-foreground">
            Manage inbound voice leads, outbound campaign targets, and booking pipeline stages.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={csvInputRef}
            type="file"
            accept=".csv"
            className="hidden"
            onChange={(e) => void handleCsvUpload(e)}
          />
          <Button variant="outline" onClick={() => csvInputRef.current?.click()}>
            <FileSpreadsheet className="mr-1.5 h-4 w-4" /> Import CSV
          </Button>
          <Button
            onClick={() => setAddModalOpen(true)}
            className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
          >
            <Plus className="mr-1.5 h-4 w-4" /> Add Lead / Contact
          </Button>
        </div>
      </div>

      {/* Pipeline Status Filter Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {LEAD_STATUSES.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setFilterStatus(st)}
              className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition ${
                filterStatus === st
                  ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                  : "border-border/60 bg-card text-muted-foreground hover:text-foreground"
              }`}
            >
              {st.replace("_", " ")}
              {st !== "all" && statusCounts[st] ? ` (${statusCounts[st]})` : ""}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search name, phone, company..."
            className="pl-9"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>
      </div>

      {/* Contacts Table */}
      <div className="overflow-hidden rounded-2xl border border-border/70 bg-card">
        {loading ? (
          <div className="p-10 text-center text-sm text-muted-foreground">
            Loading workspace contacts...
          </div>
        ) : contacts.length === 0 ? (
          <div className="p-12 text-center">
            <Users className="mx-auto mb-3 h-10 w-10 text-cyan-400" />
            <h3 className="font-semibold">No contacts or leads found</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Add contacts manually, import a CSV (`full_name,phone_number,email,company,notes`), or let your voice agents capture callers automatically.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border/60 bg-muted/40 text-[11px] uppercase text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Name &amp; Company</th>
                  <th className="px-4 py-3">Phone &amp; Email</th>
                  <th className="px-4 py-3">Pipeline Stage</th>
                  <th className="px-4 py-3">Source &amp; Notes</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {contacts.map((c) => (
                  <tr key={c.id} className="hover:bg-muted/20">
                    <td className="px-4 py-3.5">
                      <p className="font-semibold text-sm">{c.full_name}</p>
                      {c.company && <p className="text-muted-foreground">{c.company}</p>}
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="flex items-center gap-1 font-mono">
                        <Phone className="h-3 w-3 text-cyan-400" /> {c.phone_number}
                      </p>
                      {c.email && <p className="text-muted-foreground">{c.email}</p>}
                    </td>
                    <td className="px-4 py-3.5">
                      <select
                        value={c.lead_status}
                        onChange={(e) => void handleStatusChange(c.id, e.target.value)}
                        className="rounded-lg border border-border bg-background px-2.5 py-1 text-xs capitalize"
                      >
                        {LEAD_STATUSES.filter((s) => s !== "all").map((s) => (
                          <option key={s} value={s}>
                            {s.replace("_", " ")}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="max-w-xs px-4 py-3.5">
                      <span className="rounded bg-cyan-500/10 px-2 py-0.5 text-[10px] font-medium text-cyan-300">
                        {c.source}
                      </span>
                      {c.notes && (
                        <p className="mt-1 truncate text-muted-foreground">{c.notes}</p>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => void handleDelete(c.id)}
                      >
                        <Trash2 className="h-4 w-4 text-red-400" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Lead Modal */}
      <Dialog open={addModalOpen} onOpenChange={setAddModalOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Contact / Lead</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 py-2">
            <div className="space-y-1.5">
              <Label>Full Name *</Label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Sarah Jenkins" />
            </div>
            <div className="space-y-1.5">
              <Label>Phone Number (E.164) *</Label>
              <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+14155552671" />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Email</Label>
                <Input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="sarah@company.com" />
              </div>
              <div className="space-y-1.5">
                <Label>Company / Property</Label>
                <Input value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Horizon Medical" />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label>Call Notes</Label>
              <Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Interested in Friday consultation..." />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAddModalOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={saving}
              onClick={() => void handleCreateContact()}
              className="bg-cyan-500 font-semibold text-slate-950 hover:bg-cyan-400"
            >
              {saving ? "Saving..." : "Save Contact"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
