import { Link, useParams } from "react-router-dom";
import LocationMap from "../../components/Map";
import { ActionButton, Badge, Facts, Loadable } from "../../components/ui";
import { useData } from "../../hooks/useData";
import { api, etb, when } from "../../services/api";
import type { ParentRequest } from "../../types";
import { ApplicationActions } from "./Applications";
import { DataTable, Listing } from "./shared";

const open = (r: ParentRequest) => <Link className="font-semibold text-ink underline" to={`/admin/requests/${r.request_id}`}>{r.code}</Link>;

export function Requests({ rejected }: { rejected?: boolean }) {
  return (
    <Listing<ParentRequest> key={String(rejected)} title={rejected ? "Rejected requests" : "Parent requests"} path="/admin/requests"
      fixed={rejected ? { status: "REJECTED" } : {}} statuses={rejected ? undefined : ["PENDING_ADMIN_APPROVAL", "APPROVED", "PUBLISHED", "REJECTED"]}
      search="Search job ID, parent, neighborhood" empty="No requests here">
      {(items) => <DataTable head={["Job ID", "Parent", "Area", "Schedule", "Rate", rejected ? "Reason" : "Status", "Received"]} rows={items}
        keyOf={(r) => ({ key: r.request_id, cells: [open(r), r.contact.name, `${r.neighborhood}, ${r.sub_city}`, `${r.days_per_week} days × ${r.hours_per_day} h`, etb(r.hourly_rate),
          rejected ? r.rejection_reason || "No reason recorded" : <Badge status={r.request_status} />, when(r.created_at)] })} />}
    </Listing>
  );
}

export function RequestDetail() {
  const { id } = useParams();
  const state = useData<ParentRequest>(`/admin/requests/${Number(id)}`);
  return (
    <Loadable state={state}>{(r) => {
      const act = (verb: string, text?: string) => api.post(`/admin/requests/${r.request_id}/${verb}`, { text }).then(state.reload);
      return (
        <>
          <div className="flex flex-wrap items-center gap-3"><h1>Request {r.code}</h1><Badge status={r.request_status} /><Badge status={r.status} /></div>
          <div className="mt-4 flex flex-wrap gap-3">
            {r.request_status === "PENDING_ADMIN_APPROVAL" ? <>
              <ActionButton label="Approve and publish" variant="pass" title={`Publish ${r.code}?`} message="The job is posted to the public channel without the parent's name, phone or map point." done="Approved" run={() => act("approve")} />
              <ActionButton label="Reject" variant="danger" title={`Reject ${r.code}?`} input="Internal reason (the parent does not see this)" done="Rejected" run={(t) => act("reject", t)} />
            </> : <>
              {r.status === "ASSIGNED" && <ActionButton label="Close job" title="Close this job?" message="Use this when the placement is complete." done="Closed" run={() => api.post(`/admin/jobs/${r.id}/close`).then(state.reload)} />}
              {["PUBLISHED", "APPLICATION_IN_PROGRESS", "PAYMENT_PENDING"].includes(r.status) && <ActionButton label="Cancel job" variant="danger" title="Cancel this job?" message="Open applications are rejected and the channel post is marked closed. If a teacher already sent money, arrange the refund yourself." input="Reason" done="Cancelled" run={(text) => api.post(`/admin/jobs/${r.id}/cancel`, { text }).then(state.reload)} />}
            </>}
          </div>
          <div className="mt-5 grid gap-4 xl:grid-cols-2">
            <section className="panel">
              <h2 className="mb-3">Parent and schedule</h2>
              <Facts items={[["Name", r.contact.name], ["Phone", <a className="underline" href={`tel:${r.contact.phone}`}>{r.contact.phone}</a>], ["Area", `${r.neighborhood}, ${r.sub_city}`], ["Children", r.children], ["Days per week", r.days_per_week], ["Hours per day", r.hours_per_day], ["Hourly rate", etb(r.hourly_rate)], ["Monthly estimate", etb(r.monthly_payment)], ["Commission", etb(r.commission_amount)], ["Teacher keeps", etb(r.teacher_amount)], ["Received", when(r.created_at)], ...(r.rejection_reason ? [["Rejection reason", r.rejection_reason] as [string, string]] : [])]} />
            </section>
            <section className="panel">
              <h2 className="mb-3">Home location (private)</h2>
              <LocationMap point={r.contact} />
              <a className="mt-2 inline-block underline" href={r.contact.maps_url} target="_blank" rel="noreferrer">Open in Google Maps</a>
            </section>
          </div>
          {!!r.applications?.length && (
            <section className="mt-6">
              <h2 className="mb-2">Applications</h2>
              <DataTable head={["Teacher", "Status", "Actions"]} rows={r.applications}
                keyOf={(a) => ({ key: a.id, cells: [<Link className="underline" to={`/admin/applications/${a.id}`}>{a.teacher.full_name}</Link>, <Badge status={a.status} />, <ApplicationActions a={a} reload={state.reload} />] })} />
            </section>
          )}
        </>
      );
    }}</Loadable>
  );
}
