import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn, StatusBadge, Spinner, statusMeta } from "../ui/components";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { SvgIcon } from "../ui/icons";
import { Screenshot } from "./common";
import { uidOf, startVm } from "./VmCard";

export function EmptyInspector({ t }: { t: Tokens }) {
  return (
    <div style={{ flex: 1, display: "grid", placeItems: "center", padding: 24, textAlign: "center" }}>
      <div>
        <div style={{ width: 40, height: 40, borderRadius: 10, border: `1px solid ${t.line}`, display: "grid", placeItems: "center", margin: "0 auto 12px" }}><SvgIcon name="search" size={18} color={t.txt3} /></div>
        <div style={{ fontSize: 12.5, color: t.txt2, fontWeight: 500 }}>No VM selected</div>
        <div style={{ fontSize: 11, color: t.txt3, marginTop: 4, maxWidth: 200 }}>Click a card to inspect its identity, disk and history.</div>
      </div>
    </div>
  );
}

export function Inspector({ vm, L, t }: { vm: any; L: LabStore; t: Tokens }) {
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const m = statusMeta(vm, vm.kind, t);
  const rows: [string, string][] = vm.kind === "slot"
    ? [["hostname", vm.host], ["mac", vm.mac], ["golden", vm.golden], ["role", vm.role || "—"], ["disk", "overlay (disposable)"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]]
    : vm.kind === "golden"
      ? [["os", vm.os], ["state", vm.state], ["disk", `${vm.size} GB master`], ["sealed", vm.state === "ready" ? "yes (read-only)" : "no"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]]
      : [["external nic", vm.externalNic ? "user / NAT" : "none"], ["ram", `${vm.hardware.ram_mb} MB`], ["cpu", `${vm.hardware.cpu} vCPU`], ["cd", vm.cd ? vm.cd.split("/").pop() : "none"], ["disk", "persistent"], ["vnc", vm.running && vm.vnc ? `127.0.0.1:${vm.vnc}` : "—"]];
  const subtitle = vm.kind === "slot" ? `Slot · disposable overlay on ${vm.golden}` : vm.kind === "golden" ? `Golden · ${vm.state === "ready" ? "sealed master" : "draft builder"}` : `Management VM${vm.externalNic ? " · NAT gateway" : ""}`;
  const evs = L.lab.events.filter((e) => e.msg.toLowerCase().includes(vm.name.toLowerCase())).slice(0, 4);
  return (
    <>
      <div style={{ padding: "14px 16px 12px", borderBottom: `1px solid ${t.lineSoft}` }}>
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 8 }}>INSPECTOR</div>
        <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
          <div style={{ fontFamily: MONO, fontSize: 16, fontWeight: 600, color: t.txt, whiteSpace: "nowrap" }}>{vm.name}</div>
          <StatusBadge m={m} t={t} />
        </div>
        <div style={{ fontSize: 11, color: t.txt3, marginTop: 3 }}>{subtitle}</div>
      </div>

      <div style={{ position: "relative", aspectRatio: "4 / 3", background: "#000", margin: 16, borderRadius: 6, overflow: "hidden", border: `1px solid ${t.line}` }}>
        <Screenshot slug={L.activeSlug} kind={vm.kind} id={vm.id} running={vm.running} t={t} dim={!!vm.transition} />
        {vm.running && !vm.transition && <div style={{ position: "absolute", left: 8, bottom: 8, fontFamily: MONO, fontSize: 9, color: "#9fb4d8", background: "rgba(4,8,18,.6)", padding: "2px 6px", borderRadius: 4 }}>live · 6 fps</div>}
        {vm.transition && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", gap: 8 }}><Spinner c={t.amber} size={20} /></div>}
      </div>

      <div style={{ padding: "0 16px", display: "flex", flexDirection: "column", gap: 7 }}>
        {rows.map(([k, v]) => (
          <div key={k} style={{ display: "flex", justifyContent: "space-between", gap: 10, fontSize: 11.5, fontFamily: MONO, paddingBottom: 7, borderBottom: `1px solid ${t.lineSoft}` }}>
            <span style={{ color: t.txt3, whiteSpace: "nowrap", flex: "0 0 auto" }}>{k}</span><span style={{ color: t.txt, textAlign: "right", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{v}</span>
          </div>
        ))}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 7, padding: 16 }}>
        {vm.running
          ? <><Btn t={t} variant="primary" icon="term" size="sm" onClick={() => L.openConsole(uidOf(vm))}>Console</Btn>
              <Btn t={t} size="sm" icon="reboot" onClick={() => L.power("reboot", uidOf(vm))}>Reboot</Btn>
              <Btn t={t} size="sm" onClick={() => L.power("shutdown", uidOf(vm))}>Shutdown</Btn>
              {vm.kind === "slot" && <Btn t={t} size="sm" icon="restore" onClick={() => setConfirm({ title: `Reset ${vm.name}? The overlay disk will be discarded.`, run: () => L.slotReset(vm.id) })}>Reset</Btn>}
              <Btn t={t} size="sm" variant="danger" onClick={() => setConfirm({ title: `Force off ${vm.name}?`, run: () => L.power("off", uidOf(vm)) })}>Force off</Btn></>
          : <><Btn t={t} variant="primary" icon="play" size="sm" onClick={() => startVm(L, vm)}>Start</Btn>
              {vm.kind === "golden" && vm.state === "draft" && <Btn t={t} size="sm" icon="lock" onClick={() => L.goldenFinalize(vm.id)}>Finalize</Btn>}
              {vm.kind === "slot" && vm.state === "deployed" && <Btn t={t} size="sm" icon="restore" onClick={() => setConfirm({ title: `Reset ${vm.name}? The overlay disk will be discarded.`, run: () => L.slotReset(vm.id) })}>Reset</Btn>}</>}
      </div>

      <div style={{ flex: 1 }}></div>
      <div style={{ borderTop: `1px solid ${t.lineSoft}`, padding: "12px 16px" }}>
        <div style={{ fontSize: 9, color: t.txt3, fontFamily: MONO, letterSpacing: 0.5, marginBottom: 9 }}>HISTORY — {vm.name}</div>
        {evs.length ? evs.map((e) => (
          <div key={e.id} style={{ display: "flex", gap: 8, fontSize: 10.5, fontFamily: MONO, marginBottom: 7 }}>
            <span style={{ color: e.sev === "warning" ? t.amber : t.green, flex: "0 0 auto" }}>●</span>
            <span style={{ color: t.txt3, flex: "0 0 auto" }}>{e.ts.slice(11, 19)}</span>
            <span style={{ color: t.txt2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{e.op}</span>
          </div>
        )) : <div style={{ fontSize: 11, color: t.txt3 }}>No recent activity.</div>}
      </div>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
    </>
  );
}
