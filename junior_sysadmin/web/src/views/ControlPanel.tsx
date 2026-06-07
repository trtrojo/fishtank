import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens } from "../ui/tokens";
import { Btn, Segmented } from "../ui/components";
import { SvgIcon } from "../ui/icons";
import { PageHeader } from "./common";
import { VmCard, uidOf } from "./VmCard";
import { Inspector, EmptyInspector } from "./Inspector";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import type { Mgmt } from "../api/types";

export function mgmtSub(v: Mgmt): string {
  return `${v.externalNic ? "NAT" : "isolated"} · ${v.hardware.ram_mb} MB · ${v.hardware.cpu} vCPU`;
}

// Mirrors GET /vms: sealed (ready) goldens are not VMs server-side, so only draft
// goldens (which carry a live builder) appear in the control grid.
export function allVmsOf(lab: LabStore["lab"]): any[] {
  return [
    ...lab.goldens.filter((v) => v.state === "draft").map((v) => ({ ...v, kind: "golden", sub: v.os, mkind: "golden" })),
    ...lab.slots.map((v) => ({ ...v, kind: "slot", sub: `${v.host} · ${v.golden}`, mkind: "slot" })),
    ...lab.mvms.map((v) => ({ ...v, kind: "mgmt", sub: mgmtSub(v), mkind: "mgmt" })),
  ];
}

export default function ControlPanelView({ L, t }: { L: LabStore; t: Tokens }) {
  const [filter, setFilter] = useState("all");
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const all = allVmsOf(L.lab);
  const vms = all.filter((v) => filter === "all" || v.kind === (filter === "mgmt" ? "mgmt" : filter.replace(/s$/, "")));
  const sel = L.selected;
  const inspectVm = L.inspectUid ? all.find((v) => uidOf(v) === L.inspectUid) : null;

  return (
    <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <section style={{ flex: 1, padding: "16px 18px", overflow: "auto", minWidth: 0 }}>
        <PageHeader t={t} title="Control panel" sub="Every VM across goldens, slots & management"
          right={<Segmented t={t} value={filter} onChange={setFilter} options={[{ value: "all", label: "All" }, { value: "goldens", label: "Goldens" }, { value: "slots", label: "Slots" }, { value: "mgmt", label: "Mgmt" }]} />} />

        {sel.length > 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 14, padding: "8px 12px", borderRadius: 8, background: t.accentSoft, border: `1px solid ${t.accent}`, flexWrap: "wrap" }}>
            <span style={{ width: 16, height: 16, borderRadius: 4, background: t.accent, color: "#fff", display: "grid", placeItems: "center" }}><SvgIcon name="check" size={11} color="#fff" sw={2} /></span>
            <span style={{ fontSize: 12.5, fontWeight: 600, color: t.txt }}>{sel.length} selected</span>
            <span style={{ width: 1, height: 16, background: t.line, margin: "0 4px" }}></span>
            <Btn t={t} size="sm" onClick={() => L.power("start", sel)}>Start</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("shutdown", sel)}>Shutdown</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("reboot", sel)}>Reboot</Btn>
            <Btn t={t} size="sm" onClick={() => L.power("cad", sel)}>Ctrl+Alt+Del</Btn>
            <Btn t={t} size="sm" variant="subtle" onClick={L.clearSelect}>Clear</Btn>
            <div style={{ flex: 1 }}></div>
            <Btn t={t} size="sm" variant="danger" onClick={() => setConfirm({ title: `Force off ${sel.length} VM(s)?`, run: () => L.power("off", sel) })}>Force off</Btn>
          </div>
        )}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(244px, 1fr))", gap: 12 }}>
          {vms.map((vm) => <VmCard key={uidOf(vm)} vm={vm} L={L} t={t} />)}
        </div>
      </section>

      <aside style={{ width: 326, flex: "0 0 326px", borderLeft: `1px solid ${t.lineSoft}`, background: t.rail, display: "flex", flexDirection: "column", overflow: "auto" }}>
        {inspectVm ? <Inspector vm={inspectVm} L={L} t={t} /> : <EmptyInspector t={t} />}
      </aside>
    </div>
  );
}
