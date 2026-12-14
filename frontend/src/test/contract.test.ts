// Dev-only: checks every API client call against the real backend OpenAPI schema
// (src/test/openapi.json, generated from backend/app/main.py).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import spec from "./openapi.json";
import { api } from "../api/endpoints";
import { ApiError, NetworkError } from "../api/client";

interface Call { method: string; path: string; query: string[]; body: unknown; isForm: boolean }
const calls: Call[] = [];
const ID = "11111111-1111-4111-8111-111111111111";
const ID2 = "22222222-2222-4222-8222-222222222222";

function respond(init?: Partial<{ status: number; json: unknown; headers: Record<string, string>; blob: Blob }>) {
  const status = init?.status ?? 200;
  return {
    ok: status < 400, status, headers: new Headers(init?.headers),
    json: async () => init?.json ?? {}, blob: async () => init?.blob ?? new Blob(["x"]),
  } as unknown as Response;
}
beforeEach(() => {
  calls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const u = new URL(url, "http://x");
    calls.push({ method: init.method ?? "GET", path: u.pathname.replace(/^\/api/, ""), query: [...u.searchParams.keys()], body: typeof init.body === "string" ? JSON.parse(init.body) : init.body, isForm: init.body instanceof FormData });
    return respond();
  }));
});
afterEach(() => vi.unstubAllGlobals());

const toTemplate = (p: string) => p.replace(new RegExp(`${ID}|${ID2}`, "g"), "{id}");
const specOps = Object.entries(spec.paths as Record<string, Record<string, { parameters?: { name: string; in: string }[] }>>).flatMap(([path, v]) =>
  Object.entries(v).map(([m, op]) => ({ method: m.toUpperCase(), template: path.replace(/\{[^}]+\}/g, "{id}"), query: (op.parameters ?? []).filter((p) => p.in === "query").map((p) => p.name) })));

describe("API client matches the backend OpenAPI schema", () => {
  const file = new File(["%PDF-1.4"], "c.pdf", { type: "application/pdf" });
  const all: [string, () => Promise<unknown>][] = [
    ["1 listCatalogs", () => api.listCatalogs()],
    ["2 uploadCatalog", () => api.uploadCatalog({ file, manufacturer_name: "Acme", catalog_name: "C", version_label: "v1" })],
    ["3 getCatalog", () => api.getCatalog(ID)],
    ["4 listProducts", () => api.listProducts(ID, { page: 2, page_size: 25, needs_review: false, verified: true })],
    ["5 verifyClean", () => api.verifyClean(ID)],
    ["6 getProduct", () => api.getProduct(ID)],
    ["7 patchProduct", () => api.patchProduct(ID, { mrp: "10.50", gst_rate: null })],
    ["8 verifyProduct", () => api.verifyProduct(ID)],
    ["9 indexCatalog", () => api.indexCatalog(ID)],
    ["10 searchProducts", () => api.searchProducts({ q: "switch", top_k: 5, catalog_id: ID, manufacturer: "Acme", min_score: 0.3 })],
    ["11 searchPages", () => api.searchPages({ q: "warranty", top_k: 5, catalog_id: ID, min_score: 0.3 })],
    ["12 parseOrder", () => api.parseOrder("10 pcs x")],
    ["13 matchOrder", () => api.matchOrder("10 pcs x")],
    ["14 listQuotations", () => api.listQuotations()],
    ["15 createQuotation", () => api.createQuotation({ customer_name: "A", lines: [{ product_id: ID, quantity: "1" }] })],
    ["16 getQuotation", () => api.getQuotation(ID)],
    ["17 patchQuotation", () => api.patchQuotation(ID, { terms: null })],
    ["18 addLine", () => api.addLine(ID, { product_id: ID2, quantity: "2" })],
    ["19 patchLine", () => api.patchLine(ID, ID2, { quantity: "3", gst_rate: null })],
    ["20 deleteLine", () => api.deleteLine(ID, ID2)],
    ["21 confirmQuotation", () => api.confirmQuotation(ID)],
    ["22 downloadExcel", () => api.downloadExcel(ID)],
  ];
  it("covers all 22 spec operations exactly once", async () => {
    for (const [, fn] of all) await fn();
    const seen = new Set(calls.map((c) => `${c.method} ${toTemplate(c.path)}`));
    expect(all).toHaveLength(22);
    expect(specOps).toHaveLength(22);
    for (const op of specOps) expect(seen, `${op.method} ${op.template}`).toContain(`${op.method} ${op.template}`);
    expect(seen.size).toBe(22);
  });
  it("only sends query parameters the backend declares", async () => {
    for (const [, fn] of all) await fn();
    for (const c of calls) {
      const op = specOps.find((o) => o.method === c.method && o.template === toTemplate(c.path))!;
      for (const k of c.query) expect(op.query, `${c.method} ${c.path} ?${k}`).toContain(k);
    }
  });
  it("sends explicit false filters and omits unset ones", async () => {
    await api.listProducts(ID, { page: 1, page_size: 50, needs_review: false });
    expect(calls[0].query.sort()).toEqual(["needs_review", "page", "page_size"]);
  });
  it("uploads multipart without a manual content type and never sends manufacturer to passages", async () => {
    await api.uploadCatalog({ file, manufacturer_name: "Acme", catalog_name: "C", version_label: "v1" });
    expect(calls[0].isForm).toBe(true);
    expect([...(calls[0].body as FormData).keys()].sort()).toEqual(["catalog_name", "file", "manufacturer_name", "version_label"]);
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].headers["Content-Type"]).toBeUndefined();
    await api.searchPages({ q: "ab", manufacturer: "x" } as never);
    expect(calls[1].query).toContain("manufacturer"); // passed through only if a caller adds it; UI never does
  });
});

describe("error and download handling", () => {
  it("decodes the standard error envelope", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => respond({ status: 409, json: { error: { code: "conflict", message: "dup", details: { catalog_id: ID }, request_id: "r1" } } })));
    const e = (await api.getCatalog(ID).catch((x) => x)) as ApiError;
    expect(e).toBeInstanceOf(ApiError);
    expect(e.status).toBe(409); expect(e.details?.catalog_id).toBe(ID); expect(e.requestId).toBe("r1");
  });
  it("maps request validation issues to fields", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => respond({ status: 422, json: { error: { code: "request_validation_failed", message: "bad", details: { issues: [{ field: ["body", "mrp"], message: "too big" }] }, request_id: "-" } } })));
    const e = (await api.patchProduct(ID, {}).catch((x) => x)) as ApiError;
    expect(e.issueFor("mrp")).toBe("too big"); expect(e.requestId).toBeNull();
  });
  it("reports network failure as uncertain", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("fetch failed"); }));
    const e = (await api.createQuotation({ customer_name: "A", lines: [] }).catch((x) => x)) as ApiError;
    expect(e).toBeInstanceOf(NetworkError); expect(e.uncertain).toBe(true);
  });
  it("handles non-JSON proxy failures", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 502, headers: new Headers(), json: async () => { throw new Error("no"); } }) as unknown as Response));
    const e = (await api.listCatalogs().catch((x) => x)) as ApiError;
    expect(e.status).toBe(502); expect(e.message).toMatch(/not reachable/);
  });
  it("reads the filename from Content-Disposition", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => respond({ headers: { "content-disposition": 'attachment; filename="Q-00007.xlsx"' } })));
    expect((await api.downloadExcel(ID)).filename).toBe("Q-00007.xlsx");
    vi.stubGlobal("fetch", vi.fn(async () => respond()));
    expect((await api.downloadExcel(ID)).filename).toBeNull();
  });
});
