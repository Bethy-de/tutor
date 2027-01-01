import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";

/** Fetch a GET endpoint. `refreshMs` keeps it current when changes arrive from Telegram. */
export function useData<T>(path: string | null, refreshMs = 0) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(!!path);
  const latest = useRef(0);

  const load = useCallback(async (quiet = false) => {
    if (!path) return;
    const mine = ++latest.current;
    if (!quiet) setLoading(true);
    try {
      const value = await api.get<T>(path);
      if (mine === latest.current) { setData(value); setError(""); }
    } catch (e) {
      if (mine === latest.current) setError((e as Error).message);
    } finally {
      if (mine === latest.current) setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    setData(undefined);
    load();
    if (!refreshMs) return;
    const timer = setInterval(() => load(true), refreshMs);
    return () => clearInterval(timer);
  }, [load, refreshMs]);

  return { data, error, loading, reload: () => load(true) };
}
