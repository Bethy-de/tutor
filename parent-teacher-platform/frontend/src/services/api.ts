export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: { "X-Requested-With": "ptm", ...(body && !form ? { "Content-Type": "application/json" } : {}) },
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the server. Check your connection and try again.", 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    const message = Array.isArray(d)
      ? d.map((e: { loc: string[]; msg: string }) => `${String(e.loc.at(-1)).replaceAll("_", " ")}: ${e.msg}`).join(". ")
      : d || "Something went wrong on the server. Try again.";
    throw new ApiError(message, res.status);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
};

export const etb = (n: number) => `${n.toLocaleString("en-US", { maximumFractionDigits: 2 })} ETB`;
export const when = (s: string | null) =>
  s ? new Date(s).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Addis_Ababa" }) : "";
export const words = (s: string) => s.charAt(0) + s.slice(1).toLowerCase().replaceAll("_", " ");
