import { Fragment, useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { IconBtn, StatusBadge, Tag, Spinner, statusMeta } from "../ui/components";
import { SvgIcon } from "../ui/icons";
import { Screenshot } from "./common";
import { ConfirmDialog } from "../ui/ConfirmDialog";

export function uidOf(vm: any): string { return `${vm.kind}:${vm.id}`; }

export function startVm(L: LabStore, vm: any): void {
  if (vm.kind === "golden") L.goldenStartBuilder(vm.id);
  else if (vm.kind === "slot") L.slotStart(vm.id);
  else L.mvmStart(vm.id);
}

export function VmCard({ vm, L, t }: { vm: any; L: LabStore; t: Tokens }) {
  const uid = uidOf(vm);
  const m = statusMeta(vm, vm.kind, t);
  const selected = L.selected.includes(uid);
  const inspected = L.inspectUid === uid;
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  return (
    <div onClick={() => L.setInspect(uid)} style={{ background: t.panel, border: `1px solid ${inspected ? t.accent : t.lineSoft}`, borderRadius: 8, overflow: "hidden", display: "flex", flexDirection: "column", boxShadow: t.shadow, cursor: "pointer",
      outline: selected ? `1.5px solid ${t.accent}` : "none", outlineOffset: -1 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 10px" }}>
        <span onClick={(e) => { e.stopPropagation(); L.toggleSelect(uid); }} style={{ width: 15, height: 15, borderRadius: 4, border: `1.5px solid ${selected ? t.accent : t.line}`, background: selected ? t.accent : "transparent", display: "grid", placeItems: "center", flex: "0 0 auto" }}>
          {selected && <SvgIcon name="check" size={10} color="#fff" sw={2.2} />}
        </span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ fontFamily: MONO, fontSize: 12.5, fontWeight: 600, color: t.txt, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{vm.name}</div>
        </div>
        <Tag t={t}>{vm.kind}</Tag>
      </div>
      <div onClick={(e) => { e.stopPropagation(); if (vm.running) L.openConsole(uid); }} style={{ position: "relative", aspectRatio: "4 / 3", background: "#000", margin: "0 10px", borderRadius: 5, overflow: "hidden", border: `1px solid ${t.lineSoft}`, cursor: vm.running ? "pointer" : "default" }}>
        <Screenshot slug={L.activeSlug} kind={vm.kind} id={vm.id} running={vm.running} t={t} dim={!!vm.transition} />
        {vm.transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}><Spinner c={t.amber} size={18} /></div>}
        {vm.running && !vm.transition && <div style={{ position: "absolute", right: 6, top: 6, width: 7, height: 7, borderRadius: "50%", background: t.green, boxShadow: "0 0 0 2px rgba(0,0,0,.4)" }}></div>}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "8px 10px 9px" }}>
        <StatusBadge m={m} t={t} />
        <span style={{ fontFamily: MONO, fontSize: 9.5, color: t.txt3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>{vm.running && vm.vnc ? `:${vm.vnc}` : cardMeta(vm)}</span>
        <div style={{ display: "flex", gap: 4 }} onClick={(e) => e.stopPropagation()}>
          {vm.running ? (
            <Fragment>
              <IconBtn t={t} icon="term" title="Console" onClick={() => L.openConsole(uid)} />
              <IconBtn t={t} icon="reboot" title="Reboot" onClick={() => L.power("reboot", uid)} />
              <IconBtn t={t} icon="power" color={t.red} title="Force off" onClick={() => setConfirm({ title: `Force off ${vm.name}?`, run: () => L.power("off", uid) })} />
            </Fragment>
          ) : (
            (vm.kind === "slot" && vm.state === "empty")
              ? <IconBtn t={t} icon="plus" color={t.accent} title="Deploy" onClick={() => L.slotDeploy(vm.id)} />
              : <IconBtn t={t} icon="play" color={t.green} title="Start" onClick={() => startVm(L, vm)} />
          )}
        </div>
      </div>
    </div>
  );
}

// Re-export cardMeta for Inspector
export function cardMeta(vm: any): string {
  if (vm.kind === "slot") return vm.mac || "";
  if (vm.kind === "mgmt") return vm.externalNic ? "user / NAT" : "isolated";
  return vm.os || "";
}
