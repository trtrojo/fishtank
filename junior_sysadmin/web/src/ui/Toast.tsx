import { SvgIcon } from "./icons";
import type { Tokens } from "./tokens";
import type { LabStore } from "../store/useLab";

export function Toast({ L, t }: { L: Pick<LabStore, "failures" | "dismissFailures">; t: Tokens }) {
  if (!L.failures.length) return null;
  return (
    <div style={{ position: "fixed", bottom: 16, right: 16, zIndex: 60, background: t.panel,
      border: `1px solid ${t.red}`, borderRadius: 8, padding: "10px 12px", maxWidth: 360, boxShadow: t.shadow }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: t.red, flex: 1 }}>
          {L.failures.length} action{L.failures.length > 1 ? "s" : ""} failed
        </span>
        <button aria-label="dismiss" onClick={L.dismissFailures} type="button"
          style={{ background: "none", border: "none", cursor: "pointer", color: t.txt3 }}>
          <SvgIcon name="x" size={12} color={t.txt3} />
        </button>
      </div>
      <ul style={{ margin: "6px 0 0", padding: 0, listStyle: "none" }}>
        {L.failures.map((f, i) => (
          <li key={i} style={{ fontFamily: "monospace", fontSize: 10.5, color: t.txt2 }}>
            {f.id ? `${f.id}: ` : ""}{f.error}
          </li>
        ))}
      </ul>
    </div>
  );
}
