import { useEffect, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Shell from "./components/Shell";
import { Empty, Spinner, buttonClass } from "./components/ui";
import AdminLayout from "./dashboards/admin/Layout";
import { Applications, ApplicationDetail } from "./dashboards/admin/Applications";
import AdminJobs from "./dashboards/admin/Jobs";
import { Audit, Banks, Locations, Settings, Telegram } from "./dashboards/admin/Manage";
import Overview, { Reports } from "./dashboards/admin/Overview";
import Payments from "./dashboards/admin/Payments";
import { RequestDetail, Requests } from "./dashboards/admin/Requests";
import { MyRequests, NewRequest } from "./dashboards/Parent";
import MyApplications, { Profile } from "./dashboards/Teacher";
import { homeFor, useAuth } from "./hooks/useAuth";
import Account from "./pages/Account";
import Auth, { TelegramLogin } from "./pages/Auth";
import Home from "./pages/Home";
import Jobs, { JobDetail } from "./pages/Jobs";
import type { Role } from "./types";

/** Convenience only: the server enforces roles on every request. */
function Only({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { me, ready } = useAuth();
  const { pathname } = useLocation();
  if (!ready) return <Spinner />;
  if (!me) return <Navigate to={`/login?next=${encodeURIComponent(pathname)}`} replace />;
  if (!roles.includes(me.role)) return <Navigate to={homeFor(me)} replace />;
  return <>{children}</>;
}

export default function App() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  const parent = (el: ReactNode) => <Only roles={["PARENT"]}>{el}</Only>;
  const teacher = (el: ReactNode) => <Only roles={["TEACHER"]}>{el}</Only>;
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Auth />} />
      <Route path="/register" element={<Auth register />} />
      <Route path="/telegram-login" element={<TelegramLogin />} />
      <Route path="/jobs" element={<Jobs />} />
      <Route path="/jobs/:id" element={<JobDetail />} />
      <Route path="/account" element={<Only roles={["PARENT", "TEACHER"]}><Account /></Only>} />
      <Route path="/parent" element={parent(<MyRequests />)} />
      <Route path="/parent/new" element={parent(<NewRequest />)} />
      <Route path="/teacher" element={teacher(<MyApplications />)} />
      <Route path="/teacher/jobs" element={teacher(<Jobs />)} />
      <Route path="/teacher/profile" element={teacher(<Profile />)} />
      <Route path="/admin" element={<Only roles={["ADMIN"]}><AdminLayout /></Only>}>
        <Route index element={<Overview />} />
        <Route path="requests" element={<Requests />} />
        <Route path="requests/:id" element={<RequestDetail />} />
        <Route path="rejected" element={<Requests rejected />} />
        <Route path="applications" element={<Applications />} />
        <Route path="applications/:id" element={<ApplicationDetail />} />
        <Route path="payments" element={<Payments />} />
        <Route path="jobs/:view" element={<AdminJobs />} />
        <Route path="locations" element={<Locations />} />
        <Route path="banks" element={<Banks />} />
        <Route path="telegram" element={<Telegram />} />
        <Route path="reports" element={<Reports />} />
        <Route path="audit" element={<Audit />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Shell><Empty title="Page not found"><Link className={buttonClass()} to="/">Go to the start page</Link></Empty></Shell>} />
    </Routes>
  );
}
