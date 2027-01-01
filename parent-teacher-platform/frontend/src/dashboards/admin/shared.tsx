import { useState, type ReactNode } from "react";
import { Button, Empty, Loadable } from "../../components/ui";
import { useData } from "../../hooks/useData";
import type { Paged } from "../../types";

export function DataTable<T>({ head, rows, keyOf }: { head: string[]; rows: T[]; keyOf: (r: T) => { key: number; cells: ReactNode[] } }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-rule bg-white">
      <table className="w-full text-left">
        <thead className="border-b-2 border-rule text-ink-deep">
          <tr>{head.map((h) => <th key={h} className="whitespace-nowrap px-3 py-2.5 font-semibold">{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const { key, cells } = keyOf(r);
            return <tr key={key} className="border-b border-rule/70 last:border-0 hover:bg-paper">
              {cells.map((c, i) => <td key={i} className="px-3 py-2.5 align-top">{c}</td>)}
            </tr>;
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Search + status filter + pagination around any paged admin endpoint. */
export function Listing<T>({ title, path, fixed = {}, statuses, search, empty, children }: {
  title: string; path: string; fixed?: Record<string, string>; statuses?: string[]; search: string; empty: string;
  children: (items: T[], reload: () => void) => ReactNode;
}) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ ...fixed, ...(status && { status }), q, page: String(page) });
  const state = useData<Paged<T>>(`${path}?${params}`, 15000);
  return (
    <>
      <h1>{title}</h1>
      <div className="my-4 flex flex-wrap gap-3">
        <input className="field max-w-xs" type="search" placeholder={search} aria-label={search} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        {statuses && (
          <select className="field max-w-56" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            {statuses.map((s) => <option key={s} value={s}>{s.replaceAll("_", " ").toLowerCase()}</option>)}
          </select>
        )}
      </div>
      <Loadable state={state}>{(d) => d.items.length ? (
        <>
          {children(d.items, state.reload)}
          <div className="mt-3 flex items-center justify-end gap-3">
            <span>{d.total} total, page {d.page} of {Math.max(1, Math.ceil(d.total / d.page_size))}</span>
            <Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button variant="outline" disabled={page * d.page_size >= d.total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        </>
      ) : <Empty title={empty} />}</Loadable>
    </>
  );
}
