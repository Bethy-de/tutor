import { Link } from "react-router-dom";
import { Empty, Loadable } from "../../components/ui";
import { useData } from "../../hooks/useData";
import { etb } from "../../services/api";

type Counts = Record<"pending_requests" | "pending_applications" | "bank_releases" | "pending_payments" | "active_jobs" | "assigned_jobs" | "teachers" | "revenue", number>;

export default function Overview() {
  const state = useData<Counts>("/admin/overview", 15000);
  return (
    <>
      <h1>Overview</h1>
      <Loadable state={state}>{(c) => (
        <>
          <h2 className="mt-6 mb-2">Waiting for you</h2>
          <ul className="overflow-hidden rounded-xl border border-rule bg-white">
            {([["Parent requests to review", c.pending_requests, "requests"], ["Teacher applications to review", c.pending_applications, "applications"], ["Bank details to release", c.bank_releases, "applications"], ["Payments to verify", c.pending_payments, "payments"]] as const).map(([label, n, to]) => (
              <li key={label} className="border-b border-rule last:border-0">
                <Link to={to} className="flex items-center gap-4 px-4 py-3 hover:bg-paper">
                  <span className={`w-14 rounded-md py-1 text-center font-display text-2xl font-bold ${n ? "bg-mark text-ink-deep" : "text-text/40"}`}>{n}</span>
                  <span className="font-semibold">{label}</span>
                </Link>
              </li>
            ))}
          </ul>
          <h2 className="mt-8 mb-2">Platform</h2>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[["Verified commission", etb(c.revenue)], ["Open jobs", c.active_jobs], ["Assigned jobs", c.assigned_jobs], ["Registered teachers", c.teachers]].map(([k, v]) => (
              <div key={k} className="panel"><p className="text-text/65">{k}</p><p className="font-display text-2xl font-bold text-ink">{v}</p></div>
            ))}
          </div>
        </>
      )}</Loadable>
    </>
  );
}

type Row = { label: string; value: number };

function Bars({ title, rows, format = String }: { title: string; rows: Row[]; format?: (n: number) => string }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <section className="panel">
      <h2 className="mb-3">{title}</h2>
      {rows.length === 0 && <Empty title="No data yet" />}
      <ul className="space-y-2">
        {rows.map((r) => (
          <li key={r.label} className="grid grid-cols-[minmax(0,11rem)_1fr_auto] items-center gap-3">
            <span className="truncate" title={r.label}>{r.label.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}</span>
            <span className="h-3 rounded-r bg-ink" style={{ width: `${(r.value / max) * 100}%` }} />
            <span className="font-semibold tabular-nums">{format(r.value)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Reports() {
  const state = useData<{ jobs_by_status: Row[]; requests_by_sub_city: Row[]; revenue_by_month: Row[] }>("/admin/reports");
  return (
    <>
      <h1>Reports and analytics</h1>
      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <Loadable state={state}>{(d) => (
          <>
            <Bars title="Verified commission by month" rows={d.revenue_by_month} format={etb} />
            <Bars title="Requests by sub-city" rows={d.requests_by_sub_city} />
            <Bars title="Jobs by status" rows={d.jobs_by_status} />
          </>
        )}</Loadable>
      </div>
    </>
  );
}
