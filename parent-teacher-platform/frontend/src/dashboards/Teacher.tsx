import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import JobSlip from "../components/JobSlip";
import LocationMap from "../components/Map";
import Shell from "../components/Shell";
import { ActionButton, Badge, Button, Empty, Facts, Field, Loadable, buttonClass, useToast } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useData } from "../hooks/useData";
import { api, etb } from "../services/api";
import type { Application, Me, Teacher } from "../types";

const stages = ["Applied", "Approved", "Pay commission", "Payment check", "Assigned"];
const stageOf: Record<string, number> = { PENDING_ADMIN_APPROVAL: 0, APPROVED: 1, PAYMENT_PENDING: 2, PAYMENT_SUBMITTED: 3, PAYMENT_VERIFIED: 4 };

function Upload({ id, reload }: { id: number; reload: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/teacher/applications/${id}/payment`, new FormData(e.currentTarget));
      toast("Screenshot sent for checking");
      reload();
    } catch (err) { toast((err as Error).message, true); }
    finally { setBusy(false); }
  }
  return (
    <form onSubmit={send} className="mt-3 flex flex-wrap items-end gap-3">
      <Field label="Payment screenshot"><input className="field" type="file" name="screenshot" accept="image/jpeg,image/png,image/webp" required /></Field>
      <Button type="submit" busy={busy}>Upload screenshot</Button>
    </form>
  );
}

export default function MyApplications() {
  const apps = useData<Application[]>("/teacher/applications", 20000);
  return (
    <Shell wide>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1>My applications</h1>
        <Link to="/teacher/jobs" className={buttonClass()}>Browse open jobs</Link>
      </div>
      <div className="mt-6 space-y-6">
        <Loadable state={apps}>{(list) => list.length ? list.map((a) => {
          const last = a.payments.at(-1);
          return (
            <section key={a.id} className="space-y-2">
              <JobSlip job={a.job}><Badge status={a.status} /></JobSlip>
              <div className="panel">
                {a.status !== "REJECTED" && (
                  <ol className="grid grid-cols-5 gap-1.5 text-xs sm:text-sm">
                    {stages.map((s, i) => <li key={s} className={`border-t-4 pt-1.5 ${i <= stageOf[a.status] ? "border-pass font-semibold" : "border-rule text-text/55"}`}>{s}</li>)}
                  </ol>
                )}
                {a.status === "REJECTED" && <p>Not accepted.{a.rejection_reason && ` Reason: ${a.rejection_reason}`}</p>}
                {a.status === "PENDING_ADMIN_APPROVAL" && a.info_request && (
                  <div className="mt-3 rounded-lg bg-mark/25 p-3">
                    <p className="font-semibold">The administrator asks: {a.info_request}</p>
                    {a.info_response ? <p>You answered: {a.info_response}</p> :
                      <div className="mt-2"><ActionButton label="Send answer" title="Answer the question" input="Your answer" required done="Answer sent"
                        run={async (text) => { await api.post(`/teacher/applications/${a.id}/info`, { text }); apps.reload(); }} /></div>}
                  </div>
                )}
                {a.status === "APPROVED" && <p className="mt-3">Approved. Payment details appear here once an administrator releases them.</p>}
                {a.bank && (
                  <div className="mt-4">
                    <h3 className="mb-2">Pay {etb(a.commission_amount)} to</h3>
                    <Facts items={[["Bank", a.bank.bank_name], ["Account holder", a.bank.holder_name], ["Account number", <span className="text-lg tabular-nums">{a.bank.account_number}</span>]]} />
                    {a.bank.instructions && <p className="mt-2 whitespace-pre-line">{a.bank.instructions}</p>}
                  </div>
                )}
                {a.status === "PAYMENT_PENDING" && <>
                  {last?.status === "REJECTED" && <p className="mt-3 font-semibold text-margin">Last screenshot was not verified: {last.rejection_reason}</p>}
                  <Upload id={a.id} reload={apps.reload} />
                </>}
                {a.status === "PAYMENT_SUBMITTED" && <p className="mt-3">We are checking your payment against the bank record.</p>}
                {a.parent_contact && (
                  <div className="mt-4 space-y-3">
                    <h3>Family contact (private, do not share)</h3>
                    <Facts items={[["Parent", a.parent_contact.name], ["Phone", <a className="underline" href={`tel:${a.parent_contact.phone}`}>{a.parent_contact.phone}</a>], ["Map", <a className="underline" href={a.parent_contact.maps_url} target="_blank" rel="noreferrer">Open in Google Maps</a>]]} />
                    <LocationMap point={a.parent_contact} />
                  </div>
                )}
              </div>
            </section>
          );
        }) : <Empty title="No applications yet">Find a job near you and apply.</Empty>}</Loadable>
      </div>
    </Shell>
  );
}

const textFields: [keyof Teacher, string, number][] = [
  ["qualification", "Educational qualification", 120], ["institution", "University or institution", 160],
  ["field_of_study", "Department or field of study", 160], ["subjects", "Subjects you can teach", 400],
  ["residential_area", "Area you live in", 160],
];

export function Profile() {
  const { me, setMe } = useAuth();
  const profile = useData<Teacher | null>("/teacher/profile");
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    for (const k of ["photo", "cv"]) if (!(data.get(k) as File).size) data.delete(k);
    setBusy(true);
    try {
      await api.put("/teacher/profile", data);
      setMe(await api.get<Me>("/auth/me"));
      toast("Profile saved");
      profile.reload();
    } catch (err) { toast((err as Error).message, true); }
    finally { setBusy(false); }
  }

  return (
    <Shell>
      <h1>Your teacher profile</h1>
      <Loadable state={profile}>{(p) => (
        <form onSubmit={save} className="panel mt-5 space-y-4">
          <p>{me!.full_name}, {me!.phone}</p>
          {p?.has_photo && <img src="/api/teacher/profile/photo" alt="Your profile" className="size-24 rounded-full object-cover" />}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Age"><input className="field" name="age" type="number" min={18} max={80} required defaultValue={p?.age} /></Field>
            <Field label="Gender (optional)">
              <select className="field" name="gender" defaultValue={p?.gender ?? ""}><option value="">Not stated</option><option>Female</option><option>Male</option><option>Prefer not to say</option></select>
            </Field>
            {textFields.map(([name, label, max]) => <Field key={name} label={label}><input className="field" name={name} required maxLength={max} defaultValue={p?.[name] as string} /></Field>)}
          </div>
          <Field label="Teaching experience"><textarea className="field" name="experience" rows={4} required maxLength={2000} defaultValue={p?.experience} /></Field>
          <Field label="Profile picture" hint={p?.has_photo ? "Choose a file only to replace it" : "JPG, PNG or WEBP, up to 5 MB"}>
            <input className="field" type="file" name="photo" accept="image/jpeg,image/png,image/webp" required={!p?.has_photo} />
          </Field>
          <Field label="CV or supporting document (optional)" hint={p?.has_cv ? "A document is on file. Choose one to replace it." : "PDF or image"}>
            <input className="field" type="file" name="cv" accept="application/pdf,image/jpeg,image/png" />
          </Field>
          <Button type="submit" busy={busy}>Save profile</Button>
        </form>
      )}</Loadable>
    </Shell>
  );
}
