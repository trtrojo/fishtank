import { useRef, useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn } from "../ui/components";
import { ConfirmDialog } from "../ui/ConfirmDialog";

function fmtSize(n: number): string {
  if (n >= 1e9) return (n / 1e9).toFixed(1) + " GB";
  if (n >= 1e6) return (n / 1e6).toFixed(0) + " MB";
  if (n >= 1e3) return (n / 1e3).toFixed(0) + " KB";
  return n + " B";
}

export function IsosView({ L, t }: { L: LabStore; t: Tokens }) {
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const upload = (files: FileList | null) => {
    for (const f of Array.from(files ?? []))
      if (f.name.toLowerCase().endsWith(".iso")) L.uploadIso(f);
  };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, padding: 16, gap: 12 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />

      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ fontFamily: MONO, fontSize: 13, color: t.txt, fontWeight: 600 }}>ISO library</span>
        <div style={{ flex: 1 }} />
        <Btn t={t} size="sm" variant="primary" onClick={() => fileRef.current?.click()}>Upload ISO</Btn>
        <input ref={fileRef} type="file" accept=".iso" multiple style={{ display: "none" }}
          onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        style={{ flex: 1, minHeight: 0, overflow: "auto", borderRadius: 8,
          border: `1px dashed ${drag ? t.accent : t.line}`, background: drag ? t.accentSoft : t.panel }}>
        {L.isos.length === 0 ? (
          <div style={{ padding: 40, textAlign: "center", fontFamily: MONO, fontSize: 12, color: t.txt3 }}>
            No ISOs. Drop files here or use Upload.
          </div>
        ) : L.isos.map((iso) => (
          <div key={iso.name} style={{ display: "flex", alignItems: "center", gap: 10, padding: "9px 12px", borderBottom: `1px solid ${t.lineSoft}` }}>
            <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{iso.name}</span>
            <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3, width: 70, textAlign: "right" }}>{fmtSize(iso.size)}</span>
            {iso.mounted_by.map((m) => (
              <span key={m.id} title="mounted by" style={{ fontFamily: MONO, fontSize: 10, color: t.accent, background: t.accentSoft, borderRadius: 4, padding: "2px 6px" }}>
                {m.name}
              </span>
            ))}
            <Btn t={t} size="sm" variant="subtle"
              disabled={iso.mounted_by.length > 0}
              title={iso.mounted_by.length > 0 ? "Eject from all VMs first" : "Delete ISO"}
              onClick={() => setConfirm({ title: `Delete ${iso.name}?`, run: () => L.deleteIso(iso.name) })}>
              Delete
            </Btn>
          </div>
        ))}
      </div>
    </div>
  );
}
