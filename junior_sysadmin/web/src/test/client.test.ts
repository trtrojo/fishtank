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
