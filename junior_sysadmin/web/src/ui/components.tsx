import { useState } from "react";
import type { ReactNode, CSSProperties } from "react";
import { SvgIcon } from "./icons";
import { MONO, SANS, type Tokens } from "./tokens";

export function statusMeta(vm: any, kind: string, t: Tokens) {
  if (vm.transition) return { label: vm.transition, c: t.amber, soft: t.amberSoft, pulse: true };
  if (kind === "golden") {
    if (vm.state === "draft" && vm.running) return { label: "BUILDING", c: t.amber, soft: t.amberSoft, pulse: true };
    if (vm.state === "draft") return { label: "DRAFT", c: t.txt3, soft: "transparent", outline: true };
    return { label: "SEALED", c: t.green, soft: t.greenSoft, lock: true };
  }
  if (kind === "slot") {
    if (vm.state === "empty") return { label: "EMPTY", c: t.txt3, soft: "transparent", dashed: true };
    if (vm.running) return { label: "RUNNING", c: t.green, soft: t.greenSoft, live: true };
    if (vm.paused) return { label: "PAUSED", c: t.amber, soft: t.amberSoft };
    return { label: "DEPLOYED", c: t.accent, soft: t.accentSoft };
  }
  if (vm.running) return { label: "RUNNING", c: t.green, soft: t.greenSoft, live: true };
  if (vm.paused) return { label: "PAUSED", c: t.amber, soft: t.amberSoft };
  return { label: "STOPPED", c: t.txt3, soft: "transparent", outline: true };
}

export function Btn({ t, variant = "ghost", size = "md", icon, children, onClick, disabled, title, style }: {
  t: Tokens; variant?: "primary" | "danger" | "subtle" | "ghost"; size?: "sm" | "md" | "lg";
  icon?: string; children?: ReactNode; onClick?: () => void; disabled?: boolean; title?: string;
  style?: CSSProperties;
}) {
  const [hover, setHover] = useState(false);
  const pad = size === "sm" ? "5px 9px" : size === "lg" ? "9px 15px" : "7px 12px";
  const fs = size === "sm" ? 11.5 : size === "lg" ? 13.5 : 12.5;
  let bg, col, bd;
  if (variant === "primary") { bg = t.accent; col = t.accentText; bd = t.accent; }
  else if (variant === "danger") { bg = hover ? t.red : t.redSoft; col = hover ? "#fff" : t.red; bd = t.red; }
  else if (variant === "subtle") { bg = "transparent"; col = t.txt2; bd = "transparent"; }
  else { bg = t.raised; col = t.txt; bd = t.line; }
  return (
    <button type="button" title={title} disabled={disabled} onClick={onClick}
      onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      style={{ display: "inline-flex", alignItems: "center", gap: icon ? 6 : 0, justifyContent: "center", fontFamily: SANS, fontSize: fs, fontWeight: 500,
        padding: pad, borderRadius: 7, cursor: disabled ? "not-allowed" : "pointer", whiteSpace: "nowrap", lineHeight: 1,
        background: bg, color: col, border: `1px solid ${bd}`, opacity: disabled ? 0.45 : 1, filter: hover && variant !== "danger" && !disabled ? "brightness(1.08)" : "none",
        transition: "filter .12s, background .12s, color .12s", ...style }}>
      {icon && <SvgIcon name={icon} size={size === "sm" ? 13 : 14} color={col} />}
      {children}
    </button>
  );
}

export function IconBtn({ t, icon, color, title, onClick }: {
  t: Tokens; icon: string; color?: string; title?: string; onClick?: () => void;
}) {
  const [h, setH] = useState(false);
  return (
    <button type="button" title={title} onClick={onClick} onMouseEnter={() => setH(true)} onMouseLeave={() => setH(false)}
      style={{ width: 26, height: 26, borderRadius: 6, border: `1px solid ${h ? (color || t.line) : t.lineSoft}`, background: h ? t.raised : "transparent",
        display: "grid", placeItems: "center", cursor: "pointer", transition: "border .12s, background .12s" }}>
      <SvgIcon name={icon} size={14} color={color || t.txt2} />
    </button>
  );
}

export function StatusBadge({ m, t, size = "md" }: {
  m: { label: string; c: string; soft: string; live?: boolean; pulse?: boolean; lock?: boolean; dashed?: boolean; outline?: boolean };
  t: Tokens; size?: "sm" | "md";
}) {
  const fs = size === "sm" ? 8.5 : 9;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontFamily: MONO, fontSize: fs, letterSpacing: 0.4, fontWeight: 600, color: m.c,
      background: m.soft, border: m.dashed ? `1px dashed ${t.line}` : (m.outline ? `1px solid ${t.lineSoft}` : `1px solid ${m.c}`),
      padding: "2px 6px", borderRadius: 4, whiteSpace: "nowrap" }}>
      {m.live && <span style={{ width: 6, height: 6, borderRadius: "50%", background: m.c, boxShadow: `0 0 0 2px ${m.soft}` }}></span>}
      {m.pulse && <span className="jr-pulse" style={{ width: 6, height: 6, borderRadius: "50%", background: m.c }}></span>}
      {m.lock && <SvgIcon name="lock" size={9} color={m.c} sw={1.6} />}
      {m.label}
    </span>
  );
}

export function Tag({ t, children, color }: {
  t: Tokens; children?: ReactNode; color?: string;
}) {
  return <span style={{ fontFamily: MONO, fontSize: 9.5, color: color || t.txt3, background: "transparent", border: `1px solid ${color || t.lineSoft}`, padding: "1.5px 6px", borderRadius: 4, whiteSpace: "nowrap" }}>{children}</span>;
}

export function Field({ t, label, children, w }: {
  t: Tokens; label: string; children?: ReactNode; w?: number | string;
}) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 5, width: w, minWidth: 0 }}>
      <span style={{ fontFamily: MONO, fontSize: 9.5, letterSpacing: 0.4, color: t.txt3, textTransform: "uppercase" }}>{label}</span>
      {children}
    </label>
  );
}

export function inputStyle(t: Tokens): CSSProperties {
  return { fontFamily: MONO, fontSize: 12.5, color: t.txt, background: t.dark ? "oklch(0.16 0.012 255)" : t.app, border: `1px solid ${t.line}`,
    borderRadius: 7, padding: "8px 10px", outline: "none", width: "100%", boxSizing: "border-box" };
}

export function Segmented({ t, value, options, onChange, mono = true, size = "md" }: {
  t: Tokens; value: string; options: (string | { value: string; label: string })[]; onChange: (v: string) => void;
  mono?: boolean; size?: "sm" | "md";
}) {
  return (
    <div style={{ display: "inline-flex", background: t.raised, border: `1px solid ${t.lineSoft}`, borderRadius: 8, padding: 2 }}>
      {options.map((o) => {
        const v = typeof o === "string" ? o : o.value;
        const lbl = typeof o === "string" ? o : o.label;
        const on = v === value;
        return (
          <button type="button" key={v} onClick={() => onChange(v)} style={{ fontFamily: mono ? MONO : SANS, fontSize: size === "sm" ? 10.5 : 11.5, fontWeight: 500,
            padding: size === "sm" ? "4px 9px" : "5px 11px", borderRadius: 6, border: "none", cursor: "pointer",
            background: on ? t.accent : "transparent", color: on ? t.accentText : t.txt3, transition: "background .12s, color .12s" }}>{lbl}</button>
        );
      })}
    </div>
  );
}

export function Spinner({ c, size = 13 }: { c: string; size?: number }) {
  return <span className="jr-spin" style={{ width: size, height: size, borderRadius: "50%", border: `2px solid ${c}`, borderTopColor: "transparent", display: "inline-block" }}></span>;
}
