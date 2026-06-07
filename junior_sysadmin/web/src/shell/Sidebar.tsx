import { type Tokens, MONO } from "../ui/tokens";
import { Segmented } from "../ui/components";
import type { LabStore } from "../store/useLab";
import { ProjectSwitcher } from "./ProjectSwitcher";

const NAV: [string, string, boolean][] = [
  ["overview", "Control panel", true],
  ["goldens", "Goldens", true],
  ["slots", "Slots", true],
  ["mgmt", "Management VMs", true],
  ["isos", "ISOs", true],
  ["events", "Events", false],
];

function Vital({ t, c, n, l }: { t: Tokens; c: string; n: number; l: string }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10.5, fontFamily: MONO }}>
      <span style={{ width: 7, height: 7, borderRadius: "50%", background: c }}></span>
      <span style={{ color: t.txt }}>{n}</span>
      <span style={{ color: t.txt3 }}>{l}</span>
    </div>
  );
}

export function Sidebar({ L, t }: { L: LabStore; t: Tokens }) {
  const { lab } = L;
  const allVms = [...lab.goldens, ...lab.slots, ...lab.mvms];
  const running = allVms.filter((v) => v.running).length;
  const stopped = allVms.length - running;

  const counts: Record<string, number> = {
    goldens: lab.goldens.length,
    slots: lab.slots.length,
    mgmt: lab.mvms.length,
    isos: L.isos.length,
  };

  const curView = L.view === "console" ? "overview" : L.view;

  return (
    <aside style={{ width: 218, flex: "0 0 218px", borderRight: `1px solid ${t.lineSoft}`, background: t.rail, display: "flex", flexDirection: "column", height: "100%" }}>
      <div style={{ padding: "15px 16px 13px", display: "flex", alignItems: "center", gap: 9, borderBottom: `1px solid ${t.lineSoft}` }}>
        <div style={{ width: 27, height: 27, borderRadius: 7, background: t.accent, color: "#fff", display: "grid", placeItems: "center", fontFamily: MONO, fontWeight: 700, fontSize: 12, flex: "0 0 auto" }}>jr</div>
        <div style={{ lineHeight: 1.1 }}>
          <div style={{ fontWeight: 600, fontSize: 13, letterSpacing: -0.1, color: t.txt }}>Junior Sysadmin</div>
          <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginTop: 1 }}>LAB MANAGER</div>
        </div>
      </div>

      <ProjectSwitcher L={L} t={t} />

      <nav style={{ padding: "4px 8px", display: "flex", flexDirection: "column", gap: 2 }}>
        {NAV.map(([id, label, hasCount]) => {
          const on = id === curView;
          const count = hasCount ? counts[id] : null;
          return (
            <div key={id} onClick={() => L.setView(id)} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "7px 10px", borderRadius: 6, fontSize: 12.5, cursor: "pointer",
              background: on ? t.accentSoft : "transparent", color: on ? (t.dark ? t.txt : t.accent) : t.txt2, fontWeight: on ? 600 : 500, borderLeft: `2px solid ${on ? t.accent : "transparent"}` }}>
              <span style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", flex: 1, minWidth: 0 }}>{label}</span>
              {count != null && <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3, flex: "0 0 auto", marginLeft: 8 }}>{count}</span>}
            </div>
          );
        })}
      </nav>

      <div style={{ flex: 1 }}></div>

      <div style={{ padding: 12, borderTop: `1px solid ${t.lineSoft}`, display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5 }}>LAB VITALS</div>
        <div style={{ display: "flex", gap: 12, marginTop: 2 }}>
          <Vital t={t} c={t.green} n={running} l="running" />
          <Vital t={t} c={t.txt3} n={stopped} l="stopped" />
        </div>
        <div style={{ marginTop: 4 }}>
          <Segmented t={t} value={L.theme} options={["dark", "light"]} onChange={(v) => L.setTheme(v as import("../api/types").Theme)} />
        </div>
      </div>
    </aside>
  );
}
