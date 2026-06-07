import { useState, Fragment } from "react";
import { type Tokens, MONO } from "../ui/tokens";
import { SvgIcon } from "../ui/icons";
import type { LabStore } from "../store/useLab";

export function ProjectSwitcher({ L, t }: { L: LabStore; t: Tokens }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ padding: "12px 12px 8px", position: "relative" }}>
      <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 6, paddingLeft: 4 }}>PROJECT</div>
      <div onClick={() => setOpen((o) => !o)} style={{ background: t.raised, border: `1px solid ${open ? t.accent : t.line}`, borderRadius: 8, padding: "8px 10px", display: "flex", alignItems: "center", justifyContent: "space-between", cursor: "pointer" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
          <span style={{ width: 7, height: 7, borderRadius: "50%", background: t.green, flex: "0 0 auto" }}></span>
          <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{L.activeSlug}</span>
        </div>
        <span style={{ color: t.txt3, transform: open ? "rotate(90deg)" : "none", transition: "transform .15s", display: "flex" }}>
          <SvgIcon name="chevron" size={12} color={t.txt3} />
        </span>
      </div>
      {open && (
        <div style={{ position: "absolute", left: 12, right: 12, top: 64, zIndex: 30, background: t.panel, border: `1px solid ${t.line}`, borderRadius: 8, boxShadow: t.shadow, overflow: "hidden", padding: 4 }}>
          {L.projects.map((p) => (
            <Fragment key={p}>
              <div onClick={() => { L.switchProject(p); setOpen(false); }} style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 9px", borderRadius: 6, cursor: "pointer", fontFamily: MONO, fontSize: 12,
                background: p === L.activeSlug ? t.accentSoft : "transparent", color: p === L.activeSlug ? t.txt : t.txt2 }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", background: p === L.activeSlug ? t.green : t.txt3 }}></span>{p}
              </div>
            </Fragment>
          ))}
          <div style={{ height: 1, background: t.lineSoft, margin: "4px 2px" }}></div>
          <div style={{ display: "flex", alignItems: "center", gap: 7, padding: "8px 9px", color: t.txt3, fontSize: 11.5, cursor: "not-allowed", opacity: 0.5 }}>
            <SvgIcon name="plus" size={12} color={t.txt3} /> New project…
          </div>
        </div>
      )}
    </div>
  );
}
