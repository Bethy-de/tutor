import { useState, type FormEvent } from "react";
import { ActionButton, Badge, Button, Empty, Field, Loadable, useToast } from "../../components/ui";
import { useData } from "../../hooks/useData";
import { api, when } from "../../services/api";
import type { SubCity } from "../../types";
import { DataTable, Listing } from "./shared";

function useRun(reload: () => void) {
  const toast = useToast();
  return async (work: () => Promise<unknown>, done: string) => {
    try { await work(); toast(done); reload(); return true; }
    catch (e) { toast((e as Error).message, true); return false; }
  };
}

/* ---------- locations ---------- */
function Rename({ name, active, path, reload }: { name: string; active: boolean; path: string; reload: () => void }) {
  const run = useRun(reload);
  return (
    <span className="inline-flex gap-1">
      <ActionButton label="Rename" variant="outline" title={`Rename ${name}`} input="New name" required done="Renamed" run={(n) => api.put(path, { name: n, is_active: active }).then(reload)} />
      <Button variant={active ? "danger" : "outline"} onClick={() => run(() => api.put(path, { name, is_active: !active }), active ? "Hidden from forms" : "Shown in forms")}>{active ? "Hide" : "Show"}</Button>
    </span>
  );
}

export function Locations() {
  const state = useData<SubCity[]>("/admin/locations");
  const run = useRun(state.reload);
  function add(e: FormEvent<HTMLFormElement>, path: string, key: "name" | "names", done: string) {
    e.preventDefault();
    const form = e.currentTarget;
    run(() => api.post(path, { [key]: new FormData(form).get(key) }), done).then((ok) => ok && form.reset());
  }
  return (
    <>
      <h1>Location management</h1>
      <p className="mt-1">The starting list is not complete or official. Check it and add what is missing. Hidden entries stay on old requests.</p>
      <form onSubmit={(e) => add(e, "/admin/sub-cities", "name", "Sub-city added")} className="my-4 flex flex-wrap gap-3">
        <input className="field max-w-xs" name="name" required minLength={2} placeholder="New sub-city name" aria-label="New sub-city name" />
        <Button type="submit">Add sub-city</Button>
      </form>
      <Loadable state={state}>{(cities) => (
        <div className="space-y-3">
          {cities.map((c) => (
            <details key={c.id} className="panel">
              <summary className="cursor-pointer font-semibold">{c.name} ({c.neighborhoods.length} neighborhoods){!c.is_active && ", hidden"}</summary>
              <div className="mt-3"><Rename name={c.name} active={!!c.is_active} path={`/admin/sub-cities/${c.id}`} reload={state.reload} /></div>
              <ul className="my-3 divide-y divide-rule">
                {c.neighborhoods.map((n) => (
                  <li key={n.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span className={n.is_active ? "" : "text-text/50 line-through"}>{n.name}</span>
                    <Rename name={n.name} active={!!n.is_active} path={`/admin/neighborhoods/${n.id}`} reload={state.reload} />
                  </li>
                ))}
              </ul>
              <form onSubmit={(e) => add(e, `/admin/sub-cities/${c.id}/neighborhoods`, "names", "Neighborhoods added")} className="space-y-2">
                <Field label="Add neighborhoods" hint="One per line. Paste a long list at once."><textarea className="field max-w-md" name="names" rows={3} required /></Field>
                <Button type="submit">Add</Button>
              </form>
            </details>
          ))}
        </div>
      )}</Loadable>
    </>
  );
}

/* ---------- bank accounts ---------- */
interface Bank { id: number; bank_name: string; holder_name: string; account_number: string; instructions: string; is_active: boolean }

export function Banks() {
  const state = useData<Bank[]>("/admin/bank-accounts");
  const run = useRun(state.reload);
  const [editing, setEditing] = useState<Bank | null>(null);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const body = { ...Object.fromEntries(f), is_active: f.has("is_active") };
    if (await run(() => (editing ? api.put(`/admin/bank-accounts/${editing.id}`, body) : api.post("/admin/bank-accounts", body)), "Account saved")) {
      setEditing(null);
      form.reset();
    }
  }
  return (
    <>
      <h1>Bank account management</h1>
      <p className="mt-1">The active account is sent privately to a teacher when you release bank details.</p>
      <div className="mt-4">
        <Loadable state={state}>{(list) => list.length ? <DataTable head={["Bank", "Account holder", "Number", "Use", ""]} rows={list}
          keyOf={(b) => ({ key: b.id, cells: [b.bank_name, b.holder_name, b.account_number, b.is_active ? <Badge status="VERIFIED" /> : "Inactive", <Button variant="outline" onClick={() => setEditing(b)}>Edit</Button>] })} />
          : <Empty title="No bank account yet">Add one before releasing details to any teacher.</Empty>}</Loadable>
      </div>
      <form key={editing?.id ?? "new"} onSubmit={save} className="panel mt-5 max-w-xl space-y-3">
        <h2>{editing ? "Edit account" : "Add account"}</h2>
        <Field label="Bank name"><input className="field" name="bank_name" required defaultValue={editing?.bank_name} /></Field>
        <Field label="Account holder name"><input className="field" name="holder_name" required defaultValue={editing?.holder_name} /></Field>
        <Field label="Account number"><input className="field" name="account_number" required minLength={5} defaultValue={editing?.account_number} /></Field>
        <Field label="Payment instructions"><textarea className="field" name="instructions" rows={3} defaultValue={editing?.instructions} /></Field>
        <label className="flex items-center gap-2"><input type="checkbox" name="is_active" defaultChecked={editing ? editing.is_active : true} /> Use this account for new payments</label>
        <div className="flex gap-3"><Button type="submit">Save account</Button>{editing && <Button variant="outline" onClick={() => setEditing(null)}>Stop editing</Button>}</div>
      </form>
    </>
  );
}

/* ---------- telegram ---------- */
interface TelegramStatus { configured: Record<string, boolean>; queue: Record<string, number>; failures: { id: number; kind: string; attempts: number; error: string; created_at: string }[] }
const names: Record<string, string> = { bot_token: "Bot token", bot_username: "Bot username", channel_id: "Public channel ID", admin_group_id: "Admin group ID", webhook_secret: "Webhook secret", webhook_url: "Webhook URL", admin_ids: "Admin Telegram IDs" };

export function Telegram() {
  const state = useData<TelegramStatus>("/admin/telegram", 10000);
  const run = useRun(state.reload);
  return (
    <>
      <h1>Telegram settings</h1>
      <p className="mt-1">Secrets are set in the server's .env file and are never shown here. "Set" means a value exists, not that Telegram accepted it.</p>
      <Loadable state={state}>{(d) => (
        <>
          <ul className="panel mt-4 max-w-xl divide-y divide-rule">
            {Object.entries(d.configured).map(([k, ok]) => <li key={k} className="flex justify-between py-2"><span>{names[k]}</span><strong className={ok ? "text-pass" : "text-margin"}>{ok ? "Set" : "Missing"}</strong></li>)}
          </ul>
          <p className="mt-4">Messages: {d.queue.PENDING ?? 0} waiting, {d.queue.SENT ?? 0} sent, {d.queue.FAILED ?? 0} failed, {d.queue.CANCELLED ?? 0} no longer needed or no Telegram link.</p>
          {d.failures.length > 0 && (
            <div className="mt-4 space-y-3">
              <Button onClick={() => run(() => api.post("/admin/telegram/retry-failed"), "Queued again")}>Retry failed messages</Button>
              <DataTable head={["Message", "Attempts", "Error", "Created"]} rows={d.failures} keyOf={(f) => ({ key: f.id, cells: [f.kind.replaceAll("_", " "), f.attempts, f.error, when(f.created_at)] })} />
            </div>
          )}
        </>
      )}</Loadable>
    </>
  );
}

/* ---------- audit + settings ---------- */
interface Log { id: number; actor: string; action: string; entity: string; entity_id: number | null; details: object; created_at: string }

export function Audit() {
  return (
    <Listing<Log> title="Audit log" path="/admin/audit-logs" search="Search action or actor" empty="Nothing recorded">
      {(items) => <DataTable head={["When", "Who", "Action", "Record", "Details"]} rows={items}
        keyOf={(l) => ({ key: l.id, cells: [when(l.created_at), l.actor, l.action, `${l.entity} ${l.entity_id ?? ""}`, <code className="text-xs break-all">{JSON.stringify(l.details)}</code>] })} />}
    </Listing>
  );
}

export function Settings() {
  const state = useData<{ platform_name: string; support_phone: string }>("/admin/settings");
  const run = useRun(state.reload);
  return (
    <>
      <h1>Admin settings</h1>
      <Loadable state={state}>{(s) => (
        <form className="panel mt-4 max-w-xl space-y-3" onSubmit={(e) => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.currentTarget)); run(() => api.put("/admin/settings", f), "Settings saved"); }}>
          <Field label="Platform name" hint="Shown on the website. Reload to see the change."><input className="field" name="platform_name" maxLength={80} defaultValue={s.platform_name} /></Field>
          <Field label="Support phone"><input className="field" name="support_phone" maxLength={40} defaultValue={s.support_phone} /></Field>
          <Button type="submit">Save settings</Button>
        </form>
      )}</Loadable>
      <form className="panel mt-4 max-w-xl space-y-3" onSubmit={async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        if (await run(() => api.post("/auth/password", Object.fromEntries(new FormData(form))), "Password changed")) form.reset();
      }}>
        <h2>Change your password</h2>
        <Field label="Current password"><input className="field" type="password" name="current_password" required autoComplete="current-password" /></Field>
        <Field label="New password" hint="At least 8 characters"><input className="field" type="password" name="new_password" required minLength={8} autoComplete="new-password" /></Field>
        <Button type="submit">Change password</Button>
      </form>
    </>
  );
}
