import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn, StatusBadge, Tag, Field, inputStyle, statusMeta } from "../ui/components";
import { RowCard, Thumb, LifecycleRail, CreateBar, Empty, PageHeader } from "./common";
import { ConfirmDialog } from "../ui/ConfirmDialog";

export function GoldensView({ L, t }: { L: LabStore; t: Tokens }) {
  const [name, setName] = useState("");
  const [iso, setIso] = useState("");
  const [size, setSize] = useState(20);
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <PageHeader t={t} title="Goldens" sub="Immutable master images — build from an ISO, then seal read-only" />
      <CreateBar t={t} onSubmit={() => { if (name && iso) { L.goldenCreate({ name, iso, size }); setName(""); setIso(""); } }}>
        <Field t={t} label="Golden name" w={180}><input style={inputStyle(t)} value={name} onChange={(e) => setName(e.target.value)} placeholder="win10-22h2" /></Field>
        <Field t={t} label="Install ISO path (host)" w={260}><input style={inputStyle(t)} value={iso} onChange={(e) => setIso(e.target.value)} placeholder="/iso/win10.iso" /></Field>
        <Field t={t} label="Disk GB" w={90}><input type="number" style={inputStyle(t)} value={size} onChange={(e) => setSize(Number(e.target.value))} /></Field>
        <Btn t={t} variant="primary" icon="plus">Create draft</Btn>
      </CreateBar>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {L.lab.goldens.length === 0 && <Empty t={t} label="No goldens yet — create a draft from an install ISO." />}
        {L.lab.goldens.map((g: any) => {
          const m = statusMeta(g, "golden", t);
          const on = g.state === "ready" ? 2 : (g.running ? 1 : 0);
          return (
            <RowCard key={g.id} t={t} accent={m.c}>
              <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                <Thumb t={t} slug={L.activeSlug} vmKind="golden" id={g.id} running={g.running} transition={g.transition} />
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
                  {g.state === "draft" && !g.running && (
                    <>
                      <Btn t={t} size="sm" variant="primary" icon="play" onClick={() => L.goldenStartBuilder(g.id)}>Start builder</Btn>
                      <Btn t={t} size="sm" icon="lock" onClick={() => L.goldenFinalize(g.id)}>Finalize</Btn>
                    </>
                  )}
                  {g.running && (
                    <>
                      <Btn t={t} size="sm" variant="primary" icon="term" onClick={() => L.openConsole("golden:" + g.id)}>Console</Btn>
                      <Btn t={t} size="sm" onClick={() => L.power("shutdown", "golden:" + g.id)}>Stop</Btn>
                    </>
                  )}
                  {g.state === "ready" && <Btn t={t} size="sm" icon="clone" onClick={() => L.goldenClone(g.id, g.name + "-r2")}>Clone</Btn>}
                  <Btn t={t} size="sm" variant="subtle" icon="trash" onClick={() => setConfirm({ title: `Delete golden "${g.name}"?`, run: () => L.goldenDelete(g.id) })} />
                </div>
              </div>
            </RowCard>
          );
        })}
      </div>
    </div>
  );
}
