// app-store.jsx — single source of truth for the prototype.
// window.useLab() returns persisted lab model + ephemeral UI state + action handlers.
// Power actions animate through a transient state and write to the event log.
//
// Field shapes mirror the real REST API (the backend is authoritative):
//   slot : { id, name, host(=hostname), goldenId, golden(resolved name), role?, mac,
//            state:"empty"|"deployed", running, vnc?, screen }   — NO ip (API has none)
//   mgmt : { id, name, externalNic:{mode:"user"}|null, hardware:{ram_mb,cpu}, cd:path|null,
//            currentParent(snapshot id|null), running, vnc?, screen,
//            snapshots:[{ id, label, description, parent:(id|null), protected }] }
//            — NO role / ip (API returns neither)
// The Control panel only lists DRAFT goldens (sealed goldens are not VMs server-side).

const { useState, useRef, useEffect, useCallback } = React;

const PROJECT_META = {
  "redteam-lab": { net: "10.20.0.0/24", mcast: "239.20.0.7:11020" },
  "phish-2026": { net: "10.30.0.0/24", mcast: "239.30.0.3:11030" },
  "sandbox-scratch": { net: "10.40.0.0/24", mcast: "239.40.0.9:11040" },
};

function seedLabs() {
  return {
    "redteam-lab": {
      goldens: [
        { id: "g1", name: "win10-22h2", os: "Windows 10 Pro 22H2", state: "ready", running: false, size: 40, screen: "off" },
        { id: "g2", name: "win11-23h2", os: "Windows 11 Pro 23H2", state: "ready", running: false, size: 60, screen: "off" },
        { id: "g3", name: "w2000", os: "Windows 2000 Pro", state: "draft", running: true, vnc: 5901, size: 20, screen: "w2k-setup" },
        { id: "g4", name: "wxp", os: "Windows XP SP3", state: "draft", running: false, size: 20, screen: "off" },
      ],
      slots: [
        { id: "s1", name: "analyst-01", host: "WIN-A01", goldenId: "g1", golden: "win10-22h2", role: "analyst workstation", mac: "52:54:00:a0:01", state: "deployed", running: true, vnc: 5902, screen: "desktop" },
        { id: "s2", name: "analyst-02", host: "WIN-A02", goldenId: "g1", golden: "win10-22h2", role: "analyst workstation", mac: "52:54:00:a0:02", state: "deployed", running: false, screen: "off" },
        { id: "s3", name: "detonator", host: "WIN-DET", goldenId: "g2", golden: "win11-23h2", role: "detonation", mac: "52:54:00:de:01", state: "empty", running: false, screen: "off" },
      ],
      mvms: [
        { id: "m1", name: "dc01", externalNic: null, hardware: { ram_mb: 2048, cpu: 2 }, cd: null, running: true, vnc: 5903, screen: "login",
          currentParent: "n2",
          snapshots: [
            { id: "n1", label: "base-install", description: "", parent: null, protected: false },
            { id: "n2", label: "domain-promoted", description: "AD DS promoted, forest root", parent: "n1", protected: true },
            { id: "n3", label: "pre-detonation", description: "", parent: "n2", protected: false },
          ] },
        { id: "m2", name: "router01", externalNic: { mode: "user" }, hardware: { ram_mb: 1024, cpu: 1 }, cd: null, running: true, vnc: 5904, screen: "router",
          currentParent: "n4",
          snapshots: [{ id: "n4", label: "clean", description: "", parent: null, protected: true }] },
        { id: "m3", name: "siem01", externalNic: null, hardware: { ram_mb: 2048, cpu: 2 }, cd: null, running: false, screen: "off",
          currentParent: "n5",
          snapshots: [{ id: "n5", label: "baseline", description: "", parent: null, protected: false }] },
      ],
      events: [
        { id: "e1", sev: "info", ts: "2026-06-07T16:34:29Z", op: "golden.builder.start", msg: "Started builder for w2000 (VNC 127.0.0.1:5901)" },
        { id: "e2", sev: "info", ts: "2026-06-07T16:31:02Z", op: "slot.start", msg: "analyst-01 booted — specializing from win10-22h2" },
        { id: "e3", sev: "warning", ts: "2026-06-07T15:51:02Z", op: "golden.builder.stop", msg: "Stopped builder for wxp (force=true)" },
        { id: "e4", sev: "info", ts: "2026-06-07T15:34:39Z", op: "mgmt.snapshot.create", msg: "dc01 — froze 'pre-detonation', new overlay active" },
        { id: "e5", sev: "info", ts: "2026-06-07T15:12:08Z", op: "slot.reset", msg: "detonator — overlay discarded, slot undeployed" },
        { id: "e6", sev: "info", ts: "2026-06-07T14:48:27Z", op: "golden.finalize", msg: "Sealed win11-23h2 — read-only master" },
        { id: "e7", sev: "info", ts: "2026-06-07T14:01:11Z", op: "project.create", msg: "Created project redteam-lab (10.20.0.0/24)" },
      ],
      clock: 16 * 3600 + 35 * 60,
    },
    "phish-2026": {
      goldens: [{ id: "g1", name: "win11-pro", os: "Windows 11 Pro 23H2", state: "ready", running: false, size: 60, screen: "off" }],
      slots: [{ id: "s1", name: "victim-01", host: "WIN-V01", goldenId: "g1", golden: "win11-pro", role: "phish target", mac: "52:54:00:b0:01", state: "deployed", running: false, screen: "off" }],
      mvms: [{ id: "m1", name: "mailsrv", externalNic: { mode: "user" }, hardware: { ram_mb: 1024, cpu: 1 }, cd: null, running: false, screen: "off",
        currentParent: "n1", snapshots: [{ id: "n1", label: "configured", description: "", parent: null, protected: false }] }],
      events: [{ id: "e1", sev: "info", ts: "2026-06-05T09:12:00Z", op: "project.create", msg: "Created project phish-2026 (10.30.0.0/24)" }],
      clock: 9 * 3600 + 20 * 60,
    },
    "sandbox-scratch": {
      goldens: [], slots: [], mvms: [],
      events: [{ id: "e1", sev: "info", ts: "2026-06-06T11:00:00Z", op: "project.create", msg: "Created project sandbox-scratch (10.40.0.0/24)" }],
      clock: 11 * 3600,
    },
  };
}

const STORAGE_KEY = "jr.lab.v4";
function loadPersisted() {
  try { const r = JSON.parse(localStorage.getItem(STORAGE_KEY)); if (r && r.labs) return r; } catch (e) {}
  return null;
}
const rid = () => Math.random().toString(36).slice(2, 8);
const pad = (n) => String(n).padStart(2, "0");
function fmtClock(secs) {
  const h = Math.floor(secs / 3600) % 24, m = Math.floor(secs / 60) % 60, s = secs % 60;
  return `2026-06-07T${pad(h)}:${pad(m)}:${pad(s)}Z`;
}

function useLab() {
  const persisted = loadPersisted();
  const [theme, setThemeState] = useState((persisted && persisted.theme) || "dark");
  const [activeSlug, setActiveSlug] = useState((persisted && persisted.activeSlug) || "redteam-lab");
  const [labs, setLabs] = useState((persisted && persisted.labs) || seedLabs());
  // ephemeral UI state
  const [view, setView] = useState("overview");
  const [consoleUid, setConsoleUid] = useState("golden:g3");
  const [selected, setSelected] = useState(["slot:s1", "golden:g3"]);
  const [inspectUid, setInspectUid] = useState("slot:s1");

  useEffect(() => {
    const id = setTimeout(() => {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify({ theme, activeSlug, labs })); } catch (e) {}
    }, 200);
    return () => clearTimeout(id);
  }, [theme, activeSlug, labs]);

  const lab = labs[activeSlug];
  const meta = PROJECT_META[activeSlug];

  // ---- low-level mutate on active lab ----
  const mutate = useCallback((fn) => {
    setLabs((prev) => {
      const cur = prev[activeSlug];
      const next = JSON.parse(JSON.stringify(cur));
      fn(next);
      return { ...prev, [activeSlug]: next };
    });
  }, [activeSlug]);

  function logInto(l, sev, op, msg) {
    l.clock += 7 + Math.floor(Math.random() * 40);
    l.events.unshift({ id: rid(), sev, ts: fmtClock(l.clock), op, msg });
  }
  const collOf = (l, kind) => kind === "golden" ? l.goldens : kind === "slot" ? l.slots : l.mvms;
  const splitUid = (uid) => { const [kind, id] = uid.split(":"); return { kind, id }; };
  function findVm(l, uid) { const { kind, id } = splitUid(uid); return collOf(l, kind).find((x) => x.id === id); }

  // ---- nav / ui ----
  const setTheme = (th) => setThemeState(th);
  const switchProject = (slug) => { setActiveSlug(slug); setSelected([]); setInspectUid(null); setConsoleUid(null); setView("overview"); };
  const openConsole = (uid) => { setConsoleUid(uid); setInspectUid(uid); setView("console"); };
  const closeConsole = () => { setConsoleUid(null); setView("overview"); };
  const toggleSelect = (uid) => setSelected((s) => s.includes(uid) ? s.filter((x) => x !== uid) : [...s, uid]);
  const clearSelect = () => setSelected([]);
  const setInspect = (uid) => setInspectUid(uid);

  // ---- power with transition ----
  const VERBS = { start: "STARTING", shutdown: "STOPPING", reboot: "REBOOTING", pause: "PAUSING", resume: "RESUMING" };
  function powerOne(uid, action) {
    const { kind } = splitUid(uid);
    if (action === "off") {
      mutate((l) => { const vm = findVm(l, uid); if (vm) { vm.running = false; vm.paused = false; vm.transition = null; vm.screen = "off"; logInto(l, "warning", `${kind}.power.off`, `${vm.name} — forced off`); } });
      return;
    }
    if (action === "cad") {
      mutate((l) => { const vm = findVm(l, uid); if (vm) logInto(l, "info", `${kind}.cad`, `${vm.name} — sent Ctrl+Alt+Del`); });
      return;
    }
    mutate((l) => { const vm = findVm(l, uid); if (vm) vm.transition = VERBS[action] + "…"; });
    setTimeout(() => {
      mutate((l) => {
        const vm = findVm(l, uid); if (!vm) return;
        vm.transition = null;
        if (action === "start" || action === "resume") { vm.running = true; vm.paused = false; if (vm.screen === "off") vm.screen = guessScreen(vm, kind); if (!vm.vnc) vm.vnc = nextVnc(l); }
        if (action === "shutdown") { vm.running = false; vm.paused = false; vm.screen = "off"; }
        if (action === "reboot") { vm.running = true; vm.paused = false; vm.screen = guessScreen(vm, kind); }
        if (action === "pause") { vm.paused = true; }
        logInto(l, "info", `${kind}.${action}`, `${vm.name} — ${action} complete`);
      });
    }, action === "reboot" ? 1500 : 1050);
  }
  const power = (action, uids) => { (Array.isArray(uids) ? uids : [uids]).forEach((u) => powerOne(u, action)); };
  function guessScreen(vm, kind) { if (kind === "golden") return vm.state === "draft" ? "boot" : "login"; if (kind === "slot") return "desktop"; return vm.name.includes("router") ? "router" : "login"; }
  function nextVnc(l) { const used = [...l.goldens, ...l.slots, ...l.mvms].map((x) => x.vnc).filter(Boolean); let p = 5901; while (used.includes(p)) p++; return p; }

  // ---- goldens ----
  const goldenCreate = ({ name, iso, size }) => mutate((l) => { const id = "g" + rid(); l.goldens.push({ id, name, os: iso ? iso.split("/").pop() : "Windows", state: "draft", running: false, size: Number(size) || 20, screen: "off" }); logInto(l, "info", "golden.create", `Created golden ${name} (draft, ${size||20} GB)`); });
  const goldenStartBuilder = (id) => { powerOne("golden:" + id, "start"); };
  const goldenFinalize = (id) => mutate((l) => { const g = l.goldens.find((x) => x.id === id); if (g) { g.state = "ready"; g.running = false; g.transition = null; g.screen = "off"; logInto(l, "info", "golden.finalize", `Sealed ${g.name} — read-only master`); } });
  const goldenClone = (id, name) => mutate((l) => { const g = l.goldens.find((x) => x.id === id); if (g) { l.goldens.push({ id: "g" + rid(), name, os: g.os, state: "draft", running: false, size: g.size, screen: "off" }); logInto(l, "info", "golden.clone", `Cloned ${g.name} → ${name} (draft)`); } });
  const goldenDelete = (id) => mutate((l) => { const g = l.goldens.find((x) => x.id === id); l.goldens = l.goldens.filter((x) => x.id !== id); if (g) logInto(l, "warning", "golden.delete", `Deleted golden ${g.name}`); });

  // ---- slots ----
  const slotCreate = ({ name, hostname, goldenId, role }) => mutate((l) => { const g = l.goldens.find((x) => x.id === goldenId); const n = l.slots.length; l.slots.push({ id: "s" + rid(), name, host: hostname, goldenId, golden: g ? g.name : "?", role: role || null, mac: `52:54:00:${rid().slice(0,2)}:0${n}`, state: "empty", running: false, screen: "off" }); logInto(l, "info", "slot.create", `Created slot ${name} (host ${hostname})`); });
  const slotEdit = (id, { hostname, role }) => mutate((l) => { const s = l.slots.find((x) => x.id === id); if (s) { if (hostname != null) s.host = hostname; if (role !== undefined) s.role = role || null; logInto(l, "info", "slot.edit", `${s.name} — identity updated (host ${s.host})`); } });
  const slotDeploy = (id) => mutate((l) => { const s = l.slots.find((x) => x.id === id); if (s) { s.state = "deployed"; logInto(l, "info", "slot.deploy", `${s.name} — fresh overlay deployed on ${s.golden}`); } });
  const slotUndeploy = (id) => mutate((l) => { const s = l.slots.find((x) => x.id === id); if (s) { s.state = "empty"; s.running = false; s.screen = "off"; logInto(l, "info", "slot.undeploy", `${s.name} — overlay removed`); } });
  const slotReset = (id) => mutate((l) => { const s = l.slots.find((x) => x.id === id); if (s) { s.running = false; s.state = "deployed"; s.screen = "off"; logInto(l, "warning", "slot.reset", `${s.name} — overlay discarded, clean disk re-deployed`); } });
  const slotStart = (id) => powerOne("slot:" + id, "start");
  const slotStop = (id) => powerOne("slot:" + id, "shutdown");
  const slotDelete = (id) => mutate((l) => { const s = l.slots.find((x) => x.id === id); l.slots = l.slots.filter((x) => x.id !== id); if (s) logInto(l, "warning", "slot.delete", `Deleted slot ${s.name}`); });

  // ---- management vms ----
  const mvmCreate = ({ name, iso, size, nat, ram, cpu }) => mutate((l) => { l.mvms.push({ id: "m" + rid(), name, externalNic: nat ? { mode: "user" } : null, hardware: { ram_mb: Number(ram) || 1024, cpu: Number(cpu) || 1 }, cd: iso || null, running: false, screen: "off", currentParent: null, snapshots: [] }); logInto(l, "info", "mgmt.create", `Created management VM ${name}${nat ? " (NAT)" : ""}`); });
  const mvmEdit = (id, { nat, ram, cpu, cd }) => mutate((l) => { const m = l.mvms.find((x) => x.id === id); if (m) { if (nat !== undefined) m.externalNic = nat ? { mode: "user" } : null; if (ram != null) m.hardware.ram_mb = Number(ram) || m.hardware.ram_mb; if (cpu != null) m.hardware.cpu = Number(cpu) || m.hardware.cpu; if (cd !== undefined) m.cd = cd || null; logInto(l, "info", "mgmt.edit", `${m.name} — settings updated`); } });
  const mvmStart = (id) => powerOne("mgmt:" + id, "start");
  const mvmStop = (id) => powerOne("mgmt:" + id, "shutdown");
  const mvmDelete = (id) => mutate((l) => { const m = l.mvms.find((x) => x.id === id); l.mvms = l.mvms.filter((x) => x.id !== id); if (m) logInto(l, "warning", "mgmt.delete", `Deleted management VM ${m.name}`); });
  // snapshot tree: freeze the active overlay into a node, start a fresh overlay above it.
  const snapCreate = (mid, label, description = "") => mutate((l) => { const m = l.mvms.find((x) => x.id === mid); if (m) { const id = "n" + rid(); m.snapshots.push({ id, label, description, parent: m.currentParent || null, protected: false }); m.currentParent = id; logInto(l, "info", "mgmt.snapshot.create", `${m.name} — froze '${label}', new overlay active`); } });
  const snapRestore = (mid, sid) => mutate((l) => { const m = l.mvms.find((x) => x.id === mid); if (m) { const sn = m.snapshots.find((s) => s.id === sid); m.currentParent = sid; if (sn) logInto(l, "warning", "mgmt.snapshot.restore", `${m.name} — restored to '${sn.label}', tree branched`); } });
  const snapProtect = (mid, sid, prot) => mutate((l) => { const m = l.mvms.find((x) => x.id === mid); if (m) { const sn = m.snapshots.find((s) => s.id === sid); if (sn) { sn.protected = prot; logInto(l, "info", "mgmt.snapshot.protect", `${m.name} — ${prot ? "protected" : "unprotected"} '${sn.label}'`); } } });
  const snapDelete = (mid, sid) => mutate((l) => { const m = l.mvms.find((x) => x.id === mid); if (m) { const sn = m.snapshots.find((s) => s.id === sid); if (m.currentParent === sid) m.currentParent = sn ? sn.parent : null; m.snapshots = m.snapshots.filter((s) => s.id !== sid); if (sn) logInto(l, "warning", "mgmt.snapshot.delete", `${m.name} — deleted snapshot '${sn.label}'`); } });

  const resetDemo = () => { localStorage.removeItem(STORAGE_KEY); setLabs(seedLabs()); setSelected([]); setInspectUid(null); setView("overview"); };

  return {
    theme, setTheme, activeSlug, switchProject, projects: Object.keys(labs), lab, meta,
    view, setView, consoleUid, openConsole, closeConsole,
    selected, toggleSelect, clearSelect, inspectUid, setInspect, findVm: (uid) => findVm(lab, uid),
    power, goldenCreate, goldenStartBuilder, goldenFinalize, goldenClone, goldenDelete,
    slotCreate, slotEdit, slotDeploy, slotUndeploy, slotReset, slotStart, slotStop, slotDelete,
    mvmCreate, mvmEdit, mvmStart, mvmStop, mvmDelete, snapCreate, snapRestore, snapProtect, snapDelete, resetDemo,
  };
}

window.useLab = useLab;
