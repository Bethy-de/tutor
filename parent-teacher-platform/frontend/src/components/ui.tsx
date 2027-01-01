import { createContext, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { words } from "../services/api";

const variants = {
  primary: "bg-ink text-white hover:bg-ink-deep",
  accent: "bg-mark text-ink-deep hover:brightness-95",
  outline: "border border-ink/35 bg-white text-ink hover:border-ink",
  pass: "bg-pass text-white hover:brightness-110",
  danger: "border border-margin bg-white text-margin hover:bg-margin hover:text-white",
};
export const buttonClass = (variant: keyof typeof variants = "primary") =>
  `inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 font-semibold disabled:opacity-50 ${variants[variant]}`;

export function Button({ variant = "primary", busy, children, className = "", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={busy || rest.disabled} className={`${buttonClass(variant)} ${className}`}>
      {busy && <span className="size-4 animate-spin rounded-full border-2 border-current border-r-transparent" aria-hidden />}
      {children}
    </button>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold text-ink-deep">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-text/70">{hint}</span>}
    </label>
  );
}

const tones: Record<string, string> = {
  green: "bg-pass/12 text-pass", red: "bg-margin/10 text-[#a82d26]", yellow: "bg-mark/35 text-[#6b5200]",
  blue: "bg-ink/10 text-ink", grey: "bg-slate-200 text-slate-700",
};
const statusTone: Record<string, string> = {
  PENDING_ADMIN_APPROVAL: "yellow", PAYMENT_SUBMITTED: "yellow", SUBMITTED: "yellow", PENDING: "yellow",
  REJECTED: "red", CANCELLED: "red", PUBLISHED: "blue", APPROVED: "blue", APPLICATION_IN_PROGRESS: "blue",
  PAYMENT_PENDING: "blue", VERIFIED: "green", PAYMENT_VERIFIED: "green", ASSIGNED: "green", CLOSED: "grey",
};
export const Badge = ({ status }: { status: string }) => (
  <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-sm font-semibold ${tones[statusTone[status] ?? "grey"]}`}>{words(status)}</span>
);

export const Spinner = () => (
  <div role="status" className="flex justify-center p-10">
    <span className="size-8 animate-spin rounded-full border-4 border-ink border-r-transparent" />
    <span className="sr-only">Loading</span>
  </div>
);

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="rounded-xl border-2 border-dashed border-rule bg-white p-8 text-center">
    <h3>{title}</h3>
    {children && <div className="mt-2 text-text/70">{children}</div>}
  </div>
);

export function Loadable<T>({ state, children }: {
  state: { data?: T; error: string; loading: boolean; reload: () => void }; children: (data: T) => ReactNode;
}) {
  if (state.data !== undefined) return <>{children(state.data)}</>;
  if (state.error) return <Empty title={state.error}><Button variant="outline" onClick={state.reload}>Try again</Button></Empty>;
  return <Spinner />;
}

export const Facts = ({ items }: { items: [string, ReactNode][] }) => (
  <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1.5">
    {items.map(([k, v]) => (<div key={k} className="contents"><dt className="text-text/65">{k}</dt><dd className="min-w-0 break-words font-medium">{v}</dd></div>))}
  </dl>
);

/* ---------- toasts ---------- */
type Toast = { id: number; text: string; bad: boolean };
const ToastCtx = createContext<(text: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, bad }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), bad ? 7000 : 4000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="fixed inset-x-4 bottom-4 z-[1000] flex flex-col items-end gap-2">
        {toasts.map((t) => (
          <div key={t.id} className={`max-w-sm rounded-lg px-4 py-3 font-medium text-white shadow-lg ${t.bad ? "bg-[#a82d26]" : "bg-pass"}`}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------- confirmation dialog ---------- */
export function ActionButton({ label, title, message, variant = "primary", input, required, check, run, done }: {
  label: string; title: string; message?: ReactNode; variant?: keyof typeof variants;
  input?: string; required?: boolean; check?: string;
  run: (text: string) => Promise<unknown>; done?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  useEffect(() => { if (open) ref.current?.showModal(); }, [open]);

  async function confirm() {
    setBusy(true);
    try {
      await run(text.trim());
      if (done) toast(done);
      setOpen(false);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button variant={variant} onClick={() => { setText(""); setChecked(false); setOpen(true); }}>{label}</Button>
      {open && (
        <dialog ref={ref} onClose={() => setOpen(false)} className="m-auto w-[min(92vw,30rem)] rounded-xl p-6 text-left text-text">
          <h2>{title}</h2>
          {message && <div className="mt-2">{message}</div>}
          {input && (
            <div className="mt-4"><Field label={input}>
              <textarea className="field" rows={3} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
            </Field></div>
          )}
          {check && (
            <label className="mt-4 flex items-start gap-3 rounded-lg bg-mark/25 p-3 font-medium">
              <input type="checkbox" className="mt-1 size-4" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
              {check}
            </label>
          )}
          <div className="mt-6 flex justify-end gap-3">
            <Button variant="outline" onClick={() => setOpen(false)}>Go back</Button>
            <Button variant={variant} busy={busy} disabled={(required && !text.trim()) || (!!check && !checked)} onClick={confirm}>{label}</Button>
          </div>
        </dialog>
      )}
    </>
  );
}
