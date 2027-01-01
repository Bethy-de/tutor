import { ActionButton, Badge, Facts } from "../../components/ui";
import { api, etb, when } from "../../services/api";
import type { AdminPayment } from "../../types";
import { Listing } from "./shared";

export default function Payments() {
  return (
    <Listing<AdminPayment> title="Payment verification" path="/admin/payments" statuses={["SUBMITTED", "VERIFIED", "REJECTED"]}
      search="Search job ID, teacher, reference" empty="No payments to show">
      {(items, reload) => (
        <div className="space-y-4">
          {items.map((p) => (
            <article key={p.id} className="panel grid gap-5 md:grid-cols-[12rem_1fr]">
              <a href={`/api/admin/payments/${p.id}/screenshot`} target="_blank" rel="noreferrer">
                <img src={`/api/admin/payments/${p.id}/screenshot`} alt={`Screenshot from ${p.teacher_name}`} className="h-56 w-full rounded-lg border border-rule bg-paper object-contain" />
              </a>
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2"><h2>{p.job_code}: {etb(p.expected_amount)} expected</h2><Badge status={p.status} /></div>
                <div className="mt-2"><Facts items={[["Teacher", `${p.teacher_name}, ${p.teacher_phone}`], ["Calculation", `${p.hourly_rate} × ${p.hours_per_day} h × ${p.days_per_week} days × ${p.weeks} weeks = ${etb(p.monthly_payment)}, ${p.commission_percent}% = ${etb(p.expected_amount)}`], ["Uploaded", when(p.created_at)],
                  ...(p.transaction_ref ? [["Bank reference", p.transaction_ref] as [string, string]] : []), ...(p.rejection_reason ? [["Rejected because", p.rejection_reason] as [string, string]] : []), ...(p.reviewed_by ? [["Reviewed", `${p.reviewed_by}, ${when(p.reviewed_at)}`] as [string, string]] : [])]} /></div>
                {p.status === "SUBMITTED" && (
                  <div className="mt-4 flex flex-wrap gap-3">
                    <ActionButton label="Verify payment" variant="pass" title={`Verify ${etb(p.expected_amount)} from ${p.teacher_name}`}
                      message="This assigns the job and sends the family's contact and location to the teacher. It cannot be undone."
                      input="Transaction reference from the bank's record" required check="I found this money in our bank record, not only in the screenshot."
                      done="Payment verified and job assigned"
                      run={(ref) => api.post(`/admin/payments/${p.id}/verify`, { transaction_ref: ref, confirmed_in_bank_record: true }).then(reload)} />
                    <ActionButton label="Reject payment" variant="danger" title="Reject this screenshot?" input="Reason (the teacher sees this)" required done="Payment rejected"
                      run={(text) => api.post(`/admin/payments/${p.id}/reject`, { text }).then(reload)} />
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </Listing>
  );
}
