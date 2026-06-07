import { Btn } from "./components";
import type { Tokens } from "./tokens";

export function ConfirmDialog({ t, open, title, body, onConfirm, onCancel }:
  { t: Tokens; open: boolean; title: string; body?: string; onConfirm: () => void; onCancel: () => void }) {
  if (!open) return null;
  return (
    <div onClick={onCancel} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.5)",
      display: "grid", placeItems: "center", zIndex: 50 }}>
      <div onClick={(e) => e.stopPropagation()} style={{ background: t.panel, border: `1px solid ${t.line}`,
        borderRadius: 10, padding: 18, width: 360, boxShadow: t.shadow }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: t.txt, marginBottom: 6 }}>{title}</div>
        {body && <div style={{ fontSize: 11.5, color: t.txt3, marginBottom: 12 }}>{body}</div>}
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 8 }}>
          <Btn t={t} size="sm" variant="subtle" onClick={onCancel}>Cancel</Btn>
          <Btn t={t} size="sm" variant="danger" onClick={onConfirm}>Confirm</Btn>
        </div>
      </div>
    </div>
  );
}
