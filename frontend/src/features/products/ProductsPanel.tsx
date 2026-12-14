import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useProducts } from "../../api/queries";
import type { CatalogDetail } from "../../api/types";
import { Button, EmptyState, ErrorBanner, SegmentedTriState, Spinner } from "../../components/ui";
import { formatGst, formatInr } from "../../lib/format";
import { useParamUpdater } from "../../lib/hooks";
import { loadObject, loadPrefs, saveObject, savePrefs } from "../../lib/storage";
import { Inspector, useOpenInspector } from "../../app/context";
import { ProductSummary, ReviewBadge, VerifiedBadge } from "./ProductSummary";

type Tri = "" | "true" | "false";
const TRI: readonly string[] = ["", "true", "false"];
const SORTS = ["page", "reference", "name", "mrp"] as const;
const PAGE_SIZES = [25, 50, 100, 200];

export function ProductsPanel({ catalog, catalogInspector }: { catalog: CatalogDetail; catalogInspector: React.ReactNode }) {
  const [params, update] = useParamUpdater();
  const openInspector = useOpenInspector();
  const prefs = useMemo(loadPrefs, []);
  const remembered = useMemo(() => loadObject<{ nr: string; vf: string }>("filters.products", { nr: TRI, vf: TRI }), []);
  // Explicit URL options take precedence over remembered defaults.
  const nr = (params.has("nr") ? params.get("nr") : remembered.nr ?? "") as Tri;
  const vf = (params.has("vf") ? params.get("vf") : remembered.vf ?? "") as Tri;
  const ps = Number(params.get("ps")) >= 1 && Number(params.get("ps")) <= 200 ? Math.floor(Number(params.get("ps"))) : prefs.pageSize;
  const page = Math.max(1, Math.floor(Number(params.get("page"))) || 1);
  const sort = (SORTS as readonly string[]).includes(params.get("sort") ?? "") ? (params.get("sort") as (typeof SORTS)[number]) : "page";
  const desc = params.get("dir") === "desc";
  const tq = params.get("tq") ?? "";
  const sec = params.get("sec") ?? "";
  const selected = params.get("sel");

  const listParams = {
    page, page_size: ps,
    ...(nr ? { needs_review: nr === "true" } : {}),   // omit Any, keep explicit false
    ...(vf ? { verified: vf === "true" } : {}),
  };
  const q = useProducts(catalog.id, listParams);
  const full = (q.data?.length ?? 0) === ps;
  // Look-ahead: the API has no total, so peek at the next page when this one is full.
  const ahead = useProducts(catalog.id, { ...listParams, page: page + 1 }, full);
  const hasNext = full && (ahead.data?.length ?? 0) > 0;
  const filtered = !!nr || !!vf;
  const [from, to] = [(page - 1) * ps + 1, (page - 1) * ps + (q.data?.length ?? 0)];

  const rows = useMemo(() => {
    let r = q.data ?? [];
    const t = tq.trim().toLowerCase();
    if (t) r = r.filter((p) => `${p.reference ?? ""} ${p.full_name}`.toLowerCase().includes(t));
    const s = sec.trim().toLowerCase();
    if (s) r = r.filter((p) => `${p.family ?? ""} ${p.section ?? ""}`.toLowerCase().includes(s));
    if (sort !== "page") {
      const dir = desc ? -1 : 1;
      r = [...r].sort((a, b) =>
        sort === "mrp" ? ((Number(a.mrp ?? NaN) || 0) - (Number(b.mrp ?? NaN) || 0)) * dir
        : sort === "reference" ? (a.reference ?? "").localeCompare(b.reference ?? "") * dir
        : a.full_name.localeCompare(b.full_name) * dir);
    }
    return r;
  }, [q.data, tq, sec, sort, desc]);

  const setFilter = (k: "nr" | "vf", v: Tri) => {
    update({ [k]: v === "" ? null : v, page: null });
    saveObject("filters.products", { nr: k === "nr" ? v : nr, vf: k === "vf" ? v : vf });
  };
  const selectedProduct = rows.find((p) => p.id === selected) ?? (q.data ?? []).find((p) => p.id === selected);
  const [density, setDensity] = useState(prefs.density);

  return (
    <section aria-labelledby="products-h" className="section">
      <div className="row between wrap"><h2 id="products-h">Products</h2>
        <span className="muted small" aria-live="polite">{q.data ? (filtered ? `Showing ${q.data.length ? `${from}–${to}` : "none"}` : `${catalog.product_count} products in catalog · showing ${q.data.length ? `${from}–${to}` : "none"}`) : ""}</span></div>
      <div className="toolbar toolbar-stack">
       <div className="toolbar-row">
        <SegmentedTriState label="Needs review" value={nr} onChange={(v) => setFilter("nr", v)} />
        <SegmentedTriState label="Verified" value={vf} onChange={(v) => setFilter("vf", v)} />
        <div className="field field-inline"><label htmlFor="ps">Page size</label>
          <select id="ps" value={ps} onChange={(e) => { update({ ps: e.target.value, page: null }); savePrefs({ ...prefs, pageSize: Number(e.target.value), density }); }}>
            {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}</select></div>
        <div className="field field-inline"><label htmlFor="dn">Density</label>
          <select id="dn" value={density} onChange={(e) => { const d = e.target.value as "comfortable" | "compact"; setDensity(d); savePrefs({ ...prefs, density: d }); }}>
            <option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></div>
       </div>
       <div className="toolbar-row toolbar-local">
        <span className="toolbar-caption">Filter the products on this page</span>
        <div className="field field-inline grow"><label htmlFor="tq">Reference or name</label><input id="tq" type="search" value={tq} onChange={(e) => update({ tq: e.target.value })} /></div>
        <div className="field field-inline grow"><label htmlFor="sec">Family or section</label><input id="sec" type="search" value={sec} onChange={(e) => update({ sec: e.target.value })} /></div>
        <div className="field field-inline"><label htmlFor="sort">Sort this page</label>
          <select id="sort" value={sort} onChange={(e) => update({ sort: e.target.value === "page" ? null : e.target.value })}>
            <option value="page">Source page order</option><option value="reference">Reference</option><option value="name">Name</option><option value="mrp">MRP</option></select></div>
        {sort !== "page" && <Button small onClick={() => update({ dir: desc ? null : "desc" })}>{desc ? "Descending ↓" : "Ascending ↑"}</Button>}
       </div>
      </div>

      {q.isLoading && <Spinner label="Loading products…" />}
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load products." />}
      {q.data && q.data.length === 0 && (
        <EmptyState title={page > 1 ? "No products on this page" : filtered ? "No products match these filters" : catalog.status === "failed" ? "No products were extracted" : "No products yet"}
          action={page > 1 ? <Button onClick={() => update({ page: page > 2 ? String(page - 1) : null })}>Previous page</Button> : filtered ? <Button onClick={() => { update({ nr: null, vf: null, page: null }); saveObject("filters.products", { nr: "", vf: "" }); }}>Clear filters</Button> : undefined}>
          {catalog.status === "failed" ? "Processing failed, so there is nothing to review." : filtered ? "Try setting a filter to Any." : "Products appear here once extraction has finished."}
        </EmptyState>
      )}
      {q.data && q.data.length > 0 && (
        <>
          {rows.length === 0 && <p className="muted">No rows on this page match the local filters.</p>}
          <div className={`table-wrap tall density-${density}`} aria-busy={q.isFetching}>
            <table className="table">
              <caption className="sr-only">Products on page {page}</caption>
              <thead><tr><th scope="col">Reference</th><th scope="col">Product</th><th scope="col" className="num">Page</th><th scope="col" className="num">MRP</th><th scope="col" className="num">GST</th><th scope="col">Unit</th><th scope="col">Status</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {rows.map((p) => {
                  const group = [p.family, p.section].filter(Boolean).join(" / ");
                  return (
                    <tr key={p.id} className={p.id === selected ? "selected" : ""}>
                      <th scope="row" data-label="Reference" className="ref">{p.reference ?? <span className="muted">No reference</span>}</th>
                      <td data-label="Product"><div className="cell-main">{p.full_name}</div>{group && <div className="cell-sub">{group}</div>}</td>
                      <td data-label="Page" className="num">{p.source_page}</td>
                      <td data-label="MRP" className="num">{p.mrp === null ? <span className="muted">Not set</span> : formatInr(p.mrp)}</td>
                      <td data-label="GST" className="num">{p.gst_rate === null ? <span className="muted">Not set</span> : formatGst(p.gst_rate)}</td>
                      <td data-label="Unit">{p.unit ?? "—"}</td>
                      <td data-label="Status"><div className="badge-stack"><ReviewBadge p={p} /><VerifiedBadge p={p} /></div></td>
                      <td className="actions">
                        <Button small onClick={() => { update({ sel: p.id }); openInspector(); }} aria-pressed={p.id === selected} aria-label={`Preview ${p.reference ?? p.full_name}`}>Preview</Button>
                        <Link className="btn btn-primary btn-sm" to={`/products/${p.id}`} aria-label={`Review ${p.reference ?? p.full_name}`}>Review</Link>
                      </td>
                    </tr>);
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
      {(page > 1 || hasNext || (q.data && q.data.length > 0)) && (
        <nav className="pager" aria-label="Product pages">
          <Button disabled={page <= 1} onClick={() => update({ page: page > 2 ? String(page - 1) : null })}>← Previous</Button>
          <span aria-current="page">Page {page}</span>
          <Button disabled={!hasNext} onClick={() => update({ page: String(page + 1) })}>Next →</Button>
        </nav>
      )}
      <Inspector title={selectedProduct ? "Product" : "Catalog"}>
        {selectedProduct ? (
          <>
            <ProductSummary product={selectedProduct} />
            <div className="row gap mt"><Link className="btn btn-primary btn-sm" to={`/products/${selectedProduct.id}`}>Open full detail</Link>
              <Button small variant="ghost" onClick={() => update({ sel: null })}>Back to catalog info</Button></div>
          </>
        ) : catalogInspector}
      </Inspector>
    </section>
  );
}
