import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import JobSlip from "../components/JobSlip";
import LocationSelect from "../components/LocationSelect";
import Shell from "../components/Shell";
import { ActionButton, Button, Empty, Facts, Field, Loadable, buttonClass } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useData } from "../hooks/useData";
import { api, etb } from "../services/api";
import type { Job, SubCity } from "../types";

const blank = { city: "" as number | "", hood: "" as number | "", rate: "", days: "", hours: "" };

export default function Jobs() {
  const [f, setF] = useState(blank);
  const [page, setPage] = useState(1);
  const cities = useData<SubCity[]>("/locations");
  const query = new URLSearchParams(Object.entries({ sub_city_id: f.city, neighborhood_id: f.hood, min_rate: f.rate, max_days: f.days, max_hours: f.hours, page })
    .filter(([, v]) => v !== "").map(([k, v]) => [k, String(v)]));
  const jobs = useData<Job[]>(`/jobs?${query}`, 30000);
  const set = (patch: Partial<typeof blank>) => { setF({ ...f, ...patch }); setPage(1); };

  return (
    <Shell wide>
      <h1>Open tutoring jobs</h1>
      <div className="panel mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <LocationSelect optional cities={cities.data ?? []} cityId={f.city} hoodId={f.hood} onChange={(city, hood) => set({ city, hood })} />
        <Field label="Pay at least (ETB/hour)"><input className="field" type="number" min={0} value={f.rate} onChange={(e) => set({ rate: e.target.value })} /></Field>
        <Field label="Days a week, at most">
          <select className="field" value={f.days} onChange={(e) => set({ days: e.target.value })}>
            <option value="">Any</option>{[1, 2, 3, 4, 5, 6, 7].map((n) => <option key={n}>{n}</option>)}
          </select>
        </Field>
        <Field label="Hours a day, at most">
          <select className="field" value={f.hours} onChange={(e) => set({ hours: e.target.value })}>
            <option value="">Any</option>{[1, 1.5, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}
          </select>
        </Field>
      </div>
      <div className="mt-5 space-y-3">
        <Loadable state={jobs}>{(list) => list.length ? (
          <>
            {list.map((j) => <JobSlip key={j.id} job={j}><Link to={`/jobs/${j.id}`} className={buttonClass()}>View and apply</Link></JobSlip>)}
            <div className="flex justify-center gap-3">
              {page > 1 && <Button variant="outline" onClick={() => setPage(page - 1)}>Previous</Button>}
              {list.length === 30 && <Button variant="outline" onClick={() => setPage(page + 1)}>Next</Button>}
            </div>
          </>
        ) : <Empty title="No jobs match these filters"><Button variant="outline" onClick={() => set(blank)}>Clear filters</Button></Empty>}</Loadable>
      </div>
    </Shell>
  );
}

export function JobDetail() {
  const { id } = useParams();
  const { me } = useAuth();
  const navigate = useNavigate();
  const job = useData<Job>(`/jobs/${Number(id)}`);
  return (
    <Shell>
      <Loadable state={job}>{(j) => (
        <>
          <h1>{j.neighborhood}, {j.sub_city}</h1>
          <div className="mt-5"><JobSlip job={j} /></div>
          <section className="panel mt-4">
            <h2>What you pay and keep</h2>
            <div className="mt-3"><Facts items={[
              ["Estimated monthly pay from the parent", etb(j.monthly_payment)],
              ["One-time platform commission (50%)", etb(j.commission_amount)],
              ["What remains from the first month", etb(j.teacher_amount)],
            ]} /></div>
            <p className="mt-3 text-sm text-text/70">The estimate is hourly rate × hours a day × days a week × 4 weeks. You pay only after your application is approved and payment details are released to you.</p>
          </section>
          <div className="mt-5">
            {!j.open ? <Empty title="This job is closed" /> :
              !me ? <Link className={buttonClass()} to={`/login?next=/jobs/${j.id}`}>Sign in to apply</Link> :
              me.role !== "TEACHER" ? <p>Sign in with a teacher account to apply.</p> :
              !me.has_teacher_profile ? <Link className={buttonClass()} to="/teacher/profile">Complete your profile to apply</Link> :
              <ActionButton label="Apply for this job" title={`Apply for ${j.code}?`} input="Note to the administrator (optional)"
                message="Your saved profile is sent with the application. Check it is up to date." done="Application sent"
                run={async (cover_note) => { await api.post(`/teacher/jobs/${j.id}/apply`, { cover_note }); navigate("/teacher"); }} />}
          </div>
        </>
      )}</Loadable>
    </Shell>
  );
}
