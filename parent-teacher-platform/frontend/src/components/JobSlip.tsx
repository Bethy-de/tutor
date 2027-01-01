import type { ReactNode } from "react";
import { etb } from "../services/api";
import type { Job } from "../types";

/** One tutoring opportunity. Pay sits in the margin column so a list can be scanned by it. */
export default function JobSlip({ job, children }: { job: Job; children?: ReactNode }) {
  return (
    <article className="grid overflow-hidden rounded-md border border-rule bg-white sm:grid-cols-[11rem_1fr]">
      <div className="border-b-2 border-margin/60 p-4 sm:border-b-0 sm:border-r-2">
        <p className="font-display text-3xl font-bold text-ink">{job.hourly_rate.toLocaleString()}</p>
        <p className="text-sm">ETB per hour</p>
        <p className="mt-2 text-sm text-text/70">{etb(job.monthly_payment)} a month</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-4 p-4">
        <div>
          <h3>{job.neighborhood}, {job.sub_city}</h3>
          <p>{job.children} {job.children === 1 ? "child" : "children"}, {job.days_per_week} days a week, {job.hours_per_day} hours a day</p>
          <p className="text-sm text-text/65">Job {job.code}</p>
        </div>
        {children}
      </div>
    </article>
  );
}
