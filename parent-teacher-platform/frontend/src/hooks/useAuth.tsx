import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../services/api";
import type { Config, Me } from "../types";

interface Auth { me: Me | null; ready: boolean; setMe: (m: Me | null) => void; config: Config }
const fallback: Config = { bot_username: "", platform_name: "Temari Bet", support_phone: "" };
const Ctx = createContext<Auth>(null!);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [config, setConfig] = useState(fallback);
  useEffect(() => {
    api.get<Me>("/auth/me").then(setMe).catch(() => {}).finally(() => setReady(true));
    api.get<Config>("/config").then(setConfig).catch(() => {});
  }, []);
  return <Ctx.Provider value={{ me, ready, setMe, config }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
export const homeFor = (me: Me) => ({ PARENT: "/parent", TEACHER: "/teacher", ADMIN: "/admin" })[me.role];
