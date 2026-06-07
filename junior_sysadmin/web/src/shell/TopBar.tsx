import { type Tokens, MONO } from "../ui/tokens";
import { SvgIcon } from "../ui/icons";
import { Btn } from "../ui/components";
import type { LabStore } from "../store/useLab";

const VIEW_NAMES: Record<string, string> = {
  overview: "Control panel",
  goldens: "Goldens",
  slots: "Slots",
  mgmt: "Management VMs",
  events: "Events",
  console: "Console",
};

export function TopBar({ L, t }: { L: LabStore; t: Tokens }) {
  const crumb = VIEW_NAMES[L.view] ?? L.view;
  return (
    <header style={{ height: 52, flex: "0 0 52px", borderBottom: `1px solid ${t.lineSoft}`, display: "flex", alignItems: "center", padding: "0 18px", gap: 14, background: t.dark ? "transparent" : t.panel }}>
      <div style={{ display: "flex", alignItems: "center", gap: 7, fontFamily: MONO, fontSize: 12 }}>
        <span style={{ color: t.txt3 }}>{L.activeSlug}</span>
        <span style={{ color: t.txt3 }}>/</span>
        <span style={{ color: t.txt }}>{crumb}</span>
      </div>
      <div style={{ flex: 1 }}></div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, background: t.raised, border: `1px solid ${t.lineSoft}`, borderRadius: 7, padding: "6px 10px", width: 230, color: t.txt3, fontSize: 12 }}>
        <SvgIcon name="search" size={13} color={t.txt3} />
        <span>Search or run command…</span>
        <div style={{ flex: 1 }}></div>
        <span style={{ fontFamily: MONO, fontSize: 10.5, border: `1px solid ${t.lineSoft}`, borderRadius: 4, padding: "1px 5px" }}>⌘K</span>
      </div>
      <Btn t={t} icon="refresh" onClick={L.refresh} title="Refresh">Refresh</Btn>
    </header>
  );
}
