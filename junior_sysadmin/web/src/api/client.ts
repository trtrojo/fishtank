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
const post = (body?: unknown): RequestInit =>
  ({ method: "POST", headers: { "Content-Type": "application/json" },
     body: body === undefined ? undefined : JSON.stringify(body) });
const patch = (body: unknown): RequestInit =>
  ({ method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const del: RequestInit = { method: "DELETE" };

const P = (slug: string) => `/api/projects/${slug}`;

export const api = {
  projects: {
    list: () => req<any[]>("/api/projects"),
    create: (name: string) => req("/api/projects", post({ name })),
    remove: (slug: string) => req(`${P(slug)}`, del),
    events: (slug: string) => req<any[]>(`${P(slug)}/events`),
  },
  goldens: {
    list: (slug: string) => req<any[]>(`${P(slug)}/goldens`),
    create: (slug: string, b: { name: string; install_iso: string; disk_size_gb: number }) =>
      req(`${P(slug)}/goldens`, post(b)),
    start: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/start`, post()),
    stop: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/stop`, post({ force: true })),
    finalize: (slug: string, id: string) =>
      req(`${P(slug)}/goldens/${id}/finalize`, post({ confirm_generalized: true })),
    clone: (slug: string, id: string, name: string) =>
      req(`${P(slug)}/goldens/${id}/clone`, post({ name })),
    remove: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}`, del),
  },
  slots: {
    list: (slug: string) => req<any[]>(`${P(slug)}/slots`),
    create: (slug: string, b: { name: string; hostname: string; golden_id: string; role?: string }) =>
      req(`${P(slug)}/slots`, post(b)),
    edit: (slug: string, id: string, b: { hostname?: string; role?: string | null }) =>
      req(`${P(slug)}/slots/${id}`, patch(b)),
    deploy: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/deploy`, post()),
    undeploy: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/undeploy`, post()),
    start: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/start`, post()),
    stop: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/stop`, post({ force: true })),
    reset: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/reset`, post()),
    remove: (slug: string, id: string) => req(`${P(slug)}/slots/${id}`, del),
  },
  managements: {
    list: (slug: string) => req<any[]>(`${P(slug)}/managements`),
    create: (slug: string, b: { name: string; install_iso?: string; disk_size_gb: number; ram_mb: number; cpu: number; external_nic?: { mode: string } | null }) =>
      req(`${P(slug)}/managements`, post(b)),
    edit: (slug: string, id: string, b: { external_nic?: { mode: string } | null; cd?: string | null; hardware?: { ram_mb: number; cpu: number } }) =>
      req(`${P(slug)}/managements/${id}`, patch(b)),
    start: (slug: string, id: string) => req(`${P(slug)}/managements/${id}/start`, post()),
    stop: (slug: string, id: string) => req(`${P(slug)}/managements/${id}/stop`, post({ force: true })),
    remove: (slug: string, id: string) => req(`${P(slug)}/managements/${id}`, del),
  },
  snapshots: {
    create: (slug: string, mid: string, b: { label: string; description?: string }) =>
      req(`${P(slug)}/managements/${mid}/snapshots`, post(b)),
    restore: (slug: string, mid: string, sid: string) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}/restore`, post()),
    protect: (slug: string, mid: string, sid: string, prot: boolean) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}`, patch({ protected: prot })),
    remove: (slug: string, mid: string, sid: string) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}`, del),
  },
  control: {
    vms: (slug: string) => req<any[]>(`${P(slug)}/vms`),
    power: (slug: string, action: string, vms: { id: string; kind: string }[]) =>
      req<{ results: { id: string; ok: boolean; error?: string }[] }>(`${P(slug)}/power`, post({ action, vms })),
  },
  isos: {
    list: (slug: string) =>
      req<{ name: string; size: number; mounted_by: { kind: string; id: string; name: string }[] }[]>(`${P(slug)}/isos`),
    upload: (slug: string, file: File) =>
      req<{ name: string; size: number }>(
        `${P(slug)}/isos?name=${encodeURIComponent(file.name)}`,
        { method: "POST", body: file }),
    remove: (slug: string, name: string) =>
      req<void>(`${P(slug)}/isos/${encodeURIComponent(name)}`, del),
  },
  cd: {
    set: (slug: string, b: { kind: string; id: string; iso: string | null }) =>
      req<{ ok: boolean; applied_live: boolean }>(`${P(slug)}/cd`, post(b)),
  },
  consoleBasePath: (slug: string, consoleSeg: string, id: string) =>
    `/api/projects/${slug}/${consoleSeg}/${id}/console`,
  screenshotUrl: (slug: string, consoleSeg: string, id: string, tick: number) =>
    `/api/projects/${slug}/${consoleSeg}/${id}/console/screenshot?t=${tick}`,
};
