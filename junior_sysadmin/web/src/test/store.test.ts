import { expect, test } from "vitest";
import { normGolden, normSlot, normMgmt, normEvent, kindMap } from "../store/normalize";

test("kindMap maps view → power → console segments", () => {
  expect(kindMap("mgmt")).toEqual({ power: "management", seg: "managements" });
  expect(kindMap("golden")).toEqual({ power: "golden", seg: "goldens" });
  expect(kindMap("slot")).toEqual({ power: "slot", seg: "slots" });
});

test("normSlot flattens identity.mac/role and drops ip; vnc from session", () => {
  const raw = { id: "s1", name: "a", hostname: "WIN-A1", golden_id: "g1", state: "deployed",
    identity: { mac: "52:54:00:a0:01", role: "analyst" }, running: true,
    session: { vnc_port: 5902 } };
  const s = normSlot(raw, "win10");
  expect(s).toMatchObject({ host: "WIN-A1", mac: "52:54:00:a0:01", role: "analyst",
    golden: "win10", goldenId: "g1", vnc: 5902, running: true });
  expect("ip" in s).toBe(false);
});

test("normMgmt keeps external_nic dict, hardware, current_parent, snapshots", () => {
  const raw = { id: "m1", name: "dc", external_nic: { mode: "user" },
    hardware: { ram_mb: 2048, cpu: 2 }, cd: null, current_parent: "n2",
    snapshots: [{ id: "n2", label: "x", description: "", parent: null, protected: true }],
    running: false, session: null };
  const m = normMgmt(raw);
  expect(m).toMatchObject({ externalNic: { mode: "user" }, currentParent: "n2",
    hardware: { ram_mb: 2048, cpu: 2 } });
  expect(m.snapshots[0]).toMatchObject({ protected: true });
});

test("normGolden maps size and os defaults", () => {
  const g = normGolden({ id: "g1", name: "win10", os: "Windows", state: "ready",
    running: false, session: null, disk_size_gb: 40 });
  expect(g).toMatchObject({ id: "g1", os: "Windows", size: 40, running: false });
});

test("normEvent maps severity/timestamp/operation/message fields", () => {
  const e = normEvent({ id: "evt_1", severity: "info", timestamp: "2026-01-01T00:00:00Z",
    operation: "project.create", message: "Created project x" });
  expect(e).toMatchObject({ id: "evt_1", sev: "info", ts: "2026-01-01T00:00:00Z",
    op: "project.create", msg: "Created project x" });
});
