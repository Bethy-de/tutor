import { Link, NavLink, useNavigate } from "react-router-dom";
import type { ReactNode } from "react";
import { homeFor, useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import { buttonClass } from "./ui";

export function useLogout() {
  const { setMe } = useAuth();
  const navigate = useNavigate();
  return async () => { await api.post("/auth/logout").catch(() => {}); setMe(null); navigate("/"); };
}

const link = ({ isActive }: { isActive: boolean }) =>
  `whitespace-nowrap border-b-3 py-2 font-semibold ${isActive ? "border-margin text-ink" : "border-transparent text-text/70 hover:text-ink"}`;

/** Header and width for public, parent and teacher pages. The admin console has its own layout. */
export default function Shell({ children, wide }: { children: ReactNode; wide?: boolean }) {
  const { me, config } = useAuth();
  const logout = useLogout();
  const nav: [string, string][] =
    me?.role === "PARENT" ? [["/parent", "My requests"], ["/parent/new", "Find a teacher"]]
    : me?.role === "TEACHER" ? [["/teacher/jobs", "Open jobs"], ["/teacher", "My applications"], ["/teacher/profile", "Profile"]]
    : [["/jobs", "Tutoring jobs"]];
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-rule bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-7 px-4 py-2">
          <Link to="/" className="mr-auto py-2 font-display text-xl font-extrabold text-ink">{config.platform_name}</Link>
          <nav className="order-3 flex w-full gap-6 overflow-x-auto sm:order-none sm:w-auto">
            {nav.map(([to, label]) => <NavLink key={to} to={to} end className={link}>{label}</NavLink>)}
            {me && <NavLink to={me.role === "ADMIN" ? homeFor(me) : "/account"} className={link}>{me.role === "ADMIN" ? "Admin" : "Account"}</NavLink>}
          </nav>
          {me ? <button className="py-2 font-semibold text-text/70 hover:text-margin" onClick={logout}>Sign out</button>
              : <Link to="/login" className={buttonClass("outline")}>Sign in</Link>}
        </div>
      </header>
      <main className={`mx-auto w-full flex-1 px-4 py-8 ${wide ? "max-w-5xl" : "max-w-3xl"}`}>{children}</main>
      <footer className="px-4 py-6 text-center text-sm text-text/60">
        Home tutoring in Addis Ababa.{config.support_phone && ` Support: ${config.support_phone}`}
      </footer>
    </div>
  );
}
