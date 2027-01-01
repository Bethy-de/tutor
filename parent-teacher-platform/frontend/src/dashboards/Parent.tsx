import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import LocationSelect from "../components/LocationSelect";
import LocationMap from "../components/Map";
import Shell from "../components/Shell";
import { Badge, Button, Empty, Facts, Field, Loadable, buttonClass, useToast } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useData } from "../hooks/useData";
import { api, etb, when } from "../services/api";
import type { ParentRequest, SubCity } from "../types";

export function MyRequests() {
  const requests = useData<ParentRequest[]>("/parent/requests", 20000);
  return (
    <Shell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1>My requests</h1>
        <Link to="/parent/new" className={buttonClass()}>Find a teacher</Link>
      </div>
      <div className="mt-6 space-y-4">
        <Loadable state={requests}>{(list) => list.length ? list.map((r) => (
          <article key={r.request_id} className="sheet">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2>{r.neighborhood}, {r.sub_city}</h2>
              <Badge status={r.status === "ASSIGNED" || r.status === "CLOSED" ? r.status : r.request_status} />
            </div>
            <p className="mt-2 leading-8">Request {r.code}, sent {when(r.created_at)}<br />
              {r.children} {r.children === 1 ? "child" : "children"}, {r.days_per_week} days a week, {r.hours_per_day} hours a day at {etb(r.hourly_rate)} an hour</p>
            {r.request_status === "REJECTED" && <p className="mt-2 font-semibold text-margin">We could not approve this request. Contact support or send a corrected one.</p>}
            {r.teacher && (
              <div className="mt-4 rounded-lg border border-pass/40 bg-white p-4">
                <h3 className="mb-2">Your teacher</h3>
                <Facts items={[["Name", r.teacher.name], ["Phone", <a className="underline" href={`tel:${r.teacher.phone}`}>{r.teacher.phone}</a>], ["Qualification", r.teacher.qualification], ["Subjects", r.teacher.subjects]]} />
              </div>
            )}
          </article>
        )) : <Empty title="You have not asked for a teacher yet">Send your first request. It takes about two minutes.</Empty>}</Loadable>
      </div>
    </Shell>
  );
}

const steps = ["Your details", "Schedule and pay", "Area", "Home location", "Check and send"];

export function NewRequest() {
  const { me } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const cities = useData<SubCity[]>("/locations");
  const key = useMemo(() => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`, []);
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [f, setF] = useState({ full_name: me!.full_name, phone: me!.phone ?? "", children: "1", days_per_week: "3", hours_per_day: "2", hourly_rate: "", city: "" as number | "", hood: "" as number | "" });
  const [point, setPoint] = useState<{ latitude: number; longitude: number } | null>(null);
  const [locating, setLocating] = useState(false);
  const bind = (k: keyof typeof f) => ({ className: "field", required: true, value: f[k], onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }) });
  const monthly = Number(f.hourly_rate) * Number(f.hours_per_day) * Number(f.days_per_week) * 4;
  const city = cities.data?.find((c) => c.id === f.city);
  const hood = city?.neighborhoods.find((h) => h.id === f.hood);

  function locate() {
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => { setPoint({ latitude: p.coords.latitude, longitude: p.coords.longitude }); setLocating(false); },
      () => { toast("We could not read your location. Tap your home on the map instead.", true); setLocating(false); },
      { enableHighAccuracy: true, timeout: 15000 });
  }

  async function next(e: FormEvent) {
    e.preventDefault();
    if (step === 3 && !point) return toast("Mark your home on the map first", true);
    if (step < 4) return setStep(step + 1);
    setBusy(true);
    try {
      const { city: _, hood: neighborhood_id, ...rest } = f;
      const r = await api.post<ParentRequest>("/parent/requests", { ...rest, children: Number(f.children), days_per_week: Number(f.days_per_week), neighborhood_id, ...point, idempotency_key: key });
      setDone(r.code);
    } catch (err) {
      toast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  if (done) return (
    <Shell>
      <div className="sheet text-center">
        <h1>Request sent</h1>
        <p className="mt-3 leading-8">Your job ID is <strong>{done}</strong>. We will review it and tell you when it is posted.</p>
        <Button className="mt-6" onClick={() => navigate("/parent")}>See my requests</Button>
      </div>
    </Shell>
  );

  return (
    <Shell>
      <h1>Find a teacher</h1>
      <ol className="mt-4 grid grid-cols-5 gap-1.5" aria-label="Progress">
        {steps.map((s, i) => <li key={s} aria-current={i === step ? "step" : undefined} className={`h-2 rounded-full ${i <= step ? "bg-ink" : "bg-rule"}`}><span className="sr-only">{s}</span></li>)}
      </ol>
      <form onSubmit={next} className="panel mt-5 space-y-4">
        <h2>{steps[step]}</h2>
        {step === 0 && <>
          <Field label="Full name"><input {...bind("full_name")} minLength={3} maxLength={120} /></Field>
          <Field label="Phone number" hint="Shared only with the teacher assigned to you"><input {...bind("phone")} type="tel" placeholder="0911 234 567" /></Field>
        </>}
        {step === 1 && <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Number of children"><input {...bind("children")} type="number" min={1} max={10} /></Field>
            <Field label="Days per week"><input {...bind("days_per_week")} type="number" min={1} max={7} /></Field>
            <Field label="Hours per day"><input {...bind("hours_per_day")} type="number" min={0.5} max={8} step={0.5} /></Field>
            <Field label="Pay per hour (ETB)"><input {...bind("hourly_rate")} type="number" min={50} max={10000} step="any" /></Field>
          </div>
          {monthly > 0 && <p className="rounded-lg bg-mark/25 p-3 font-semibold">About {etb(monthly)} a month (4 weeks)</p>}
        </>}
        {step === 2 && <div className="grid gap-4 sm:grid-cols-2">
          <LocationSelect cities={cities.data ?? []} cityId={f.city} hoodId={f.hood} onChange={(c, h) => setF({ ...f, city: c, hood: h })} />
        </div>}
        {step === 3 && <>
          <p>Tap your home on the map, or use your current location if you are at home now. This point is never published.</p>
          <Button variant="outline" busy={locating} onClick={locate}>Use my current location</Button>
          <LocationMap point={point} onPick={setPoint} />
          <p className="text-sm">{point ? `Marked: ${point.latitude.toFixed(5)}, ${point.longitude.toFixed(5)}` : "No location marked yet"}</p>
        </>}
        {step === 4 && <>
          <Facts items={[["Name", f.full_name], ["Phone", f.phone], ["Children", f.children], ["Days per week", f.days_per_week], ["Hours per day", f.hours_per_day], ["Pay per hour", etb(Number(f.hourly_rate))], ["Estimated monthly", etb(monthly)], ["Area", `${hood?.name}, ${city?.name}`]]} />
          <LocationMap point={point} />
        </>}
        <div className="flex justify-between pt-2">
          {step > 0 ? <Button variant="outline" onClick={() => setStep(step - 1)}>Back</Button> : <span />}
          <Button type="submit" busy={busy}>{step === 4 ? "Send request" : "Continue"}</Button>
        </div>
      </form>
    </Shell>
  );
}
