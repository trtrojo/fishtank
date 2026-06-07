import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import { normGolden, normSlot, normMgmt, normEvent, kindMap } from "./normalize";
import type { Lab, Theme, ViewKind } from "../api/types";

const POLL_MS = 3000;
const EMPTY: Lab = { goldens: [], slots: [], mvms: [], events: [] };
const VERBS: Record<string, string> = { start: "STARTING", shutdown: "STOPPING", reboot: "REBOOTING", pause: "PAUSING", resume: "RESUMING" };
const splitUid = (uid: string) => { const [kind, id] = uid.split(":"); return { kind: kind as ViewKind, id }; };

export interface Failure { id: string; error: string; }

export function useLab() {
  const [theme, setThemeState] = useState<Theme>(
    () => (localStorage.getItem("jr.theme") as Theme) || "dark");
  const [projects, setProjects] = useState<string[]>([]);
  const [activeSlug, setActiveSlug] = useState<string>(
    () => localStorage.getItem("jr.slug") || "");
  const [lab, setLab] = useState<Lab>(EMPTY);
  const [view, setView] = useState("overview");
  const [consoleUid, setConsoleUid] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [inspectUid, setInspectUid] = useState<string | null>(null);
  const [isos, setIsos] = useState<{ name: string; size: number; mounted_by: { kind: string; id: string; name: string }[] }[]>([]);
  const [failures, setFailures] = useState<Failure[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const transitions = useRef<Map<string, string>>(new Map());

  useEffect(() => { localStorage.setItem("jr.theme", theme); }, [theme]);
  useEffect(() => { if (activeSlug) localStorage.setItem("jr.slug", activeSlug); }, [activeSlug]);

  useEffect(() => {
    api.projects.list().then((ps) => {
      const slugs = ps.map((p: any) => p.slug);
      setProjects(slugs);
      setActiveSlug((cur) => (cur && slugs.includes(cur) ? cur : slugs[0] ?? ""));
    }).catch((e) => setError(String(e)));
  }, []);

  useEffect(() => { setLoading(true); }, [activeSlug]);

  const reload = useCallback(async (slug: string) => {
    if (!slug) { setLab(EMPTY); setLoading(false); return; }
    try {
      const [gRaw, sRaw, mRaw, eRaw, iRaw] = await Promise.all([
        api.goldens.list(slug), api.slots.list(slug),
        api.managements.list(slug), api.projects.events(slug),
        api.isos.list(slug),
      ]);
      const goldens = gRaw.map(normGolden);
      const nameById = new Map(goldens.map((g) => [g.id, g.name]));
      const slots = sRaw.map((r: any) => normSlot(r, nameById.get(r.golden_id) ?? "?"));
      const mvms = mRaw.map(normMgmt);
      const events = eRaw.map(normEvent);
      setIsos(iRaw);
      const applyT = <T extends { id: string; transition?: string | null }>(arr: T[], k: ViewKind) =>
        arr.map((x) => ({ ...x, transition: transitions.current.get(`${k}:${x.id}`) ?? null }));
      setLab({ goldens: applyT(goldens, "golden"), slots: applyT(slots, "slot"),
        mvms: applyT(mvms, "mgmt"), events });
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    const tick = () => { if (alive) reload(activeSlug); };
    tick();
    const h = setInterval(tick, POLL_MS);
    return () => { alive = false; clearInterval(h); };
  }, [activeSlug, reload]);

  const findVm = useCallback((uid: string) => {
    const { kind, id } = splitUid(uid);
    const coll = kind === "golden" ? lab.goldens : kind === "slot" ? lab.slots : lab.mvms;
    return coll.find((x) => x.id === id);
  }, [lab]);

  const power = useCallback(async (action: string, uids: string | string[]) => {
    const list = Array.isArray(uids) ? uids : [uids];
    if (VERBS[action]) {
      list.forEach((u) => transitions.current.set(u, VERBS[action] + "…"));
      setLab((l) => withTransitions(l, transitions.current));
    }
    const vms = list.map((u) => { const { kind, id } = splitUid(u); return { id, kind: kindMap(kind).power }; });
    try {
      const { results } = await api.control.power(activeSlug, action, vms);
      const fails = results.filter((r) => !r.ok).map((r) => ({ id: r.id, error: r.error ?? "failed" }));
      if (fails.length) setFailures(fails);
    } catch (e) {
      setFailures(list.map((u) => ({ id: splitUid(u).id, error: e instanceof ApiError ? e.message : String(e) })));
    } finally {
      setTimeout(() => { list.forEach((u) => transitions.current.delete(u));
        reload(activeSlug); }, action === "reboot" ? 1500 : 1050);
    }
  }, [activeSlug, reload]);

  const run = useCallback(async (fn: () => Promise<unknown>) => {
    try { await fn(); } catch (e) {
      setFailures([{ id: "", error: e instanceof ApiError ? e.message : String(e) }]);
    } finally { await reload(activeSlug); }
  }, [activeSlug, reload]);

  return {
    theme, setTheme: setThemeState, activeSlug, projects, lab, error, loading, failures,
    dismissFailures: () => setFailures([]),
    switchProject: (slug: string) => { transitions.current.clear(); setActiveSlug(slug); setSelected([]); setInspectUid(null); setConsoleUid(null); setView("overview"); setIsos([]); },
    view, setView, consoleUid,
    openConsole: (uid: string) => { setConsoleUid(uid); setInspectUid(uid); setView("console"); },
    closeConsole: () => { setConsoleUid(null); setView("overview"); },
    selected,
    toggleSelect: (uid: string) => setSelected((s) => s.includes(uid) ? s.filter((x) => x !== uid) : [...s, uid]),
    clearSelect: () => setSelected([]),
    inspectUid, setInspect: setInspectUid, findVm, power,
    refresh: () => reload(activeSlug),
    kindMap,
    goldenCreate: (b: { name: string; iso: string; size: number }) =>
      run(() => api.goldens.create(activeSlug, { name: b.name, install_iso: b.iso, disk_size_gb: Number(b.size) || 20 })),
    goldenStartBuilder: (id: string) => power("start", `golden:${id}`),
    goldenFinalize: (id: string) => run(() => api.goldens.finalize(activeSlug, id)),
    goldenClone: (id: string, name: string) => run(() => api.goldens.clone(activeSlug, id, name)),
    goldenDelete: (id: string) => run(() => api.goldens.remove(activeSlug, id)),
    slotCreate: (b: { name: string; hostname: string; goldenId: string; role?: string }) =>
      run(() => api.slots.create(activeSlug, { name: b.name, hostname: b.hostname, golden_id: b.goldenId, role: b.role || undefined })),
    slotEdit: (id: string, b: { hostname?: string; role?: string | null }) => run(() => api.slots.edit(activeSlug, id, b)),
    slotDeploy: (id: string) => run(() => api.slots.deploy(activeSlug, id)),
    slotUndeploy: (id: string) => run(() => api.slots.undeploy(activeSlug, id)),
    slotReset: (id: string) => run(() => api.slots.reset(activeSlug, id)),
    slotStart: (id: string) => power("start", `slot:${id}`),
    slotStop: (id: string) => power("shutdown", `slot:${id}`),
    slotDelete: (id: string) => run(() => api.slots.remove(activeSlug, id)),
    mvmCreate: (b: { name: string; iso?: string; size: number; ram: number; cpu: number; nat: boolean }) =>
      run(() => api.managements.create(activeSlug, { name: b.name, install_iso: b.iso || undefined,
        disk_size_gb: Number(b.size) || 20, ram_mb: Number(b.ram) || 1024, cpu: Number(b.cpu) || 1,
        external_nic: b.nat ? { mode: "user" } : null })),
    mvmEdit: (id: string, b: { nat?: boolean; ram?: number; cpu?: number; cd?: string }) => run(() => {
      const body: any = {};
      if (b.nat !== undefined) body.external_nic = b.nat ? { mode: "user" } : null;
      if (b.ram != null || b.cpu != null) body.hardware = { ram_mb: Number(b.ram), cpu: Number(b.cpu) };
      if (b.cd !== undefined) body.cd = b.cd || null;
      return api.managements.edit(activeSlug, id, body);
    }),
    mvmStart: (id: string) => power("start", `mgmt:${id}`),
    mvmStop: (id: string) => power("shutdown", `mgmt:${id}`),
    mvmDelete: (id: string) => run(() => api.managements.remove(activeSlug, id)),
    snapCreate: (mid: string, label: string, description = "") => run(() => api.snapshots.create(activeSlug, mid, { label, description })),
    snapRestore: (mid: string, sid: string) => run(() => api.snapshots.restore(activeSlug, mid, sid)),
    snapProtect: (mid: string, sid: string, prot: boolean) => run(() => api.snapshots.protect(activeSlug, mid, sid, prot)),
    snapDelete: (mid: string, sid: string) => run(() => api.snapshots.remove(activeSlug, mid, sid)),
    isos,
    loadIsos: () => api.isos.list(activeSlug).then(setIsos),
    uploadIso: (file: File) => api.isos.upload(activeSlug, file).then(() => api.isos.list(activeSlug).then(setIsos)),
    deleteIso: (name: string) => run(() => api.isos.remove(activeSlug, name)).then(() => api.isos.list(activeSlug).then(setIsos)),
    setCd: (uid: string, iso: string | null) => {
      const { kind, id } = splitUid(uid);
      return run(() => api.cd.set(activeSlug, { kind: kindMap(kind).power, id, iso }));
    },
  };
}

function withTransitions(l: Lab, t: Map<string, string>): Lab {
  const map = <T extends { id: string; transition?: string | null }>(arr: T[], k: string) =>
    arr.map((x) => ({ ...x, transition: t.get(`${k}:${x.id}`) ?? x.transition ?? null }));
  return { ...l, goldens: map(l.goldens, "golden"), slots: map(l.slots, "slot"), mvms: map(l.mvms, "mgmt") };
}

export type LabStore = ReturnType<typeof useLab>;
