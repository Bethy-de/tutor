import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import Shell from "../components/Shell";
import { Button, Empty, Field, Spinner, useToast } from "../components/ui";
import { homeFor, useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { Me } from "../types";

export default function Auth({ register }: { register?: boolean }) {
  const [params, setParams] = useSearchParams();
  const role = params.get("role") === "TEACHER" ? "TEACHER" : "PARENT";
  const { me, setMe } = useAuth();
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const next = params.get("next");
  const safeNext = next?.startsWith("/") && !next.startsWith("//") ? next : null;

  // Signing in updates `me`, so this redirect is the single place that chooses where to go next.
  const firstStep = register && me ? ({ PARENT: "/parent/new", TEACHER: "/teacher/profile" } as Record<string, string>)[me.role] : null;
  if (me) return <Navigate to={safeNext ?? firstStep ?? homeFor(me)} replace />;

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    try {
      setMe(await api.post<Me>(register ? "/auth/register" : "/auth/login", register ? { ...f, role } : f));
    } catch (err) {
      toast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell>
      <form onSubmit={submit} className="panel mx-auto max-w-md space-y-4">
        <h1>{register ? "Create your account" : "Sign in"}</h1>
        {register && (
          <div role="radiogroup" aria-label="I am" className="grid grid-cols-2 gap-2">
            {[["PARENT", "I need a teacher"], ["TEACHER", "I am a teacher"]].map(([v, label]) => (
              <button type="button" role="radio" aria-checked={role === v} key={v} onClick={() => setParams({ role: v })}
                className={`rounded-lg border-2 p-3 font-semibold ${role === v ? "border-ink bg-ink/5 text-ink" : "border-rule"}`}>{label}</button>
            ))}
          </div>
        )}
        {register && <Field label="Full name"><input className="field" name="full_name" required minLength={3} maxLength={120} autoComplete="name" /></Field>}
        <Field label="Phone number"><input className="field" name="phone" type="tel" required placeholder="0911 234 567" autoComplete="tel" /></Field>
        <Field label="Password" hint={register ? "At least 8 characters" : undefined}>
          <input className="field" name="password" type="password" required minLength={register ? 8 : 1} autoComplete={register ? "new-password" : "current-password"} />
        </Field>
        <Button type="submit" busy={busy} className="w-full">{register ? "Create account" : "Sign in"}</Button>
        <p className="text-center">
          {register ? <Link className="font-semibold text-ink underline" to="/login">I already have an account</Link>
                    : <Link className="font-semibold text-ink underline" to="/register">Create a new account</Link>}
        </p>
      </form>
    </Shell>
  );
}

/** One-time sign-in link from the bot. The token is in the URL fragment so it never reaches server logs. */
export function TelegramLogin() {
  const { setMe } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const used = useRef(false);
  useEffect(() => {
    if (used.current) return;
    used.current = true;
    const token = window.location.hash.slice(1);
    window.history.replaceState(null, "", window.location.pathname);
    api.post<Me>("/auth/token", { token }).then((me) => { setMe(me); navigate(homeFor(me), { replace: true }); })
      .catch((e: Error) => setError(e.message));
  }, [navigate, setMe]);
  return <Shell>{error ? <Empty title={error} /> : <Spinner />}</Shell>;
}
