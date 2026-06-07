// View-facing shapes (camelCase/flattened). The store normalizes the raw
// snake_case API responses into these. uid = `${ViewKind}:${id}`.
export type ViewKind = "golden" | "slot" | "mgmt";
export type Theme = "dark" | "light";

export interface Golden {
  id: string; name: string; os: string;
  state: "draft" | "ready"; running: boolean; vnc?: number; size: number;
  cd: string | null; transition?: string | null;
}
export interface Slot {
  id: string; name: string; host: string; goldenId: string; golden: string;
  role: string | null; mac: string;
  state: "empty" | "deployed"; running: boolean; vnc?: number;
  cd: string | null; transition?: string | null;
}
export interface Snapshot {
  id: string; label: string; description: string;
  parent: string | null; protected: boolean;
}
export interface Mgmt {
  id: string; name: string;
  externalNic: { mode: string } | null;
  hardware: { ram_mb: number; cpu: number };
  cd: string | null; currentParent: string | null;
  running: boolean; vnc?: number; snapshots: Snapshot[];
  transition?: string | null;
}
export interface LabEvent {
  id: string; sev: "info" | "warning"; ts: string; op: string; msg: string;
}
export interface Lab {
  goldens: Golden[]; slots: Slot[]; mvms: Mgmt[]; events: LabEvent[];
}
export interface PowerResult { id: string; ok: boolean; error?: string; }
