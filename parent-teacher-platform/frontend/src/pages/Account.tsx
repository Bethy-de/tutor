import { useState, type FormEvent } from "react";
import Shell from "../components/Shell";
import { Button, Field, useToast } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { Me } from "../types";

export default function Account() {
  const { me, setMe } = useAuth();
  const toast = useToast();
  const [url, setUrl] = useState("");

  async function link() {
    try { setUrl((await api.post<{ url: string }>("/auth/telegram-link")).url); }
    catch (e) { toast((e as Error).message, true); }
  }
  async function password(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      setMe(await api.post<Me>("/auth/password", Object.fromEntries(new FormData(form))));
      form.reset();
      toast("Password saved");
    } catch (err) { toast((err as Error).message, true); }
  }

  return (
    <Shell>
      <h1>Account</h1>
      <section className="panel mt-6">
        <h2>Telegram notifications</h2>
        {me!.telegram_linked ? <p className="mt-2">Telegram is linked. Updates arrive in your bot chat.</p> : (
          <>
            <p className="mt-2">Link Telegram to get approvals, payment details and assignments as messages. Without it, check this website for updates.</p>
            <div className="mt-4">
              {url ? <a href={url} target="_blank" rel="noreferrer" className="font-bold text-ink underline">Open Telegram and press Start (link valid 15 minutes)</a>
                   : <Button onClick={link}>Link Telegram</Button>}
            </div>
          </>
        )}
      </section>
      <form onSubmit={password} className="panel mt-4 space-y-4">
        <h2>{me!.has_password ? "Change password" : "Set a password"}</h2>
        {me!.has_password && <Field label="Current password"><input className="field" type="password" name="current_password" required autoComplete="current-password" /></Field>}
        <Field label="New password" hint="At least 8 characters"><input className="field" type="password" name="new_password" required minLength={8} autoComplete="new-password" /></Field>
        <Button type="submit">Save password</Button>
      </form>
    </Shell>
  );
}
