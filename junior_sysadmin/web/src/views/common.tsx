import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { MONO, type Tokens } from "../ui/tokens";
import { Btn, Spinner } from "../ui/components";
import { api } from "../api/client";
import { kindMap } from "../store/normalize";
import type { ViewKind } from "../api/types";

// ---- Screenshot ----
// Live screenshot thumbnail; refreshes on a slow tick when running, else shows "off".
export function Screenshot({ slug, kind, id, running, t, dim }:
  { slug: string; kind: ViewKind; id: string; running: boolean; t: Tokens; dim?: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!running) return;
    const h = setInterval(() => setTick((n) => n + 1), 3000);
    return () => clearInterval(h);
  }, [running]);
  if (!running) {
    return <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center",
      color: t.txt3, fontFamily: "monospace", fontSize: 10, background: "#000" }}>(off)</div>;
  }
  const seg = kindMap(kind).seg;
  return <img alt="" src={api.screenshotUrl(slug, seg, id, tick)}
    style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
      objectFit: "cover", filter: dim ? "brightness(.5)" : "none", background: "#000" }}
    onError={(e) => { (e.target as HTMLImageElement).style.visibility = "hidden"; }} />;
}

// ---- Thumb ----
export function Thumb({ t, slug, vmKind, id, running, transition, w = 86 }:
  { t: Tokens; slug: string; vmKind: ViewKind; id: string; running: boolean; transition?: string | null; w?: number }) {
  return (
    <div style={{ position: "relative", width: w, height: w * 0.72, background: "#000", borderRadius: 5, overflow: "hidden", border: `1px solid ${t.lineSoft}`, flex: "0 0 auto" }}>
      <Screenshot slug={slug} kind={vmKind} id={id} running={running} t={t} dim={!!transition} />
      {transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}><Spinner c={t.amber} size={16} /></div>}
    </div>
  );
}

// ---- RowCard ----
export function RowCard({ t, accent, children }:
  { t: Tokens; accent: string; children?: ReactNode }) {
  return <div style={{ background: t.panel, border: `1px solid ${t.lineSoft}`, borderLeft: `2px solid ${accent}`, borderRadius: 8, padding: "12px 14px", boxShadow: t.shadow }}>{children}</div>;
}

// ---- LifecycleRail ----
export function LifecycleRail({ t, steps, on }:
  { t: Tokens; steps: string[]; on: number }) {
  return (
    <div style={{ display: "flex", alignItems: "center", maxWidth: 260 }}>
      {steps.map((s, i) => (
        <span key={s} style={{ display: "contents" }}>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
            <span style={{ width: 9, height: 9, borderRadius: "50%", background: i <= on ? (i === on ? t.amber : t.green) : "transparent", border: `1.5px solid ${i <= on ? (i === on ? t.amber : t.green) : t.line}` }}></span>
            <span style={{ fontFamily: MONO, fontSize: 8.5, color: i <= on ? t.txt2 : t.txt3, letterSpacing: 0.3 }}>{s}</span>
          </div>
          {i < steps.length - 1 && <div style={{ flex: 1, height: 1.5, background: i < on ? t.green : t.line, margin: "0 6px", marginBottom: 12, minWidth: 22 }}></div>}
        </span>
      ))}
    </div>
  );
}

// ---- CreateBar ----
export function CreateBar({ t, children, onSubmit }:
  { t: Tokens; children?: ReactNode; onSubmit: () => void }) {
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }} style={{ display: "flex", alignItems: "flex-end", gap: 10, padding: 14, background: t.rail, border: `1px solid ${t.lineSoft}`, borderRadius: 10, marginBottom: 16, flexWrap: "wrap" }}>
      {children}
    </form>
  );
}

// ---- EditBar ----
// Inline editor revealed under a row card — wires to the PATCH endpoints.
export function EditBar({ t, children, onSave, onCancel }:
  { t: Tokens; children?: ReactNode; onSave: () => void; onCancel: () => void }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 10, marginTop: 12, paddingTop: 12, borderTop: `1px solid ${t.lineSoft}`, flexWrap: "wrap" }}>
      {children}
      <Btn t={t} variant="primary" icon="check" size="sm" onClick={onSave}>Save</Btn>
      <Btn t={t} variant="subtle" size="sm" onClick={onCancel}>Cancel</Btn>
    </div>
  );
}

// ---- Empty ----
export function Empty({ t, label }:
  { t: Tokens; label: string }) {
  return <div style={{ padding: "40px 20px", textAlign: "center", color: t.txt3, fontSize: 12.5, border: `1px dashed ${t.line}`, borderRadius: 10 }}>{label}</div>;
}

// ---- PageHeader ----
export function PageHeader({ t, title, sub, right }:
  { t: Tokens; title: string; sub: string; right?: ReactNode }) {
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

