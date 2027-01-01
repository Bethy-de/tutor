import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useLogout } from "../../components/Shell";
import { useAuth } from "../../hooks/useAuth";

const groups: [string, string][][] = [
  [["", "Overview"]],
  [["requests", "Parent requests"], ["applications", "Teacher applications"], ["payments", "Payment verification"]],
  [["jobs/active", "Active jobs"], ["jobs/assigned", "Assigned jobs"], ["jobs/closed", "Closed jobs"], ["rejected", "Rejected requests"]],
  [["locations", "Locations"], ["banks", "Bank accounts"], ["telegram", "Telegram"]],
  [["reports", "Reports"], ["audit", "Audit log"], ["settings", "Settings"]],
];

export default function AdminLayout() {
  const { config, me } = useAuth();
  const logout = useLogout();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); }, [pathname]);
  return (
    <div className="min-h-screen bg-[#eef1f7] text-[0.95rem] lg:grid lg:grid-cols-[15rem_1fr]">
      <aside className="bg-ink-deep text-white lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-4">
          <Link to="/admin" className="font-display text-lg font-extrabold">{config.platform_name} admin</Link>
          <button className="rounded border border-white/40 px-3 py-1 lg:hidden" aria-expanded={open} onClick={() => setOpen(!open)}>Menu</button>
        </div>
        <nav className={`${open ? "block" : "hidden"} pb-4 lg:block`}>
          {groups.map((g, i) => (
            <div key={i} className="border-t border-white/15 py-2">
              {g.map(([to, label]) => (
                <NavLink key={to} to={`/admin/${to}`.replace(/\/$/, "")} end={!to}
                  className={({ isActive }) => `block border-l-4 px-4 py-1.5 ${isActive ? "border-mark bg-white/10 font-semibold" : "border-transparent text-white/75 hover:text-white"}`}>{label}</NavLink>
              ))}
            </div>
          ))}
          <div className="border-t border-white/15 px-5 pt-3 text-white/75">
            <p>{me?.full_name}</p>
            <button className="mt-1 underline hover:text-white" onClick={logout}>Sign out</button>
          </div>
        </nav>
      </aside>
      <main className="min-w-0 p-4 lg:p-8"><Outlet /></main>
    </div>
  );
}
