// app-views.jsx — Control panel (grid + bulk power + inspector) and Console view.

function uidOf(vm) { return `${vm.kind}:${vm.id}`; }
function kindOf(vm) { return vm.kind; }
// Mirrors GET /vms: sealed (ready) goldens are not VMs server-side, so only draft
// goldens (which carry a live builder) appear in the control grid.
function allVmsOf(lab) {
  return [
    ...lab.goldens.filter((v) => v.state === "draft").map((v) => ({ ...v, kind: "golden", sub: v.os, mkind: "golden" })),
    ...lab.slots.map((v) => ({ ...v, kind: "slot", sub: `${v.host} · ${v.golden}`, mkind: "slot" })),
    ...lab.mvms.map((v) => ({ ...v, kind: "mgmt", sub: mgmtSub(v), mkind: "mgmt" })),
  ];
}
function mgmtSub(v) { return `${v.externalNic ? "NAT" : "isolated"} · ${v.hardware.ram_mb} MB · ${v.hardware.cpu} vCPU`; }
// Footer mono string on a stopped card (the API exposes no per-VM IP).
function cardMeta(vm) {
  if (vm.kind === "slot") return vm.mac || "";
  if (vm.kind === "mgmt") return vm.externalNic ? "user / NAT" : "isolated";
  return vm.os || "";
}

function PageHeader({ t, title, sub, right }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 12, marginBottom: 14 }}>
      <div>
        <div style={{ fontSize: 16, fontWeight: 600, letterSpacing: -0.2, color: t.txt }}>{title}</div>
        <div style={{ fontSize: 11.5, color: t.txt3, marginTop: 2 }}>{sub}</div>
      </div>
      <div style={{ flex: 1 }}></div>
      {right}
    </div>
  );
}

function ControlPanelView({ L, t }) {
  const [filter, setFilter] = React.useState("all");
  const all = allVmsOf(L.lab);
  const vms = all.filter((v) => filter === "all" || v.kind === (filter === "mgmt" ? "mgmt" : filter.replace(/s$/, "")));
  const sel = L.selected;
  const inspectVm = L.inspectUid ? all.find((v) => uidOf(v) === L.inspectUid) : null;

  return (
    <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
      <section style={{ flex: 1, padding: "16px 18px", overflow: "auto", minWidth: 0 }}>
        <PageHeader t={t} title="Control panel" sub="Every VM across goldens, slots & management"
          right={<Segmented t={t} value={filter} onChange={setFilter} options={[{ value: "all", label: "All" }, { value: "goldens", label: "Goldens" }, { value: "slots", label: "Slots" }, { value: "mgmt", label: "Mgmt" }]} />} />

        {sel.length > 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14, padding: "8px 12px", borderRadius: 8, background: t.accentSoft, border: `1px solid ${t.accent}`, flexWrap: "wrap" }}>
            <span style={{ width: 16, height: 16, borderRadius: 4, background: t.accent, color: "#fff", display: "grid", placeItems: "center" }}><SvgIcon name="check" size={11} color="#fff" sw={2} /></span>
            <span style={{ fontSize: 12.5, fontWeight: 600, color: t.txt }}>{sel.length} selected</span>
            <span style={{ width: 1, height: 16, background: t.line, margin: "0 4px" }}></span>
            <Btn t={t} size="sm" onClick={() => L.power("start", sel)}>Start</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("shutdown", sel)}>Shutdown</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("reboot", sel)}>Reboot</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("cad", sel)}>Ctrl+Alt+Del</Btn>
            <Btn t={t} size="sm" variant="subtle" onClick={L.clearSelect}>Clear</Btn>
            <div style={{ flex: 1 }}></div>
            <Btn t={t} size="sm" variant="danger" onClick={() => L.power("off", sel)}>Force off</Btn>
          </div>
        )}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(244px, 1fr))", gap: 12 }}>
          {vms.map((vm) => <VmCard key={uidOf(vm)} vm={vm} L={L} t={t} />)}
        </div>
      </section>

      <aside style={{ width: 326, flex: "0 0 326px", borderLeft: `1px solid ${t.lineSoft}`, background: t.rail, display: "flex", flexDirection: "column", overflow: "auto" }}>
        {inspectVm ? <Inspector vm={inspectVm} L={L} t={t} /> : <EmptyInspector t={t} />}
      </aside>
    </div>
  );
}

function VmCard({ vm, L, t }) {
  const uid = uidOf(vm);
  const m = statusMeta(vm, vm.kind, t);
  const selected = L.selected.includes(uid);
  const inspected = L.inspectUid === uid;
  return (
    <div onClick={() => L.setInspect(uid)} style={{ background: t.panel, border: `1px solid ${inspected ? t.accent : t.lineSoft}`, borderRadius: 8, overflow: "hidden", display: "flex", flexDirection: "column", boxShadow: t.shadow, cursor: "pointer",
      outline: selected ? `1.5px solid ${t.accent}` : "none", outlineOffset: -1 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 10px" }}>
        <span onClick={(e) => { e.stopPropagation(); L.toggleSelect(uid); }} style={{ width: 15, height: 15, borderRadius: 4, border: `1.5px solid ${selected ? t.accent : t.line}`, background: selected ? t.accent : "transparent", display: "grid", placeItems: "center", flex: "0 0 auto" }}>
          {selected && <SvgIcon name="check" size={10} color="#fff" sw={2.2} />}
        </span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ fontFamily: MONO, fontSize: 12.5, fontWeight: 600, color: t.txt, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{vm.name}</div>
        </div>
        <Tag t={t}>{vm.kind}</Tag>
      </div>
      <div onClick={(e) => { e.stopPropagation(); if (vm.running) L.openConsole(uid); }} style={{ position: "relative", aspectRatio: "4 / 3", background: "#000", margin: "0 10px", borderRadius: 5, overflow: "hidden", border: `1px solid ${t.lineSoft}`, cursor: vm.running ? "pointer" : "default" }}>
        <window.FakeScreen kind={vm.screen} dim={!!vm.transition} />
        {vm.transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}><Spinner c={t.amber} size={18} /></div>}
        {vm.running && !vm.transition && <div style={{ position: "absolute", right: 6, top: 6, width: 7, height: 7, borderRadius: "50%", background: t.green, boxShadow: "0 0 0 2px rgba(0,0,0,.4)" }}></div>}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "8px 10px 9px" }}>
        <StatusBadge m={m} t={t} />
        <span style={{ fontFamily: MONO, fontSize: 9.5, color: t.txt3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>{vm.running && vm.vnc ? `:${vm.vnc}` : cardMeta(vm)}</span>
        <div style={{ display: "flex", gap: 4 }} onClick={(e) => e.stopPropagation()}>
          {vm.running ? (
            <>
              <IconBtn t={t} icon="term" title="Console" onClick={() => L.openConsole(uid)} />
              <IconBtn t={t} icon="reboot" title="Reboot" onClick={() => L.power("reboot", uid)} />
              <IconBtn t={t} icon="power" color={t.red} title="Force off" onClick={() => L.power("off", uid)} />
            </>
          ) : (
            (vm.kind === "slot" && vm.state === "empty")
              ? <IconBtn t={t} icon="plus" color={t.accent} title="Deploy" onClick={() => L.slotDeploy(vm.id)} />
              : <IconBtn t={t} icon="play" color={t.green} title="Start" onClick={() => startVm(L, vm)} />
          )}
        </div>
      </div>
    </div>
  );
}
function startVm(L, vm) {
  if (vm.kind === "golden") L.goldenStartBuilder(vm.id);
  else if (vm.kind === "slot") L.slotStart(vm.id);
  else L.mvmStart(vm.id);
}

function EmptyInspector({ t }) {
  return (
    <div style={{ flex: 1, display: "grid", placeItems: "center", padding: 24, textAlign: "center" }}>
      <div>
        <div style={{ width: 40, height: 40, borderRadius: 10, border: `1px solid ${t.line}`, display: "grid", placeItems: "center", margin: "0 auto 12px" }}><SvgIcon name="search" size={18} color={t.txt3} /></div>
        <div style={{ fontSize: 12.5, color: t.txt2, fontWeight: 500 }}>No VM selected</div>
        <div style={{ fontSize: 11, color: t.txt3, marginTop: 4, maxWidth: 200 }}>Click a card to inspect its identity, disk and history.</div>
      </div>
    </div>
  );
}

function Inspector({ vm, L, t }) {
  const m = statusMeta(vm, vm.kind, t);
  const rows = vm.kind === "slot"
    ? [["hostname", vm.host], ["mac", vm.mac], ["golden", vm.golden], ["role", vm.role || "—"], ["disk", "overlay (disposable)"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]]
    : vm.kind === "golden"
      ? [["os", vm.os], ["state", vm.state], ["disk", `${vm.size} GB master`], ["sealed", vm.state === "ready" ? "yes (read-only)" : "no"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]]
      : [["external nic", vm.externalNic ? "user / NAT" : "none"], ["ram", `${vm.hardware.ram_mb} MB`], ["cpu", `${vm.hardware.cpu} vCPU`], ["cd", vm.cd ? vm.cd.split("/").pop() : "none"], ["disk", "persistent"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]];
  const subtitle = vm.kind === "slot" ? `Slot · disposable overlay on ${vm.golden}` : vm.kind === "golden" ? `Golden · ${vm.state === "ready" ? "sealed master" : "draft builder"}` : `Management VM${vm.externalNic ? " · NAT gateway" : ""}`;
  const evs = L.lab.events.filter((e) => e.msg.toLowerCase().includes(vm.name.toLowerCase())).slice(0, 4);
  return (
    <>
      <div style={{ padding: "14px 16px 12px", borderBottom: `1px solid ${t.lineSoft}` }}>
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 8 }}>INSPECTOR</div>
        <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
          <div style={{ fontFamily: MONO, fontSize: 16, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{vm.name}</div>
          <StatusBadge m={m} t={t} />
        </div>
        <div style={{ fontSize: 11, color: t.txt3, marginTop: 3 }}>{subtitle}</div>
      </div>

      <div style={{ position: "relative", aspectRatio: "4 / 3", background: "#000", margin: 16, borderRadius: 6, overflow: "hidden", border: `1px solid ${t.line}` }}>
        <window.FakeScreen kind={vm.screen} dim={!!vm.transition} />
        {vm.running && !vm.transition && <div style={{ position: "absolute", left: 8, bottom: 8, fontFamily: MONO, fontSize: 9, color: "#9fb4d8", background: "rgba(4,8,18,.6)", padding: "2px 6px", borderRadius: 4 }}>live · 6 fps</div>}
        {vm.transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", gap: 8 }}><Spinner c={t.amber} size={20} /></div>}
      </div>

      <div style={{ padding: "0 16px", display: "flex", flexDirection: "column", gap: 7 }}>
        {rows.map(([k, v]) => (
          <div key={k} style={{ display: "flex", justifyContent: "space-between", gap: 10, fontSize: 11.5, fontFamily: MONO, paddingBottom: 7, borderBottom: `1px solid ${t.lineSoft}` }}>
            <span style={{ color: t.txt3, whiteSpace: "nowrap", flex: "0 0 auto" }}>{k}</span><span style={{ color: t.txt, textAlign: "right", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{v}</span>
          </div>
        ))}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 7, padding: 16 }}>
        {vm.running
          ? <><Btn t={t} variant="primary" icon="term" size="sm" onClick={() => L.openConsole(uidOf(vm))}>Console</Btn>
              <Btn t={t} size="sm" icon="reboot" onClick={() => L.power("reboot", uidOf(vm))}>Reboot</Btn>
              <Btn t={t} size="sm" onClick={() => L.power("shutdown", uidOf(vm))}>Shutdown</Btn>
              {vm.kind === "slot" && <Btn t={t} size="sm" icon="restore" onClick={() => L.slotReset(vm.id)}>Reset</Btn>}
              <Btn t={t} size="sm" variant="danger" onClick={() => L.power("off", uidOf(vm))}>Force off</Btn></>
          : <><Btn t={t} variant="primary" icon="play" size="sm" onClick={() => startVm(L, vm)}>Start</Btn>
              {vm.kind === "golden" && vm.state === "draft" && <Btn t={t} size="sm" icon="lock" onClick={() => L.goldenFinalize(vm.id)}>Finalize</Btn>}
              {vm.kind === "slot" && vm.state === "deployed" && <Btn t={t} size="sm" icon="restore" onClick={() => L.slotReset(vm.id)}>Reset</Btn>}</>}
      </div>

      <div style={{ flex: 1 }}></div>
      <div style={{ borderTop: `1px solid ${t.lineSoft}`, padding: "12px 16px" }}>
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 9 }}>HISTORY — {vm.name}</div>
        {evs.length ? evs.map((e) => (
          <div key={e.id} style={{ display: "flex", gap: 8, fontSize: 10.5, fontFamily: MONO, marginBottom: 7 }}>
            <span style={{ color: e.sev === "warning" ? t.amber : t.green, flex: "0 0 auto" }}>●</span>
            <span style={{ color: t.txt3, flex: "0 0 auto" }}>{e.ts.slice(11, 19)}</span>
            <span style={{ color: t.txt2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.op}</span>
          </div>
        )) : <div style={{ fontSize: 11, color: t.txt3 }}>No recent activity.</div>}
      </div>
    </>
  );
}

function ConsoleView({ L, t }) {
  const vm = L.consoleUid ? L.findVm(L.consoleUid) : null;
  if (!vm) { return <div style={{ flex: 1, display: "grid", placeItems: "center", color: t.txt3 }}>No active console. <Btn t={t} onClick={() => L.setView("overview")} style={{ marginLeft: 10 }}>Back</Btn></div>; }
  const kind = L.consoleUid.split(":")[0];
  const m = statusMeta(vm, kind, t);
  const key = (label, action) => <Btn key={label} t={t} size="sm" onClick={action ? () => L.power(action, L.consoleUid) : undefined}>{label}</Btn>;
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <header style={{ height: 50, flex: "0 0 50px", borderBottom: `1px solid ${t.lineSoft}`, display: "flex", alignItems: "center", padding: "0 16px", gap: 12, flexWrap: "wrap" }}>
        <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt3 }}>{L.activeSlug} /</span>
        <span style={{ fontFamily: MONO, fontSize: 14, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{vm.name}</span>
        <StatusBadge m={m} t={t} />
        <span style={{ fontFamily: MONO, fontSize: 11, color: t.txt3 }}>{kind} · {vm.running && vm.vnc ? `VNC 127.0.0.1:${vm.vnc}` : "not running"}</span>
        <div style={{ flex: 1 }}></div>
        <Btn t={t} size="sm">Ctrl+Alt+Del</Btn><Btn t={t} size="sm">Win</Btn><Btn t={t} size="sm">Alt+Tab</Btn>
        <span style={{ width: 1, height: 20, background: t.line, margin: "0 2px" }}></span>
        <Btn t={t} size="sm" icon="x" onClick={L.closeConsole}>Close</Btn>
      </header>

      <div style={{ flex: 1, padding: 18, minHeight: 0, display: "flex" }}>
        <div style={{ flex: 1, position: "relative", background: "#000", borderRadius: 8, overflow: "hidden", border: `1px solid ${t.line}` }}>
          {vm.running ? (
            <>
              <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>
                <div style={{ position: "relative", width: "min(78%, 760px)", aspectRatio: "4 / 3" }}><window.FakeScreen kind={vm.screen} /></div>
              </div>
              <div style={{ position: "absolute", left: 12, top: 12, display: "flex", alignItems: "center", gap: 7, fontFamily: MONO, fontSize: 10.5, color: "#9fb4d8", background: "rgba(4,8,18,.65)", padding: "3px 9px", borderRadius: 5, whiteSpace: "nowrap" }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", background: t.green }}></span>connected · jpeg-over-ws · 6 fps · 1 viewer
              </div>
              <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, textAlign: "center", fontFamily: MONO, fontSize: 10, color: "#5b6b86", padding: "6px 0", background: "linear-gradient(transparent, rgba(0,0,0,.5))" }}>click to capture keyboard & mouse</div>
            </>
          ) : (
            <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: t.txt3, fontFamily: MONO, fontSize: 13 }}>(not running)</div>
          )}
        </div>
      </div>

      <footer style={{ flex: "0 0 56px", borderTop: `1px solid ${t.lineSoft}`, display: "flex", alignItems: "center", padding: "0 18px", gap: 8, background: t.dark ? "transparent" : t.panel, flexWrap: "wrap" }}>
        <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3, marginRight: 4, letterSpacing: 0.5 }}>POWER</span>
        {key("Shutdown", "shutdown")}{key("Reboot", "reboot")}{key("Pause", "pause")}{key("Resume", "resume")}{key("Ctrl+Alt+Del", "cad")}
        <div style={{ flex: 1 }}></div>
        <Btn t={t} size="sm" variant="danger" onClick={() => L.power("off", L.consoleUid)}>Force off</Btn>
      </footer>
    </div>
  );
}

Object.assign(window, { ControlPanelView, ConsoleView, PageHeader, allVmsOf, uidOf, startVm });
