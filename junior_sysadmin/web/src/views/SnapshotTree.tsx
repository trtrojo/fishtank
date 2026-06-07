import { Fragment, useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens } from "../ui/tokens";
import { SvgIcon } from "../ui/icons";
import { ConfirmDialog } from "../ui/ConfirmDialog";

export function SnapshotTree({ L, t, mv }: { L: LabStore; t: Tokens; mv: any }) {
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  if (!mv.snapshots.length) {
    return <div style={{ fontSize: 11, color: t.txt3, fontFamily: "'IBM Plex Mono', monospace", marginTop: 8 }}>no snapshots</div>;
  }
  return (
    <div style={{ marginTop: 9, padding: "8px 10px", background: t.dark ? "oklch(0.16 0.012 255)" : "oklch(0.965 0.004 255)", border: `1px solid ${t.lineSoft}`, borderRadius: 7 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <div style={{ fontFamily: "'IBM Plex Mono', monospace", fontSize: 8.5, color: t.txt3, letterSpacing: 0.5, marginBottom: 8 }}>SNAPSHOT TREE · offline disk-only</div>
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 4 }}>
        {mv.snapshots.map((sn: any, i: number) => {
          const active = sn.id === mv.currentParent;
          return (
            <Fragment key={sn.id}>
              <div title={sn.description || undefined} style={{ display: "flex", alignItems: "center", gap: 5, fontFamily: "'IBM Plex Mono', monospace", fontSize: 10.5, color: active ? t.txt : t.txt2, whiteSpace: "nowrap",
                background: active ? t.accentSoft : "transparent", border: `1px solid ${active ? t.accent : t.lineSoft}`, padding: "3px 7px", borderRadius: 5 }}>
                {active && <span style={{ color: t.accent }}>●</span>}{sn.label}{sn.protected && <SvgIcon name="lock" size={9} color={t.amber} sw={1.6} />}
                {!mv.running && (
                  <span style={{ display: "inline-flex", gap: 4, marginLeft: 2 }}>
                    {!active && <span onClick={() => L.snapRestore(mv.id, sn.id)} title="Restore" style={{ cursor: "pointer", color: t.txt3, display: "flex" }}><SvgIcon name="restore" size={11} color={t.txt3} /></span>}
                    <span onClick={() => L.snapProtect(mv.id, sn.id, !sn.protected)} title={sn.protected ? "Unprotect" : "Protect"} style={{ cursor: "pointer", color: sn.protected ? t.amber : t.txt3, display: "flex" }}><SvgIcon name="lock" size={11} color={sn.protected ? t.amber : t.txt3} /></span>
                    {!sn.protected && <span onClick={() => setConfirm({ title: `Delete snapshot "${sn.label}"?`, run: () => L.snapDelete(mv.id, sn.id) })} title="Delete" style={{ cursor: "pointer", color: t.txt3, display: "flex" }}><SvgIcon name="trash" size={11} color={t.txt3} /></span>}
                  </span>
                )}
              </div>
              {i < mv.snapshots.length - 1 && <span style={{ color: t.txt3, margin: "0 2px" }}>→</span>}
            </Fragment>
          );
        })}
      </div>
    </div>
  );
}
