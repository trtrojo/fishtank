import { afterEach, expect, test, vi } from "vitest";
import { api } from "../api/client";

function mockFetch(json: unknown = {}, ok = true, status = 200) {
  const spy = vi.fn(async () => ({
    ok, status,
    json: async () => json,
    text: async () => JSON.stringify(json),
  })) as unknown as typeof fetch;
  vi.stubGlobal("fetch", spy);
  return spy as unknown as ReturnType<typeof vi.fn>;
}
afterEach(() => vi.unstubAllGlobals());

test("projects.list GETs /api/projects", async () => {
  const f = mockFetch([{ slug: "a" }]);
  await api.projects.list();
  expect(f).toHaveBeenCalledWith("/api/projects", undefined);
});

test("goldens.create POSTs name/iso/disk", async () => {
  const f = mockFetch({ id: "g1" });
  await api.goldens.create("redteam", { name: "w10", install_iso: "/x.iso", disk_size_gb: 20 });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/redteam/goldens");
  expect(opts.method).toBe("POST");
  expect(JSON.parse(opts.body)).toEqual({ name: "w10", install_iso: "/x.iso", disk_size_gb: 20 });
});

test("non-2xx throws ApiError with status", async () => {
  mockFetch({ detail: "nope" }, false, 409);
  await expect(api.projects.list()).rejects.toMatchObject({ status: 409 });
});

test("slots.edit PATCHes hostname/role", async () => {
  const f = mockFetch({ id: "s1" });
  await api.slots.edit("rt", "s1", { hostname: "WIN-A9", role: "analyst" });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/slots/s1");
  expect(opts.method).toBe("PATCH");
  expect(JSON.parse(opts.body)).toEqual({ hostname: "WIN-A9", role: "analyst" });
});

test("power POSTs action + singular-kind vms", async () => {
  const f = mockFetch({ results: [] });
  await api.control.power("rt", "shutdown", [{ id: "m1", kind: "management" }]);
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/power");
  expect(JSON.parse(opts.body)).toEqual({ action: "shutdown", vms: [{ id: "m1", kind: "management" }] });
});

test("managements.create posts ram/cpu/external_nic", async () => {
  const f = mockFetch({ id: "m1" });
  await api.managements.create("rt", { name: "dc", disk_size_gb: 20, ram_mb: 2048, cpu: 2, external_nic: { mode: "user" } });
  const [, opts] = (f as any).mock.calls[0];
  expect(JSON.parse(opts.body)).toMatchObject({ ram_mb: 2048, cpu: 2, external_nic: { mode: "user" } });
});

test("isos.list GETs the library", async () => {
  const f = mockFetch([{ name: "a.iso", size: 10 }]);
  await api.isos.list("rt");
  expect(f).toHaveBeenCalledWith("/api/projects/rt/isos", undefined);
});

test("isos.upload POSTs raw file body with name query", async () => {
  const f = mockFetch({ name: "a.iso", size: 3 });
  const file = new File([new Uint8Array([1, 2, 3])], "a.iso");
  await api.isos.upload("rt", file);
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/isos?name=a.iso");
  expect(opts.method).toBe("POST");
  expect(opts.body).toBe(file);
});

test("isos.remove DELETEs the file", async () => {
  const f = mockFetch({}, true, 204);
  await api.isos.remove("rt", "a.iso");
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/isos/a.iso");
  expect(opts.method).toBe("DELETE");
});

test("cd.set POSTs kind/id/iso", async () => {
  const f = mockFetch({ ok: true, applied_live: true });
  await api.cd.set("rt", { kind: "management", id: "m1", iso: "isos/x.iso" });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/cd");
  expect(opts.method).toBe("POST");
  expect(JSON.parse(opts.body)).toEqual({ kind: "management", id: "m1", iso: "isos/x.iso" });
});
