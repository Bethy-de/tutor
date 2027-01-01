import { Link, useParams } from "react-router-dom";
import { Badge } from "../../components/ui";
import { etb } from "../../services/api";
import type { ParentRequest } from "../../types";
import { DataTable, Listing } from "./shared";

const views: Record<string, [string, string, string[]]> = {
  active: ["Active jobs", "PUBLISHED,APPLICATION_IN_PROGRESS,PAYMENT_PENDING", ["PUBLISHED", "APPLICATION_IN_PROGRESS", "PAYMENT_PENDING"]],
  assigned: ["Assigned jobs", "ASSIGNED", []],
  closed: ["Closed jobs", "CLOSED,CANCELLED", ["CLOSED", "CANCELLED"]],
};

export default function Jobs() {
  const { view = "active" } = useParams();
  const [title, status, filters] = views[view] ?? views.active;
  return (
    <Listing<ParentRequest> key={view} title={title} path="/admin/jobs" fixed={{ status }} statuses={filters.length ? filters : undefined}
      search="Search job ID, parent, rate" empty={`No ${title.toLowerCase()} yet`}>
      {(items) => <DataTable head={["Job ID", "Area", "Rate", "Commission", view === "active" ? "Applications" : "Teacher", "Status"]} rows={items}
        keyOf={(j) => ({ key: j.id, cells: [<Link className="font-semibold text-ink underline" to={`/admin/requests/${j.request_id}`}>{j.code}</Link>, `${j.neighborhood}, ${j.sub_city}`, etb(j.hourly_rate), etb(j.commission_amount), view === "active" ? j.applications_count : j.teacher_name || "None", <Badge status={j.status} />] })} />}
    </Listing>
  );
}
