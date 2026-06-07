import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Segmented } from "../ui/components";
import { PageHeader } from "./common";

export function EventsView({ L, t }: { L: LabStore; t: Tokens }) {
  const [sev, setSev] = useState("all");
  const evs = L.lab.events.filter((e: any) => sev === "all" || e.sev === sev);
  return (
    <div style={{ flex: 1, padding: "16px 22px", overflow: "auto" }}>
      <PageHeader t={t} title="Events" sub={`Per-lab audit log · events.jsonl · ${L.lab.events.length} entries`}
        right={<Segmented t={t} value={sev} onChange={setSev} options={[{ value: "all", label: "All" }, { value: "info", label: "Info" }, { value: "warning", label: "Warnings" }]} />} />
      <div style={{ background: t.panel, border: `1px solid ${t.lineSoft}`, borderRadius: 10, overflow: "hidden" }}>
        <div style={{ display: "flex", padding: "8px 14px", borderBottom: `1px solid ${t.lineSoft}`, fontFamily: MONO, fontSize: 9, letterSpacing: 0.6, color: t.txt3 }}>
          <span style={{ width: 70 }}>SEV</span>
          <span style={{ width: 168 }}>TIMESTAMP</span>
          <span style={{ width: 200 }}>OPERATION</span>
          <span style={{ flex: 1 }}>MESSAGE</span>
        </div>
        {evs.map((e: any) => (
          <div key={e.id} style={{ display: "flex", alignItems: "center", padding: "9px 14px", borderBottom: `1px solid ${t.lineSoft}`, fontFamily: MONO, fontSize: 11.5 }}>
            <span style={{ width: 70 }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: e.sev === "warning" ? t.amber : t.green }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", background: e.sev === "warning" ? t.amber : t.green }}></span>
                {e.sev}
              </span>
            </span>
            <span style={{ width: 168, color: t.txt3 }}>{e.ts}</span>
            <span style={{ width: 200, color: t.accent, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.op}</span>
            <span style={{ flex: 1, color: t.txt2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
