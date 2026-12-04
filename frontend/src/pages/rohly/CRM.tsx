import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BriefcaseBusiness, Building2, CheckSquare, Plus, Search, Users } from "lucide-react";
import { apiGet, apiPatch, apiPost } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHeader, Surface } from "@/components/rohly/Primitives";

type Stage = { id: string; name: string; position: number; kind: "open" | "won" | "lost" };
type CRMRecord = { id: string; name?: string; title?: string; email?: string; company_name?: string; stage_id?: string; stage_name?: string; value?: number; status?: string; due_at?: string; description?: string };

const tabs = [
  { id: "deals", label: "Pipeline", icon: BriefcaseBusiness },
  { id: "contacts", label: "Contacts", icon: Users },
  { id: "companies", label: "Companies", icon: Building2 },
  { id: "tasks", label: "Tasks", icon: CheckSquare },
] as const;

export default function CRM() {
  const [tab, setTab] = useState<(typeof tabs)[number]["id"]>("deals");
  const [search, setSearch] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [value, setValue] = useState("0");
  const [stageId, setStageId] = useState("new-lead");
  const queryClient = useQueryClient();
  const stages = useQuery({ queryKey: ["crm", "stages"], queryFn: () => apiGet<Stage[]>("/crm/stages") });
  const records = useQuery({
    queryKey: ["crm", tab, search],
    queryFn: () => apiGet<CRMRecord[]>(`/crm/${tab}?q=${encodeURIComponent(search)}`),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["crm"] });
  const create = useMutation({
    mutationFn: (payload: Record<string, unknown>) => apiPost<CRMRecord>(`/crm/${tab}`, payload),
    onSuccess: () => { setName(""); setEmail(""); setCompany(""); setValue("0"); refresh(); },
  });
  const moveDeal = useMutation({
    mutationFn: ({ id, nextStage }: { id: string; nextStage: string }) => apiPatch<CRMRecord>(`/crm/deals/${id}`, { stage_id: nextStage }),
    onSuccess: refresh,
  });
  const grouped = useMemo(() => {
    const groups = new Map<string, CRMRecord[]>();
    for (const stage of stages.data ?? []) groups.set(stage.id, []);
    for (const deal of records.data ?? []) groups.get(deal.stage_id || "new-lead")?.push(deal);
    return groups;
  }, [records.data, stages.data]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    const payload: Record<string, unknown> = tab === "contacts"
      ? { name: name.trim(), email: email.trim(), company_name: company.trim() }
      : tab === "companies"
        ? { name: name.trim() }
        : tab === "tasks"
          ? { title: name.trim(), description: company.trim(), due_at: email || null }
          : { name: name.trim(), company_name: company.trim(), value: Number(value) || 0, stage_id: stageId };
    create.mutate(payload);
  }

  return <div className="space-y-5" data-testid="crm-page">
    <PageHeader eyebrow="Sales workspace" title="CRM" description="Manage relationships, sales opportunities and follow-up work alongside your outreach." />
    <div className="grid gap-3 sm:grid-cols-4">
      {[{ label: "Contacts", value: "contacts" }, { label: "Companies", value: "companies" }, { label: "Deals", value: "deals" }, { label: "Tasks", value: "tasks" }].map((item) =>
        <button key={item.value} type="button" onClick={() => setTab(item.value as typeof tab)} className={`rounded-xl border p-3 text-left transition ${tab === item.value ? "border-indigo-300 bg-indigo-50" : "border-slate-200 bg-white hover:bg-slate-50"}`}>
          <p className="text-xs text-slate-500">{item.label}</p><p className="mt-1 text-xl font-semibold text-slate-900">{item.value === tab ? records.data?.length ?? "—" : " "}</p>
        </button>
      )}
    </div>
    <Surface testId="crm-workspace">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-4">
        <div className="flex flex-wrap gap-1">
          {tabs.map((item) => <Button key={item.id} variant={tab === item.id ? "default" : "ghost"} size="sm" onClick={() => setTab(item.id)} className="gap-2"><item.icon size={14} />{item.label}</Button>)}
        </div>
        <div className="relative w-full max-w-xs"><Search size={14} className="absolute left-3 top-2.5 text-slate-400" /><Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search CRM records" className="h-9 pl-9" /></div>
      </div>
      <form onSubmit={submit} className="grid gap-2 border-b border-slate-200 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <Input value={name} onChange={(e) => setName(e.target.value)} placeholder={tab === "tasks" ? "Task title" : tab === "deals" ? "Deal name" : tab === "companies" ? "Company name" : "Contact name"} required />
        {tab === "contacts" ? <Input value={email} onChange={(e) => setEmail(e.target.value)} type="email" placeholder="Email address" /> : tab === "tasks" ? <Input value={email} onChange={(e) => setEmail(e.target.value)} type="datetime-local" /> : tab === "deals" ? <Input value={value} onChange={(e) => setValue(e.target.value)} type="number" min="0" placeholder="Deal value" /> : null}
        {tab === "contacts" || tab === "deals" ? <Input value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Company" /> : tab === "tasks" ? <Input value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Description (optional)" /> : null}
        {tab === "deals" ? <select className="h-9 rounded-md border border-slate-200 bg-white px-3 text-sm" value={stageId} onChange={(e) => setStageId(e.target.value)}>{(stages.data ?? []).map((stage) => <option key={stage.id} value={stage.id}>{stage.name}</option>)}</select> : null}
        <Button type="submit" disabled={create.isPending} className="gap-2"><Plus size={14} />Add {tab.slice(0, -1)}</Button>
      </form>
      {records.isLoading ? <div className="p-8 text-sm text-slate-500">Loading CRM records…</div> : tab === "deals" ? (
        <div className="flex gap-3 overflow-x-auto p-4">{(stages.data ?? []).map((stage) =>
          <section key={stage.id} className="w-64 shrink-0 rounded-xl bg-slate-50 p-3">
            <div className="mb-3 flex items-center justify-between"><h3 className="text-sm font-semibold text-slate-800">{stage.name}</h3><span className="rounded-full bg-white px-2 py-0.5 text-xs text-slate-500">{grouped.get(stage.id)?.length ?? 0}</span></div>
            <div className="space-y-2">{(grouped.get(stage.id) ?? []).map((deal) => <article key={deal.id} className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm"><p className="text-sm font-semibold">{deal.name}</p><p className="mt-1 text-xs text-slate-500">{deal.company_name || "No company linked"}</p><p className="mt-2 text-xs font-semibold text-emerald-700">{Number(deal.value || 0).toLocaleString()}</p><select aria-label={`Move ${deal.name}`} className="mt-3 h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-xs" value={deal.stage_id || stage.id} onChange={(e) => moveDeal.mutate({ id: deal.id, nextStage: e.target.value })}>{(stages.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></article>)}</div>
          </section>
        )}</div>
      ) : (records.data ?? []).length ? <div className="divide-y divide-slate-100">{(records.data ?? []).map((record) => <div key={record.id} className="flex items-center justify-between gap-3 px-4 py-3"><div><p className="text-sm font-medium text-slate-900">{record.name || record.title}</p><p className="text-xs text-slate-500">{record.email || record.company_name || record.description || record.status || " "}</p></div><span className="text-xs text-slate-500">{record.due_at ? new Date(record.due_at).toLocaleString() : ""}</span></div>)}</div> : <div className="p-10 text-center text-sm text-slate-500">No {tab} yet. Add your first record above.</div>}
    </Surface>
    {create.isError ? <p role="alert" className="text-sm text-red-600">{create.error instanceof Error ? create.error.message : "Could not create record."}</p> : null}
  </div>;
}
