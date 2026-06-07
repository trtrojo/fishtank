import { useState, useEffect } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn, StatusBadge, Tag, Field, inputStyle, statusMeta } from "../ui/components";
import { RowCard, Thumb, CreateBar, EditBar, Empty, PageHeader } from "./common";
import { ConfirmDialog } from "../ui/ConfirmDialog";

function SlotRow({ s, L, t }: { s: any; L: LabStore; t: Tokens }) {
  const m = statusMeta(s, "slot", t);
  const [editing, setEditing] = useState(false);
  const [host, setHost] = useState(s.host);
  const [role, setRole] = useState(s.role || "");
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const save = () => { L.slotEdit(s.id, { hostname: host, role }); setEditing(false); };
  return (
    <RowCard t={t} accent={m.c}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <Thumb t={t} slug={L.activeSlug} vmKind="slot" id={s.id} running={s.running} transition={s.transition} />
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
            <span style={{ fontFamily: MONO, fontSize: 14, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{s.name}</span>
            <StatusBadge m={m} t={t} />
          </div>
          <div style={{ display: "flex", gap: 7, marginTop: 5, flexWrap: "wrap" }}>
            <Tag t={t}>host {s.host}</Tag>
            <Tag t={t}>← {s.golden}</Tag>
            <Tag t={t}>{s.mac}</Tag>
            {s.role && <Tag t={t}>{s.role}</Tag>}
          </div>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end", minWidth: 220 }}>
          {!s.running && <Btn t={t} size="sm" variant="subtle" onClick={() => setEditing((v) => !v)}>Edit</Btn>}
          {s.state === "empty" && (
            <>
              <Btn t={t} size="sm" variant="primary" icon="plus" onClick={() => L.slotDeploy(s.id)}>Deploy overlay</Btn>
              <Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => setConfirm({ title: `Delete slot "${s.name}"?`, run: () => L.slotDelete(s.id) })} />
            </>
          )}
          {s.state === "deployed" && !s.running && (
            <>
              <Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.slotStart(s.id)}>Start</Btn>
              <Btn t={t} size="sm" icon="restore" onClick={() => setConfirm({ title: `Reset slot "${s.name}"?`, run: () => L.slotReset(s.id) })}>Reset</Btn>
              <Btn t={t} size="sm" onClick={() => L.slotUndeploy(s.id)}>Undeploy</Btn>
            </>
          )}
          {s.running && (
            <>
              <Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("slot:" + s.id)}>Console</Btn>
              <Btn t={t} size="sm" icon="restore" onClick={() => setConfirm({ title: `Reset slot "${s.name}"?`, run: () => L.slotReset(s.id) })}>Reset</Btn>
              <Btn t={t} size="sm" onClick={() => L.slotStop(s.id)}>Stop</Btn>
            </>
          )}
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

export function SlotsView({ L, t }: { L: LabStore; t: Tokens }) {
  const ready = L.lab.goldens.filter((g: any) => g.state === "ready");
  const [name, setName] = useState("");
  const [host, setHost] = useState("");
  const [role, setRole] = useState("");
  const [gid, setGid] = useState(ready[0] ? ready[0].id : "");
  useEffect(() => { if (!gid && ready[0]) setGid(ready[0].id); }, [ready.length]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Slots" sub="Durable Windows identities — disposable disk, persistent host & MAC" />
      <CreateBar t={t} onSubmit={() => { if (name && host && gid) { L.slotCreate({ name, hostname: host, goldenId: gid, role }); setName(""); setHost(""); setRole(""); } }}>
        <Field t={t} label="Slot name" w={160}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="analyst-03" /></Field>
        <Field t={t} label="Hostname" w={140}><input style={inputStyle(t)} value={host} onChange={(e) => setHost(e.target.value)} placeholder="WIN-A03" /></Field>
        <Field t={t} label="Role (optional)" w={150}><input style={inputStyle(t)} value={role} onChange={(e) => setRole(e.target.value)} placeholder="analyst workstation" /></Field>
        <Field t={t} label="Bound golden" w={160}>
          <select style={{ ...inputStyle(t), appearance: "auto" }} value={gid} onChange={(e) => setGid(e.target.value)}>
            {ready.length
              ? ready.map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)
              : <option value="">no sealed goldens</option>}
          </select>
        </Field>
        <Btn t={t} variant="primary" icon="plus" disabled={!ready.length}>Create slot</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.slots.length === 0 && <Empty t={t} label="No slots yet — a slot owns a Windows identity you can drop clean disks into." />}
        {L.lab.slots.map((s: any) => <SlotRow key={s.id} s={s} L={L} t={t} />)}
      </div>
    </div>
  );
}
