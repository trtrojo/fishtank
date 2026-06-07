// app-views2.jsx — Goldens, Slots, Management VMs, Events views + their create forms.

function RowCard({ t, accent, children }) {
  return <div style={{ background: t.panel, border: `1px solid ${t.lineSoft}`, borderLeft: `2px solid ${accent}`, borderRadius: 8, padding: "12px 14px", boxShadow: t.shadow }}>{children}</div>;
}
function Thumb({ kind, t, transition, w = 86 }) {
  return (
    <div style={{ position: "relative", width: w, height: w * 0.72, background: "#000", borderRadius: 5, overflow: "hidden", border: `1px solid ${t.lineSoft}`, flex: "0 0 auto" }}>
      <window.FakeScreen kind={kind} dim={!!transition} />
      {transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}><Spinner c={t.amber} size={16} /></div>}
    </div>
  );
}
function LifecycleRail({ t, steps, on }) {
  return (
    <div style={{ display: "flex", alignItems: "center", maxWidth: 260 }}>
      {steps.map((s, i) => (
        <React.Fragment key={s}>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
            <span style={{ width: 9, height: 9, borderRadius: "50%", background: i <= on ? (i === on ? t.amber : t.green) : "transparent", border: `1.5px solid ${i <= on ? (i === on ? t.amber : t.green) : t.line}` }}></span>
            <span style={{ fontFamily: MONO, fontSize: 8.5, color: i <= on ? t.txt2 : t.txt3, letterSpacing: 0.3 }}>{s}</span>
          </div>
          {i < steps.length - 1 && <div style={{ flex: 1, height: 1.5, background: i < on ? t.green : t.line, margin: "0 6px", marginBottom: 12, minWidth: 22 }}></div>}
        </React.Fragment>
      ))}
    </div>
  );
}

function CreateBar({ t, children, onSubmit }) {
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }} style={{ display: "flex", alignItems: "flex-end", gap: 10, padding: 14, background: t.rail, border: `1px solid ${t.lineSoft}`, borderRadius: 10, marginBottom: 16, flexWrap: "wrap" }}>
      {children}
    </form>
  );
}

// Inline editor revealed under a row card — wires to the PATCH endpoints.
function EditBar({ t, children, onSave, onCancel }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 10, marginTop: 12, paddingTop: 12, borderTop: `1px solid ${t.lineSoft}`, flexWrap: "wrap" }}>
      {children}
      <Btn t={t} variant="primary" icon="check" size="sm" onClick={onSave}>Save</Btn>
      <Btn t={t} variant="subtle" size="sm" onClick={onCancel}>Cancel</Btn>
    </div>
  );
}

// ---------------- Goldens ----------------
function GoldensView({ L, t }) {
  const [name, setName] = React.useState(""); const [iso, setIso] = React.useState(""); const [size, setSize] = React.useState(20);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Goldens" sub="Immutable master images — build from an ISO, then seal read-only" />
      <CreateBar t={t} onSubmit={() => { if (name && iso) { L.goldenCreate({ name, iso, size }); setName(""); setIso(""); } }}>
        <Field t={t} label="Golden name" w={180}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="win10-22h2" /></Field>
        <Field t={t} label="Install ISO path (host)" w={260}><input style={inputStyle(t)} value={iso} onChange={(e) => setIso(e.target.value)} placeholder="/iso/win10.iso" /></Field>
        <Field t={t} label="Disk GB" w={90}><input type="number" style={inputStyle(t)} value={size} onChange={(e) => setSize(e.target.value)} /></Field>
        <Btn t={t} variant="primary" icon="plus">Create draft</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.goldens.length === 0 && <Empty t={t} label="No goldens yet — create a draft from an install ISO." />}
        {L.lab.goldens.map((g) => {
          const m = statusMeta(g, "golden", t);
          const on = g.state === "ready" ? 2 : (g.running ? 1 : 0);
          return (
            <RowCard key={g.id} t={t} accent={m.c}>
              <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                <Thumb kind={g.screen} t={t} transition={g.transition} />
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
                    <span style={{ fontFamily: MONO, fontSize: 14, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{g.name}</span>
                    <StatusBadge m={m} t={t} />
                    {g.running && g.vnc && <Tag t={t}>VNC 127.0.0.1:{g.vnc}</Tag>}
                  </div>
                  <div style={{ fontSize: 11.5, color: t.txt3, marginTop: 3 }}>{g.os} · {g.size} GB master disk</div>
                </div>
                <LifecycleRail t={t} steps={["DRAFT", "BUILD", "SEAL"]} on={on} />
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end", minWidth: 160 }}>
                  {g.state === "draft" && !g.running && <><Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.goldenStartBuilder(g.id)}>Start builder</Btn><Btn t={t} size="sm" icon="lock" onClick={() => L.goldenFinalize(g.id)}>Finalize</Btn></>}
                  {g.running && <><Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("golden:" + g.id)}>Console</Btn><Btn t={t} size="sm" onClick={() => L.power("shutdown", "golden:" + g.id)}>Stop</Btn></>}
                  {g.state === "ready" && <Btn t={t} size="sm" icon="clone" onClick={() => L.goldenClone(g.id, g.name + "-r2")}>Clone</Btn>}
                  <Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => L.goldenDelete(g.id)} />
                </div>
              </div>
            </RowCard>
          );
        })}
      </div>
    </div>
  );
}

// ---------------- Slots ----------------
function SlotsView({ L, t }) {
  const ready = L.lab.goldens.filter((g) => g.state === "ready");
  const [name, setName] = React.useState(""); const [host, setHost] = React.useState(""); const [role, setRole] = React.useState(""); const [gid, setGid] = React.useState(ready[0] ? ready[0].id : "");
  React.useEffect(() => { if (!gid && ready[0]) setGid(ready[0].id); }, [ready.length]);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Slots" sub="Durable Windows identities — disposable disk, persistent host & MAC" />
      <CreateBar t={t} onSubmit={() => { if (name && host && gid) { L.slotCreate({ name, hostname: host, goldenId: gid, role }); setName(""); setHost(""); setRole(""); } }}>
        <Field t={t} label="Slot name" w={160}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="analyst-03" /></Field>
        <Field t={t} label="Hostname" w={140}><input style={inputStyle(t)} value={host} onChange={(e) => setHost(e.target.value)} placeholder="WIN-A03" /></Field>
        <Field t={t} label="Role (optional)" w={150}><input style={inputStyle(t)} value={role} onChange={(e) => setRole(e.target.value)} placeholder="analyst workstation" /></Field>
        <Field t={t} label="Bound golden" w={160}><select style={{ ...inputStyle(t), appearance: "auto" }} value={gid} onChange={(e) => setGid(e.target.value)}>{ready.length ? ready.map((g) => <option key={g.id} value={g.id}>{g.name}</option>) : <option value="">no sealed goldens</option>}</select></Field>
        <Btn t={t} variant="primary" icon="plus" disabled={!ready.length}>Create slot</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.slots.length === 0 && <Empty t={t} label="No slots yet — a slot owns a Windows identity you can drop clean disks into." />}
        {L.lab.slots.map((s) => <SlotRow key={s.id} s={s} L={L} t={t} />)}
      </div>
    </div>
  );
}

function SlotRow({ s, L, t }) {
  const m = statusMeta(s, "slot", t);
  const [editing, setEditing] = React.useState(false);
  const [host, setHost] = React.useState(s.host); const [role, setRole] = React.useState(s.role || "");
  const save = () => { L.slotEdit(s.id, { hostname: host, role }); setEditing(false); };
  return (
    <RowCard t={t} accent={m.c}>
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <Thumb kind={s.screen} t={t} transition={s.transition} />
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
            <span style={{ fontFamily: MONO, fontSize: 14, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{s.name}</span>
            <StatusBadge m={m} t={t} />
          </div>
          <div style={{ display: "flex", gap: 7, marginTop: 5, flexWrap: "wrap" }}>
            <Tag t={t}>host {s.host}</Tag><Tag t={t}>← {s.golden}</Tag><Tag t={t}>{s.mac}</Tag>{s.role && <Tag t={t}>{s.role}</Tag>}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end", minWidth: 220 }}>
          {!s.running && <Btn t={t} size="sm" variant="subtle" onClick={() => setEditing((v) => !v)}>Edit</Btn>}
          {s.state === "empty" && <><Btn t={t} size="sm" variant="primary" icon="plus" onClick={() => L.slotDeploy(s.id)}>Deploy overlay</Btn><Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => L.slotDelete(s.id)} /></>}
          {s.state === "deployed" && !s.running && <><Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.slotStart(s.id)}>Start</Btn><Btn t={t} size="sm" icon="restore" onClick={() => L.slotReset(s.id)}>Reset</Btn><Btn t={t} size="sm" onClick={() => L.slotUndeploy(s.id)}>Undeploy</Btn></>}
          {s.running && <><Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("slot:" + s.id)}>Console</Btn><Btn t={t} size="sm" icon="restore" onClick={() => L.slotReset(s.id)}>Reset</Btn><Btn t={t} size="sm" onClick={() => L.slotStop(s.id)}>Stop</Btn></>}
        </div>
      </div>
      {editing && !s.running && (
        <EditBar t={t} onSave={save} onCancel={() => setEditing(false)}>
          <Field t={t} label="Hostname" w={150}><input style={inputStyle(t)} value={host} onChange={(e) => setHost(e.target.value)} /></Field>
          <Field t={t} label="Role" w={180}><input style={inputStyle(t)} value={role} onChange={(e) => setRole(e.target.value)} placeholder="(none)" /></Field>
        </EditBar>
      )}
    </RowCard>
  );
}

// ---------------- Management VMs ----------------
function ManagementView({ L, t }) {
  const [name, setName] = React.useState(""); const [iso, setIso] = React.useState(""); const [size, setSize] = React.useState(20);
  const [ram, setRam] = React.useState(1024); const [cpu, setCpu] = React.useState(1); const [nat, setNat] = React.useState(false);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Management VMs" sub="Persistent 'pet' VMs — domain controllers, routers, tooling, with snapshot trees" />
      <CreateBar t={t} onSubmit={() => { if (name) { L.mvmCreate({ name, iso, size, ram, cpu, nat }); setName(""); setIso(""); setNat(false); } }}>
        <Field t={t} label="Name" w={140}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="dc02" /></Field>
        <Field t={t} label="Install ISO (optional)" w={200}><input style={inputStyle(t)} value={iso} onChange={(e) => setIso(e.target.value)} placeholder="/iso/winserver.iso" /></Field>
        <Field t={t} label="Disk GB" w={84}><input type="number" style={inputStyle(t)} value={size} onChange={(e) => setSize(e.target.value)} /></Field>
        <Field t={t} label="RAM MB" w={84}><input type="number" style={inputStyle(t)} value={ram} onChange={(e) => setRam(e.target.value)} /></Field>
        <Field t={t} label="vCPU" w={70}><input type="number" style={inputStyle(t)} value={cpu} onChange={(e) => setCpu(e.target.value)} /></Field>
        <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12, color: t.txt2, fontFamily: SANS, paddingBottom: 8, cursor: "pointer" }}>
          <span onClick={() => setNat(!nat)} style={{ width: 16, height: 16, borderRadius: 4, border: `1.5px solid ${nat ? t.accent : t.line}`, background: nat ? t.accent : "transparent", display: "grid", placeItems: "center" }}>{nat && <SvgIcon name="check" size={11} color="#fff" sw={2.2} />}</span>
          Internet (NAT)
        </label>
        <Btn t={t} variant="primary" icon="plus">Create VM</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.mvms.length === 0 && <Empty t={t} label="No management VMs yet." />}
        {L.lab.mvms.map((mv) => <MvmRow key={mv.id} mv={mv} L={L} t={t} />)}
      </div>
    </div>
  );
}

function MvmRow({ mv, L, t }) {
  const m = statusMeta(mv, "mgmt", t);
  const [editing, setEditing] = React.useState(false);
  const [nat, setNat] = React.useState(!!mv.externalNic); const [ram, setRam] = React.useState(mv.hardware.ram_mb);
  const [cpu, setCpu] = React.useState(mv.hardware.cpu); const [cd, setCd] = React.useState(mv.cd || "");
  const save = () => { L.mvmEdit(mv.id, { nat, ram, cpu, cd }); setEditing(false); };
  return (
    <RowCard t={t} accent={m.c}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
        <Thumb kind={mv.screen} t={t} transition={mv.transition} />
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
            <span style={{ fontFamily: MONO, fontSize: 14, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{mv.name}</span>
            <StatusBadge m={m} t={t} />
            {mv.externalNic && <Tag t={t} color={t.accent}>NAT</Tag>}
            {mv.running && mv.vnc && <Tag t={t}>VNC 127.0.0.1:{mv.vnc}</Tag>}
          </div>
          <div style={{ fontSize: 11.5, color: t.txt3, marginTop: 3 }}>{mv.hardware.ram_mb} MB · {mv.hardware.cpu} vCPU · {mv.externalNic ? "user / NAT" : "isolated"}{mv.cd ? ` · CD ${mv.cd.split("/").pop()}` : ""}</div>
          <SnapshotTree L={L} t={t} mv={mv} />
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end", minWidth: 180 }}>
          {mv.running
            ? <><Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("mgmt:" + mv.id)}>Console</Btn><Btn t={t} size="sm" onClick={() => L.mvmStop(mv.id)}>Stop</Btn></>
            : <><Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.mvmStart(mv.id)}>Start</Btn><Btn t={t} size="sm" icon="camera" onClick={() => L.snapCreate(mv.id, "snap-" + (mv.snapshots.length + 1))}>Snapshot</Btn><Btn t={t} size="sm" variant="subtle" onClick={() => setEditing((v) => !v)}>Edit</Btn><Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => L.mvmDelete(mv.id)} /></>}
        </div>
      </div>
      {editing && !mv.running && (
        <EditBar t={t} onSave={save} onCancel={() => setEditing(false)}>
          <Field t={t} label="RAM MB" w={84}><input type="number" style={inputStyle(t)} value={ram} onChange={(e) => setRam(e.target.value)} /></Field>
          <Field t={t} label="vCPU" w={70}><input type="number" style={inputStyle(t)} value={cpu} onChange={(e) => setCpu(e.target.value)} /></Field>
          <Field t={t} label="CD / tools ISO" w={200}><input style={inputStyle(t)} value={cd} onChange={(e) => setCd(e.target.value)} placeholder="(eject)" /></Field>
          <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12, color: t.txt2, fontFamily: SANS, paddingBottom: 8, cursor: "pointer" }}>
            <span onClick={() => setNat(!nat)} style={{ width: 16, height: 16, borderRadius: 4, border: `1.5px solid ${nat ? t.accent : t.line}`, background: nat ? t.accent : "transparent", display: "grid", placeItems: "center" }}>{nat && <SvgIcon name="check" size={11} color="#fff" sw={2.2} />}</span>
            Internet (NAT)
          </label>
        </EditBar>
      )}
    </RowCard>
  );
}

function SnapshotTree({ L, t, mv }) {
  if (!mv.snapshots.length) return <div style={{ fontSize: 11, color: t.txt3, fontFamily: MONO, marginTop: 8 }}>no snapshots</div>;
  return (
    <div style={{ marginTop: 9, padding: "8px 10px", background: t.dark ? "oklch(0.16 0.012 255)" : "oklch(0.965 0.004 255)", border: `1px solid ${t.lineSoft}`, borderRadius: 7 }}>
      <div style={{ fontFamily: MONO, fontSize: 8.5, color: t.txt3, letterSpacing: 0.5, marginBottom: 8 }}>SNAPSHOT TREE · offline disk-only</div>
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 4 }}>
        {mv.snapshots.map((sn, i) => {
          const active = sn.id === mv.currentParent;   // the snapshot the live overlay sits on
          return (
          <React.Fragment key={sn.id}>
            <div title={sn.description || undefined} style={{ display: "flex", alignItems: "center", gap: 5, fontFamily: MONO, fontSize: 10.5, color: active ? t.txt : t.txt2, whiteSpace: "nowrap",
              background: active ? t.accentSoft : "transparent", border: `1px solid ${active ? t.accent : t.lineSoft}`, padding: "3px 7px", borderRadius: 5 }}>
              {active && <span style={{ color: t.accent }}>●</span>}{sn.label}{sn.protected && <SvgIcon name="lock" size={9} color={t.amber} sw={1.6} />}
              {!mv.running && <span style={{ display: "inline-flex", gap: 4, marginLeft: 2 }}>
                {!active && <span onClick={() => L.snapRestore(mv.id, sn.id)} title="Restore" style={{ cursor: "pointer", color: t.txt3, display: "flex" }}><SvgIcon name="restore" size={11} color={t.txt3} /></span>}
                <span onClick={() => L.snapProtect(mv.id, sn.id, !sn.protected)} title={sn.protected ? "Unprotect" : "Protect"} style={{ cursor: "pointer", color: sn.protected ? t.amber : t.txt3, display: "flex" }}><SvgIcon name="lock" size={11} color={sn.protected ? t.amber : t.txt3} /></span>
                {!sn.protected && <span onClick={() => L.snapDelete(mv.id, sn.id)} title="Delete" style={{ cursor: "pointer", color: t.txt3, display: "flex" }}><SvgIcon name="trash" size={11} color={t.txt3} /></span>}
              </span>}
            </div>
            {i < mv.snapshots.length - 1 && <span style={{ color: t.txt3, margin: "0 2px" }}>→</span>}
          </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}

// ---------------- Events ----------------
function EventsView({ L, t }) {
  const [sev, setSev] = React.useState("all");
  const evs = L.lab.events.filter((e) => sev === "all" || e.sev === sev);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Events" sub={`Per-lab audit log · events.jsonl · ${L.lab.events.length} entries`}
        right={<Segmented t={t} value={sev} onChange={setSev} options={[{ value: "all", label: "All" }, { value: "info", label: "Info" }, { value: "warning", label: "Warnings" }]} />} />
      <div style={{ background: t.panel, border: `1px solid ${t.lineSoft}`, borderRadius: 10, overflow: "hidden" }}>
        <div style={{ display: "flex", padding: "8px 14px", borderBottom: `1px solid ${t.lineSoft}`, fontFamily: MONO, fontSize: 9, letterSpacing: 0.6, color: t.txt3 }}>
          <span style={{ width: 70 }}>SEV</span><span style={{ width: 168 }}>TIMESTAMP</span><span style={{ width: 200 }}>OPERATION</span><span style={{ flex: 1 }}>MESSAGE</span>
        </div>
        {evs.map((e) => (
          <div key={e.id} style={{ display: "flex", alignItems: "center", padding: "9px 14px", borderBottom: `1px solid ${t.lineSoft}`, fontFamily: MONO, fontSize: 11.5 }}>
            <span style={{ width: 70 }}><span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: e.sev === "warning" ? t.amber : t.green }}><span style={{ width: 6, height: 6, borderRadius: "50%", background: e.sev === "warning" ? t.amber : t.green }}></span>{e.sev}</span></span>
            <span style={{ width: 168, color: t.txt3 }}>{e.ts}</span>
            <span style={{ width: 200, color: t.accent, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.op}</span>
            <span style={{ flex: 1, color: t.txt2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Empty({ t, label }) {
  return <div style={{ padding: "40px 20px", textAlign: "center", color: t.txt3, fontSize: 12.5, border: `1px dashed ${t.line}`, borderRadius: 10 }}>{label}</div>;
}

Object.assign(window, { GoldensView, SlotsView, ManagementView, EventsView });
