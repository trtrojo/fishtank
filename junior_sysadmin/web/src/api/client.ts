export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(url: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
const post = (_url: string, body?: unknown): RequestInit =>
  ({ method: "POST", headers: { "Content-Type": "application/json" },
     body: body === undefined ? undefined : JSON.stringify(body) });
const _patch = (_url: string, body: unknown): RequestInit =>
  ({ method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
void _patch; // reserved for Task 6
const del: RequestInit = { method: "DELETE" };

const P = (slug: string) => `/api/projects/${slug}`;

export const api = {
  projects: {
    list: () => req<any[]>("/api/projects"),
    create: (name: string) => req("/api/projects", post("/api/projects", { name })),
    remove: (slug: string) => req(`${P(slug)}`, del),
    events: (slug: string) => req<any[]>(`${P(slug)}/events`),
  },
  goldens: {
    list: (slug: string) => req<any[]>(`${P(slug)}/goldens`),
    create: (slug: string, b: { name: string; install_iso: string; disk_size_gb: number }) =>
      req(`${P(slug)}/goldens`, post("", b)),
    start: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/start`, post("")),
    stop: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/stop`, post("", { force: true })),
    finalize: (slug: string, id: string) =>
      req(`${P(slug)}/goldens/${id}/finalize`, post("", { confirm_generalized: true })),
    clone: (slug: string, id: string, name: string) =>
      req(`${P(slug)}/goldens/${id}/clone`, post("", { name })),
    remove: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}`, del),
  },
};
