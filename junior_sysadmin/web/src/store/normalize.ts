import type { Golden, Slot, Mgmt, Snapshot, LabEvent, ViewKind } from "../api/types";

export function kindMap(k: ViewKind): { power: string; seg: string } {
  if (k === "mgmt") return { power: "management", seg: "managements" };
  if (k === "golden") return { power: "golden", seg: "goldens" };
  return { power: "slot", seg: "slots" };
}
const vncOf = (raw: any): number | undefined => raw.session?.vnc_port ?? undefined;

export function normGolden(raw: any): Golden {
  return { id: raw.id, name: raw.name, os: raw.os ?? "Windows",
    state: raw.state, running: raw.running, vnc: vncOf(raw), size: raw.size ?? raw.disk_size_gb ?? 0,
    cd: raw.builder?.install_iso ?? null };
}
export function normSlot(raw: any, goldenName: string): Slot {
  return { id: raw.id, name: raw.name, host: raw.hostname, goldenId: raw.golden_id,
    golden: goldenName, role: raw.identity?.role ?? null, mac: raw.identity?.mac ?? "",
    state: raw.state, running: raw.running, vnc: vncOf(raw),
    cd: raw.launch_config?.cd ?? null };
}
export function normSnapshot(raw: any): Snapshot {
  return { id: raw.id, label: raw.label, description: raw.description ?? "",
    parent: raw.parent ?? null, protected: !!raw.protected };
}
export function normMgmt(raw: any): Mgmt {
  return { id: raw.id, name: raw.name, externalNic: raw.external_nic ?? null,
    hardware: { ram_mb: raw.hardware?.ram_mb ?? 0, cpu: raw.hardware?.cpu ?? 0 },
    cd: raw.cd ?? null, currentParent: raw.current_parent ?? null,
    running: raw.running, vnc: vncOf(raw), snapshots: (raw.snapshots ?? []).map(normSnapshot) };
}
export function normEvent(raw: any): LabEvent {
  return { id: raw.id ?? raw.correlation_id ?? `${raw.timestamp}:${raw.operation}`,
    sev: raw.severity === "warning" ? "warning" : "info",
    ts: raw.timestamp, op: raw.operation, msg: raw.message };
}
