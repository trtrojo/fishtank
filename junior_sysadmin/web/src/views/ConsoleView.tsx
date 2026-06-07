import { useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn, StatusBadge, statusMeta } from "../ui/components";
import { VncConsole } from "../console/VncConsole";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import type { ViewKind } from "../api/types";

export function ConsoleView({ L, t }: { L: LabStore; t: Tokens }) {
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const vm = L.consoleUid ? L.findVm(L.consoleUid) : null;

  if (!vm) {
    return (
      <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 16 }}>
        <div style={{ fontFamily: MONO, fontSize: 12, color: t.txt3 }}>No active console</div>
        <Btn t={t} onClick={() => L.setView("overview")}>Back to overview</Btn>
      </div>
    );
  }

  const kind = L.consoleUid!.split(":")[0] as ViewKind;
  const m = statusMeta(vm, kind, t);
  const isRunning = vm.running;

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />
      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "0 16px", height: 48, borderBottom: `1px solid ${t.line}`, flexShrink: 0 }}>
        <span style={{ fontFamily: MONO, fontSize: 11.5, color: t.txt3 }}>{L.activeSlug} /</span>
        <span style={{ fontFamily: MONO, fontSize: 12.5, color: t.txt, fontWeight: 600 }}>{vm.name}</span>
        <StatusBadge m={m} t={t} />
        <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3, marginLeft: 4 }}>
          {kind} · {isRunning && vm.vnc ? `VNC 127.0.0.1:${vm.vnc}` : "not running"}
        </span>
        <div style={{ flex: 1 }} />
        <Btn t={t} size="sm" onClick={() => L.power("cad", L.consoleUid!)}>Ctrl+Alt+Del</Btn>
        <Btn t={t} size="sm">Win</Btn>
        <Btn t={t} size="sm">Alt+Tab</Btn>
        <div style={{ width: 1, height: 20, background: t.line, margin: "0 4px" }} />
        <Btn t={t} size="sm" variant="subtle" onClick={() => L.closeConsole()}>Close</Btn>
      </div>

      {/* Viewport */}
      <div style={{ flex: 1, background: "#000", display: "flex", alignItems: "center", justifyContent: "center", minHeight: 0, position: "relative" }}>
        {isRunning ? (
          <div style={{ width: "min(78%, 760px)", aspectRatio: "4/3", position: "relative" }}>
            {/* connected pill */}
            <div style={{ position: "absolute", top: 8, left: 8, zIndex: 10, fontFamily: MONO, fontSize: 9.5,
              color: "#6dfc9d", background: "rgba(0,0,0,.55)", padding: "3px 8px", borderRadius: 4, pointerEvents: "none" }}>
              ● connected · jpeg-over-ws · {kind}/{vm.id}
            </div>
            <VncConsole slug={L.activeSlug} consoleSeg={L.kindMap(kind).seg} id={vm.id} />
            {/* keyboard hint */}
            <div style={{ position: "absolute", bottom: 8, left: "50%", transform: "translateX(-50%)", zIndex: 10,
              fontFamily: MONO, fontSize: 9.5, color: "rgba(255,255,255,.45)", background: "rgba(0,0,0,.4)",
              padding: "3px 10px", borderRadius: 4, pointerEvents: "none", whiteSpace: "nowrap" }}>
              click to capture keyboard &amp; mouse
            </div>
          </div>
        ) : (
          <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt3 }}>(not running)</span>
        )}
      </div>

      {/* Power bar */}
      <div style={{ height: 56, borderTop: `1px solid ${t.line}`, display: "flex", alignItems: "center", gap: 8, padding: "0 16px", flexShrink: 0 }}>
        <span style={{ fontFamily: MONO, fontSize: 9.5, letterSpacing: 0.5, color: t.txt3, marginRight: 4 }}>POWER</span>
        <Btn t={t} size="sm" onClick={() => L.power("shutdown", L.consoleUid!)}>Shutdown</Btn>
        <Btn t={t} size="sm" onClick={() => L.power("reboot", L.consoleUid!)}>Reboot</Btn>
        <Btn t={t} size="sm" onClick={() => L.power("pause", L.consoleUid!)}>Pause</Btn>
        <Btn t={t} size="sm" onClick={() => L.power("resume", L.consoleUid!)}>Resume</Btn>
        <Btn t={t} size="sm" onClick={() => L.power("cad", L.consoleUid!)}>Ctrl+Alt+Del</Btn>
        <div style={{ flex: 1 }} />
        <Btn t={t} size="sm" variant="danger" onClick={() => setConfirm({ title: `Force off ${vm?.name ?? "VM"}?`, run: () => L.power("off", L.consoleUid!) })}>Force off</Btn>
      </div>
    </div>
  );
}
