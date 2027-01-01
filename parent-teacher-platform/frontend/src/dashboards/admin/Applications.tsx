import { Link, useParams } from "react-router-dom";
import { ActionButton, Badge, Facts, Loadable } from "../../components/ui";
import { useData } from "../../hooks/useData";
import { api, etb, when } from "../../services/api";
import type { AdminApplication } from "../../types";
import { DataTable, Listing } from "./shared";

export function ApplicationActions({ a, reload }: { a: AdminApplication; reload: () => void }) {
  const act = (verb: string, text?: string) => api.post(`/admin/applications/${a.id}/${verb}`, { text }).then(reload);
  const who = a.teacher.full_name;
  return (
    <div className="flex flex-wrap gap-2">
      {a.status === "PENDING_ADMIN_APPROVAL" && <>
        <ActionButton label="Approve" variant="pass" title={`Approve ${who}?`} message={`They hold ${a.job.code} until they pay or you withdraw them.`} done="Application approved" run={() => act("approve")} />
        <ActionButton label="Ask for info" variant="outline" title="Request more information" input="Question for the teacher" required done="Question sent" run={(t) => act("request-info", t)} />
      </>}
      {a.status === "APPROVED" && <ActionButton label="Release bank details" variant="pass" title="Send bank details?" message={`${who} receives the active account and the amount ${etb(a.commission_amount)}.`} done="Bank details released" run={() => act("release-bank")} />}
      {["PENDING_ADMIN_APPROVAL", "APPROVED", "PAYMENT_PENDING"].includes(a.status) &&
        <ActionButton label={a.status === "PENDING_ADMIN_APPROVAL" ? "Reject" : "Withdraw"} variant="danger" title={`Remove ${who} from ${a.job.code}?`} input="Reason (the teacher sees this)" done="Application rejected" run={(t) => act("reject", t)} />}
      {a.status === "PAYMENT_SUBMITTED" && <Link className="font-semibold underline" to="/admin/payments">Check payment</Link>}
    </div>
  );
}

export function Applications() {
  return (
    <Listing<AdminApplication> title="Teacher applications" path="/admin/applications" search="Search job ID, teacher, subject" empty="No applications here"
      statuses={["PENDING_ADMIN_APPROVAL", "APPROVED", "PAYMENT_PENDING", "PAYMENT_SUBMITTED", "PAYMENT_VERIFIED", "REJECTED"]}>
      {(items, reload) => <DataTable head={["Teacher", "Job", "Subjects", "Commission", "Status", "Actions"]} rows={items}
        keyOf={(a) => ({ key: a.id, cells: [<Link className="font-semibold text-ink underline" to={`/admin/applications/${a.id}`}>{a.teacher.full_name}</Link>, a.job.code, a.teacher.subjects, etb(a.commission_amount), <Badge status={a.status} />, <ApplicationActions a={a} reload={reload} />] })} />}
    </Listing>
  );
}

export function ApplicationDetail() {
  const { id } = useParams();
  const state = useData<AdminApplication>(`/admin/applications/${Number(id)}`, 15000);
  return (
    <Loadable state={state}>{(a) => {
      const t = a.teacher;
      return (
        <>
          <div className="flex flex-wrap items-center gap-3"><h1>{t.full_name}</h1><Badge status={a.status} /></div>
          <p className="mt-1">Applied for {a.job.code} ({a.job.neighborhood}, {a.job.sub_city}) on {when(a.created_at)}</p>
          <div className="mt-4"><ApplicationActions a={a} reload={state.reload} /></div>
          <section className="panel mt-5 max-w-3xl">
            {t.has_photo && <img src={`/api/admin/teachers/${t.id}/photo`} alt={t.full_name} className="mb-4 size-28 rounded-full object-cover" />}
            <Facts items={[["Phone", t.phone], ["Age", t.age], ["Gender", t.gender || "Not stated"], ["Qualification", t.qualification], ["Institution", t.institution], ["Field", t.field_of_study], ["Subjects", t.subjects], ["Experience", t.experience], ["Lives in", t.residential_area], ["Telegram", t.telegram_linked ? "Linked" : "Not linked"], ["CV", t.has_cv ? <a className="underline" href={`/api/admin/teachers/${t.id}/cv`}>Download</a> : "None"], ["Note", a.cover_note || "None"], ...(a.info_request ? [["You asked", a.info_request], ["They answered", a.info_response || "Waiting"]] as [string, string][] : [])]} />
          </section>
        </>
      );
    }}</Loadable>
  );
}
