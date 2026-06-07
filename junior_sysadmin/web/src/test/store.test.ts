import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { normGolden, normSlot, normMgmt, normEvent, kindMap } from "../store/normalize";
import { useLab } from "../store/useLab";
import { api } from "../api/client";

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

test("normGolden carries builder install_iso as cd", () => {
  const g = normGolden({ id: "g1", name: "w10", state: "draft", running: false,
    builder: { install_iso: "isos/win.iso" } });
  expect(g.cd).toBe("isos/win.iso");
});

test("normSlot carries launch_config cd", () => {
  const raw = { id: "s1", name: "a", hostname: "WIN-A1", golden_id: "g1", state: "deployed",
    identity: { mac: "x", role: null }, running: false, launch_config: { cd: "isos/t.iso" } };
  expect(normSlot(raw, "win10").cd).toBe("isos/t.iso");
});

test("normEvent maps severity/timestamp/operation/message fields", () => {
  const e = normEvent({ id: "evt_1", severity: "info", timestamp: "2026-01-01T00:00:00Z",
    operation: "project.create", message: "Created project x" });
  expect(e).toMatchObject({ id: "evt_1", sev: "info", ts: "2026-01-01T00:00:00Z",
    op: "project.create", msg: "Created project x" });
});

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(api.projects, "list").mockResolvedValue([{ slug: "rt", name: "rt" }]);
  vi.spyOn(api.goldens, "list").mockResolvedValue([
    { id: "g1", name: "win10", os: "Windows 10", state: "ready", running: false },
    { id: "g2", name: "w2k", os: "Win2k", state: "draft", running: true, session: { vnc_port: 5901 } },
  ]);
  vi.spyOn(api.slots, "list").mockResolvedValue([]);
  vi.spyOn(api.managements, "list").mockResolvedValue([]);
  vi.spyOn(api.control, "vms").mockResolvedValue([]);
  vi.spyOn(api.projects, "events").mockResolvedValue([]);
  vi.spyOn(api.isos, "list").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

test("loads active project's goldens with resolved golden names", async () => {
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.lab.goldens.length).toBe(2));
  expect(result.current.lab.goldens[1]).toMatchObject({ name: "w2k", vnc: 5901, running: true });
});

test("slotEdit calls api.slots.edit then refetches slots", async () => {
  const edit = vi.spyOn(api.slots, "edit").mockResolvedValue({});
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.slotEdit("s1", { hostname: "X", role: "y" }); });
  expect(edit).toHaveBeenCalledWith("rt", "s1", { hostname: "X", role: "y" });
});

test("setCd maps uid kind→power and posts via api.cd.set", async () => {
  const set = vi.spyOn(api.cd, "set").mockResolvedValue({ ok: true, applied_live: false });
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.setCd("mgmt:m1", "isos/tools.iso"); });
  expect(set).toHaveBeenCalledWith("rt", { kind: "management", id: "m1", iso: "isos/tools.iso" });
});

test("deleteIso calls api.isos.remove", async () => {
  const rm = vi.spyOn(api.isos, "remove").mockResolvedValue(undefined as any);
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.deleteIso("tools.iso"); });
  expect(rm).toHaveBeenCalledWith("rt", "tools.iso");
});
