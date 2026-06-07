import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO, SANS } from "../ui/tokens";
import { Btn, StatusBadge, Tag, Field, inputStyle, statusMeta } from "../ui/components";
import { SvgIcon } from "../ui/icons";
import { RowCard, Thumb, CreateBar, EditBar, Empty, PageHeader } from "./common";
import { SnapshotTree } from "./SnapshotTree";
import { ConfirmDialog } from "../ui/ConfirmDialog";

function MvmRow({ mv, L, t }: { mv: any; L: LabStore; t: Tokens }) {
  const m = statusMeta(mv, "mgmt", t);
  const [editing, setEditing] = useState(false);
  const [nat, setNat] = useState(!!mv.externalNic);
  const [ram, setRam] = useState(mv.hardware.ram_mb);
  const [cpu, setCpu] = useState(mv.hardware.cpu);
  const [cd, setCd] = useState(mv.cd || "");
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const save = () => { L.mvmEdit(mv.id, { nat, ram, cpu, cd }); setEditing(false); };
  return (
    <RowCard t={t} accent={m.c}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
        <Thumb t={t} slug={L.activeSlug} vmKind="mgmt" id={mv.id} running={mv.running} transition={mv.transition} />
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
            ? (
              <>
                <Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("mgmt:" + mv.id)}>Console</Btn>
                <Btn t={t} size="sm" onClick={() => L.mvmStop(mv.id)}>Stop</Btn>
              </>
            )
            : (
              <>
                <Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.mvmStart(mv.id)}>Start</Btn>
                <Btn t={t} size="sm" icon="camera" onClick={() => L.snapCreate(mv.id, "snap-" + (mv.snapshots.length + 1))}>Snapshot</Btn>
                <Btn t={t} size="sm" variant="subtle" onClick={() => setEditing((v) => !v)}>Edit</Btn>
                <Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => setConfirm({ title: `Delete VM "${mv.name}"?`, run: () => L.mvmDelete(mv.id) })} />
              </>
            )}
        </div>
      </div>
      {editing && !mv.running && (
        <EditBar t={t} onSave={save} onCancel={() => setEditing(false)}>
          <Field t={t} label="RAM MB" w={84}><input type="number" style={inputStyle(t)} value={ram} onChange={(e) => setRam(Number(e.target.value))} /></Field>
          <Field t={t} label="vCPU" w={70}><input type="number" style={inputStyle(t)} value={cpu} onChange={(e) => setCpu(Number(e.target.value))} /></Field>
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

export function ManagementView({ L, t }: { L: LabStore; t: Tokens }) {
  const [name, setName] = useState("");
  const [iso, setIso] = useState("");
  const [size, setSize] = useState(20);
  const [ram, setRam] = useState(1024);
  const [cpu, setCpu] = useState(1);
  const [nat, setNat] = useState(false);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Management VMs" sub="Persistent 'pet' VMs — domain controllers, routers, tooling, with snapshot trees" />
      <CreateBar t={t} onSubmit={() => { if (name) { L.mvmCreate({ name, iso, size, ram, cpu, nat }); setName(""); setIso(""); setNat(false); } }}>
        <Field t={t} label="Name" w={140}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="dc02" /></Field>
        <Field t={t} label="Install ISO (optional)" w={200}><input style={inputStyle(t)} value={iso} onChange={(e) => setIso(e.target.value)} placeholder="/iso/winserver.iso" /></Field>
        <Field t={t} label="Disk GB" w={84}><input type="number" style={inputStyle(t)} value={size} onChange={(e) => setSize(Number(e.target.value))} /></Field>
        <Field t={t} label="RAM MB" w={84}><input type="number" style={inputStyle(t)} value={ram} onChange={(e) => setRam(Number(e.target.value))} /></Field>
        <Field t={t} label="vCPU" w={70}><input type="number" style={inputStyle(t)} value={cpu} onChange={(e) => setCpu(Number(e.target.value))} /></Field>
        <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12, color: t.txt2, fontFamily: SANS, paddingBottom: 8, cursor: "pointer" }}>
          <span onClick={() => setNat(!nat)} style={{ width: 16, height: 16, borderRadius: 4, border: `1.5px solid ${nat ? t.accent : t.line}`, background: nat ? t.accent : "transparent", display: "grid", placeItems: "center" }}>{nat && <SvgIcon name="check" size={11} color="#fff" sw={2.2} />}</span>
          Internet (NAT)
        </label>
        <Btn t={t} variant="primary" icon="plus">Create VM</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.mvms.length === 0 && <Empty t={t} label="No management VMs yet." />}
        {L.lab.mvms.map((mv: any) => <MvmRow key={mv.id} mv={mv} L={L} t={t} />)}
      </div>
    </div>
  );
}
