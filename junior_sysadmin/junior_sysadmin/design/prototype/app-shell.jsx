// app-shell.jsx — Sidebar, ProjectSwitcher, TopBar. Receives the lab API (L) + tokens (t).

function Sidebar({ L, t }) {
  const lab = L.lab;
  const allVms = [...lab.goldens.map(v=>({...v,kind:"golden"})), ...lab.slots.map(v=>({...v,kind:"slot"})), ...lab.mvms.map(v=>({...v,kind:"mgmt"}))];
  const running = allVms.filter((v) => v.running).length;
  const nav = [
    ["overview", "Control panel", allVms.length],
    ["goldens", "Goldens", lab.goldens.length],
    ["slots", "Slots", lab.slots.length],
    ["mgmt", "Management VMs", lab.mvms.length],
    ["events", "Events", null],
  ];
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
        {nav.map(([id, label, count]) => {
          const on = id === curView;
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
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5 }}>ISOLATED NETWORK</div>
        {[["subnet", L.meta.net], ["mcast", L.meta.mcast]].map(([k, v]) => (
          <div key={k} style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, fontFamily: MONO }}>
            <span style={{ color: t.txt3 }}>{k}</span><span style={{ color: t.txt2 }}>{v}</span>
          </div>
        ))}
        <div style={{ display: "flex", gap: 12, marginTop: 2 }}>
          <Vital t={t} c={t.green} n={running} l="running" />
          <Vital t={t} c={t.txt3} n={allVms.length - running} l="stopped" />
        </div>
        <div style={{ marginTop: 4 }}>
          <Segmented t={t} value={L.theme} options={["dark", "light"]} onChange={L.setTheme} />
        </div>
      </div>
    </aside>
  );
}

function Vital({ t, c, n, l }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10.5, fontFamily: MONO }}>
      <span style={{ width: 7, height: 7, borderRadius: "50%", background: c }}></span>
      <span style={{ color: t.txt }}>{n}</span><span style={{ color: t.txt3 }}>{l}</span>
    </div>
  );
}

function ProjectSwitcher({ L, t }) {
  const [open, setOpen] = React.useState(false);
  return (
    <div style={{ padding: "12px 12px 8px", position: "relative" }}>
      <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 6, paddingLeft: 4 }}>PROJECT</div>
      <div onClick={() => setOpen((o) => !o)} style={{ background: t.raised, border: `1px solid ${open ? t.accent : t.line}`, borderRadius: 8, padding: "8px 10px", display: "flex", alignItems: "center", justifyContent: "space-between", cursor: "pointer" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
          <span style={{ width: 7, height: 7, borderRadius: "50%", background: t.green, flex: "0 0 auto" }}></span>
          <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{L.activeSlug}</span>
        </div>
        <span style={{ color: t.txt3, transform: open ? "rotate(90deg)" : "none", transition: "transform .15s", display: "flex" }}><SvgIcon name="chevron" size={12} color={t.txt3} /></span>
      </div>
      {open && (
        <div style={{ position: "absolute", left: 12, right: 12, top: 64, zIndex: 30, background: t.panel, border: `1px solid ${t.line}`, borderRadius: 8, boxShadow: t.shadow, overflow: "hidden", padding: 4 }}>
          {L.projects.map((p) => (
            <div key={p} onClick={() => { L.switchProject(p); setOpen(false); }} style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 9px", borderRadius: 6, cursor: "pointer", fontFamily: MONO, fontSize: 12,
              background: p === L.activeSlug ? t.accentSoft : "transparent", color: p === L.activeSlug ? t.txt : t.txt2 }}>
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: p === L.activeSlug ? t.green : t.txt3 }}></span>{p}
            </div>
          ))}
          <div style={{ height: 1, background: t.lineSoft, margin: "4px 2px" }}></div>
          <div style={{ display: "flex", alignItems: "center", gap: 7, padding: "8px 9px", color: t.txt3, fontSize: 11.5, cursor: "pointer" }}><SvgIcon name="plus" size={12} color={t.txt3} /> New project…</div>
        </div>
      )}
    </div>
  );
}

function TopBar({ L, t, title }) {
  const crumb = { overview: "Control panel", goldens: "Goldens", slots: "Slots", mgmt: "Management VMs", events: "Events", console: "Console" }[L.view];
  return (
    <header style={{ height: 52, flex: "0 0 52px", borderBottom: `1px solid ${t.lineSoft}`, display: "flex", alignItems: "center", padding: "0 18px", gap: 14, background: t.dark ? "transparent" : t.panel }}>
      <div style={{ display: "flex", alignItems: "center", gap: 7, fontFamily: MONO, fontSize: 12 }}>
        <span style={{ color: t.txt3 }}>{L.activeSlug}</span>
        <span style={{ color: t.txt3 }}>/</span>
        <span style={{ color: t.txt }}>{crumb}</span>
      </div>
      <div style={{ flex: 1 }}></div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, background: t.raised, border: `1px solid ${t.lineSoft}`, borderRadius: 7, padding: "6px 10px", width: 230, color: t.txt3, fontSize: 12 }}>
        <SvgIcon name="search" size={13} color={t.txt3} />
        <span>Search or run command…</span>
        <div style={{ flex: 1 }}></div>
        <span style={{ fontFamily: MONO, fontSize: 10.5, border: `1px solid ${t.lineSoft}`, borderRadius: 4, padding: "1px 5px" }}>⌘K</span>
      </div>
      <Btn t={t} icon="refresh" onClick={L.resetDemo} title="Reset demo data">Reset</Btn>
    </header>
  );
}

Object.assign(window, { Sidebar, TopBar, ProjectSwitcher });
