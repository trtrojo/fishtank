// app-ui.jsx — design tokens + reusable atoms for the Mission Control app.
// Exports to window: tokens, statusMeta, SvgIcon, Btn, IconBtn, StatusBadge, Tag, Field, Segmented, Spinner.

function tokens(theme) {
  if (theme === "light") return {
    app: "oklch(0.965 0.004 255)", panel: "oklch(0.998 0.001 255)", raised: "oklch(0.975 0.003 255)",
    rail: "oklch(0.985 0.003 255)", line: "oklch(0.885 0.006 255)", lineSoft: "oklch(0.93 0.005 255)",
    txt: "oklch(0.27 0.015 255)", txt2: "oklch(0.46 0.012 255)", txt3: "oklch(0.62 0.012 255)",
    accent: "oklch(0.55 0.17 255)", accentText: "#fff", accentSoft: "oklch(0.55 0.17 255 / .12)",
    green: "oklch(0.55 0.14 150)", amber: "oklch(0.62 0.13 72)", red: "oklch(0.56 0.19 25)",
    greenSoft: "oklch(0.55 0.14 150 / .12)", amberSoft: "oklch(0.62 0.13 72 / .14)", redSoft: "oklch(0.56 0.19 25 / .1)",
    shadow: "0 1px 2px rgba(20,28,45,.06), 0 4px 14px rgba(20,28,45,.05)", dark: false,
  };
  return {
    app: "oklch(0.168 0.012 255)", panel: "oklch(0.205 0.014 255)", raised: "oklch(0.247 0.015 255)",
    rail: "oklch(0.185 0.013 255)", line: "oklch(0.31 0.015 255)", lineSoft: "oklch(0.26 0.013 255)",
    txt: "oklch(0.96 0.006 255)", txt2: "oklch(0.72 0.013 255)", txt3: "oklch(0.55 0.013 255)",
    accent: "oklch(0.64 0.16 255)", accentText: "#fff", accentSoft: "oklch(0.64 0.16 255 / .16)",
    green: "oklch(0.76 0.15 150)", amber: "oklch(0.80 0.14 75)", red: "oklch(0.66 0.19 25)",
    greenSoft: "oklch(0.76 0.15 150 / .15)", amberSoft: "oklch(0.80 0.14 75 / .16)", redSoft: "oklch(0.66 0.19 25 / .16)",
    shadow: "0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.22)", dark: true,
  };
}
const MONO = "'IBM Plex Mono', monospace";
const SANS = "'IBM Plex Sans', system-ui, sans-serif";

// status: returns {label, c, soft, dot}
function statusMeta(item, kind, t) {
  if (item.transition) return { label: item.transition, c: t.amber, soft: t.amberSoft, pulse: true };
  if (kind === "golden") {
    if (item.state === "draft" && item.running) return { label: "BUILDING", c: t.amber, soft: t.amberSoft, pulse: true };
    if (item.state === "draft") return { label: "DRAFT", c: t.txt3, soft: "transparent", outline: true };
    return { label: "SEALED", c: t.green, soft: t.greenSoft, lock: true };
  }
  if (kind === "slot") {
    if (item.state === "empty") return { label: "EMPTY", c: t.txt3, soft: "transparent", dashed: true };
    if (item.running) return { label: "RUNNING", c: t.green, soft: t.greenSoft, live: true };
    if (item.paused) return { label: "PAUSED", c: t.amber, soft: t.amberSoft };
    return { label: "DEPLOYED", c: t.accent, soft: t.accentSoft };
  }
  if (item.running) return { label: "RUNNING", c: t.green, soft: t.greenSoft, live: true };
  if (item.paused) return { label: "PAUSED", c: t.amber, soft: t.amberSoft };
  return { label: "STOPPED", c: t.txt3, soft: "transparent", outline: true };
}

const ICONS = {
  play: { fill: "M5 3.4v9.2l7.5-4.6z" },
  stop: { fill: "M4.2 4.2h7.6v7.6h-7.6z", rx: 1 },
  reboot: { stroke: "M12.6 8a4.6 4.6 0 1 1-1.4-3.3M12.7 2.2v3h-3" },
  pause: { fill: "M4.5 3.5h2.2v9h-2.2zM9.3 3.5h2.2v9h-2.2z" },
  term: { stroke: "M3.6 5l3 3-3 3M8.8 11h3.6" },
  power: { stroke: "M8 2.6v5M5 4.6a4 4 0 1 0 6 0" },
  plus: { stroke: "M8 3.2v9.6M3.2 8h9.6" },
  refresh: { stroke: "M13 8a5 5 0 1 1-1.5-3.6M13 3v2.6h-2.6" },
  camera: { stroke: "M2.6 5.5h2l1-1.4h4.8l1 1.4h2v7H2.6zM8 11.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z" },
  lock: { stroke: "M4.6 7.2V5.4a3.4 3.4 0 0 1 6.8 0v1.8M3.6 7.2h8.8v6H3.6z" },
  trash: { stroke: "M3.4 4.4h9.2M6 4.4V3.2h4v1.2M4.6 4.4l.6 8.4h5.6l.6-8.4" },
  clone: { stroke: "M6 6h7v7H6zM3 3h7v3M3 3v7h3" },
  restore: { stroke: "M3 8a5 5 0 1 1 1.5 3.6M3 13v-2.6h2.6" },
  link: { stroke: "M6.5 9.5l3-3M7 5l1-1a2.4 2.4 0 0 1 3.4 3.4l-1 1M9 11l-1 1A2.4 2.4 0 0 1 4.6 8.6l1-1" },
  chevron: { stroke: "M5.5 4l4 4-4 4" },
  search: { stroke: "M7.2 12a4.8 4.8 0 1 0 0-9.6 4.8 4.8 0 0 0 0 9.6zM11 11l2.4 2.4" },
  check: { stroke: "M3.5 8.2l3 3 6-6.4" },
  x: { stroke: "M4 4l8 8M12 4l-8 8" },
};
function SvgIcon({ name, color = "currentColor", size = 16, sw = 1.5 }) {
  const d = ICONS[name] || {};
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" style={{ display: "block", flex: "0 0 auto" }}>
      {d.fill && <path d={d.fill} fill={color} />}
      {d.stroke && <path d={d.stroke} stroke={color} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" />}
    </svg>
  );
}

function Btn({ t, variant = "ghost", size = "md", icon, children, onClick, disabled, title, style }) {
  const [hover, setHover] = React.useState(false);
  const pad = size === "sm" ? "5px 9px" : size === "lg" ? "9px 15px" : "7px 12px";
  const fs = size === "sm" ? 11.5 : size === "lg" ? 13.5 : 12.5;
  let bg, col, bd;
  if (variant === "primary") { bg = t.accent; col = t.accentText; bd = t.accent; }
  else if (variant === "danger") { bg = hover ? t.red : t.redSoft; col = hover ? "#fff" : t.red; bd = t.red; }
  else if (variant === "subtle") { bg = "transparent"; col = t.txt2; bd = "transparent"; }
  else { bg = t.raised; col = t.txt; bd = t.line; }
  return (
    <button title={title} disabled={disabled} onClick={onClick}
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

function IconBtn({ t, icon, color, title, onClick }) {
  const [h, setH] = React.useState(false);
  return (
    <button title={title} onClick={onClick} onMouseEnter={() => setH(true)} onMouseLeave={() => setH(false)}
      style={{ width: 26, height: 26, borderRadius: 6, border: `1px solid ${h ? (color || t.line) : t.lineSoft}`, background: h ? t.raised : "transparent",
        display: "grid", placeItems: "center", cursor: "pointer", transition: "border .12s, background .12s" }}>
      <SvgIcon name={icon} size={14} color={color || t.txt2} />
    </button>
  );
}

function StatusBadge({ m, t, size = "md" }) {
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

function Tag({ t, children, color }) {
  return <span style={{ fontFamily: MONO, fontSize: 9.5, color: color || t.txt3, background: "transparent", border: `1px solid ${color || t.lineSoft}`, padding: "1.5px 6px", borderRadius: 4, whiteSpace: "nowrap" }}>{children}</span>;
}

function Field({ t, label, children, w }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 5, width: w, minWidth: 0 }}>
      <span style={{ fontFamily: MONO, fontSize: 9.5, letterSpacing: 0.4, color: t.txt3, textTransform: "uppercase" }}>{label}</span>
      {children}
    </label>
  );
}
function inputStyle(t) {
  return { fontFamily: MONO, fontSize: 12.5, color: t.txt, background: t.dark ? "oklch(0.16 0.012 255)" : t.app, border: `1px solid ${t.line}`,
    borderRadius: 7, padding: "8px 10px", outline: "none", width: "100%", boxSizing: "border-box" };
}

function Segmented({ t, value, options, onChange, mono = true, size = "md" }) {
  return (
    <div style={{ display: "inline-flex", background: t.raised, border: `1px solid ${t.lineSoft}`, borderRadius: 8, padding: 2 }}>
      {options.map((o) => {
        const v = typeof o === "string" ? o : o.value;
        const lbl = typeof o === "string" ? o : o.label;
        const on = v === value;
        return (
          <button key={v} onClick={() => onChange(v)} style={{ fontFamily: mono ? MONO : SANS, fontSize: size === "sm" ? 10.5 : 11.5, fontWeight: 500,
            padding: size === "sm" ? "4px 9px" : "5px 11px", borderRadius: 6, border: "none", cursor: "pointer",
            background: on ? t.accent : "transparent", color: on ? t.accentText : t.txt3, transition: "background .12s, color .12s" }}>{lbl}</button>
        );
      })}
    </div>
  );
}

function Spinner({ c, size = 13 }) {
  return <span className="jr-spin" style={{ width: size, height: size, borderRadius: "50%", border: `2px solid ${c}`, borderTopColor: "transparent", display: "inline-block" }}></span>;
}

Object.assign(window, { tokens, statusMeta, SvgIcon, Btn, IconBtn, StatusBadge, Tag, Field, inputStyle, Segmented, Spinner, MONO, SANS });
