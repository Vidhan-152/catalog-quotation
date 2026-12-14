import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { keys, retryRead } from "../../api/queries";
import type { PageHit, ProductHit } from "../../api/types";
import { Badge, Button, EmptyState, ErrorBanner, Field, PageHeader, Spinner, useToast } from "../../components/ui";
import { Inspector, useBasket, useCatalogLookup, useOpenInspector } from "../../app/context";
import { groupFolders, normalizeManufacturer } from "../../lib/manufacturer";
import { formatInr, formatScore, specsSummary } from "../../lib/format";
import { useDocumentTitle, useParamUpdater } from "../../lib/hooks";
import { clearRecentSearches, loadObject, loadPrefs, loadRecentSearches, pushRecentSearch, saveObject, savePrefs, type RecentSearch } from "../../lib/storage";
import { ProductSummary } from "../products/ProductSummary";

type Tab = "products" | "passages";
const PSORTS = ["relevance", "name", "price", "score"] as const;
const GSORTS = ["relevance", "page", "score"] as const;

export function SearchPage() {
  useDocumentTitle("Search");
  const [params, update] = useParamUpdater();
  const tab: Tab = params.get("tab") === "passages" ? "passages" : "products";
  const committed = params.get("q") ?? "";
  const [draft, setDraft] = useState(committed);
  useEffect(() => setDraft(params.get("q") ?? ""), [params]);

  // Each tab remembers its own scope and sort; explicit URL values win.
  const remembered = useMemo(() => loadObject<{ catalog: string; manufacturer: string; sort: string }>(`search.${tab}`, { catalog: null, manufacturer: null, sort: tab === "products" ? PSORTS : GSORTS }), [tab]);
  const pick = (k: "catalog" | "manufacturer" | "sort") => (params.has(k) ? params.get(k) ?? "" : remembered[k] ?? "");
  const catalogId = pick("catalog");
  const manufacturer = pick("manufacturer");
  const sort = pick("sort") || "relevance";
  const type = params.get("type") ?? "";
  const topK = params.get("top_k") ?? "";
  const minScore = params.get("min_score") ?? "";

  const lookup = useCatalogLookup();
  const catalogs = lookup.data ?? [];
  const folders = useMemo(() => groupFolders(catalogs), [catalogs]);
  const mfrKey = normalizeManufacturer(manufacturer);
  const scopedCatalogs = catalogs.filter((c) => !mfrKey || normalizeManufacturer(c.manufacturer_name) === mfrKey);
  const catalogValid = !catalogId || scopedCatalogs.some((c) => c.id === catalogId);

  const topKErr = topK && !(Number.isInteger(Number(topK)) && Number(topK) >= 1 && Number(topK) <= 20) ? "Whole number from 1 to 20." : null;
  const minErr = minScore && !(Number(minScore) >= 0 && Number(minScore) <= 1) ? "A number from 0 to 1." : null;
  const queryText = committed.trim().replace(/\s+/g, " ");
  const ready = queryText.length >= 2 && queryText.length <= 300 && !topKErr && !minErr && catalogValid;

  const common = { q: queryText, ...(topK ? { top_k: Number(topK) } : {}), ...(catalogId ? { catalog_id: catalogId } : {}), ...(minScore ? { min_score: Number(minScore) } : {}) };
  const productsQ = useQuery({
    queryKey: keys.searchProducts({ ...common, ...(manufacturer ? { manufacturer } : {}) }),
    queryFn: ({ signal }) => api.searchProducts({ ...common, ...(manufacturer ? { manufacturer } : {}) }, signal),
    enabled: ready && tab === "products", retry: retryRead, staleTime: 15_000,
  });
  const pagesQ = useQuery({
    queryKey: keys.searchPages(common),
    queryFn: ({ signal }) => api.searchPages(common, signal),
    enabled: ready && tab === "passages", retry: retryRead, staleTime: 15_000,
  });
  const active = tab === "products" ? productsQ : pagesQ;

  const prefs = useMemo(loadPrefs, []);
  const [remember, setRemember] = useState(prefs.rememberSearches);
  const [recent, setRecent] = useState<RecentSearch[]>(loadRecentSearches);
  const [selected, setSelected] = useState<ProductHit | null>(null);
  const openInspector = useOpenInspector();

  const rememberScope = (patch: Record<string, string>) => saveObject(`search.${tab}`, { catalog: catalogId, manufacturer, sort, ...patch });
  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const q = draft.trim().replace(/\s+/g, " ");
    update({ q: q || null }, { push: true });
    if (remember && q.length >= 2) { pushRecentSearch({ tab, q, catalog: catalogId || undefined, manufacturer: tab === "products" ? manufacturer || undefined : undefined }); setRecent(loadRecentSearches()); }
  };
  const switchTab = (t: Tab) => { setSelected(null); update({ tab: t === "products" ? null : t, catalog: null, manufacturer: null, sort: null, type: null }, { push: true }); };
  const replay = (r: RecentSearch) => update({ tab: r.tab === "products" ? null : r.tab, q: r.q, catalog: r.catalog ?? null, manufacturer: r.manufacturer ?? null, sort: null, type: null }, { push: true });

  const hits = useMemo(() => {
    if (tab !== "products" || !productsQ.data) return [];
    let r = productsQ.data.filter((h) => !type || h.match_type === type);
    if (sort === "name") r = [...r].sort((a, b) => a.product.full_name.localeCompare(b.product.full_name));
    else if (sort === "price") r = [...r].sort((a, b) => Number(a.product.mrp ?? Infinity) - Number(b.product.mrp ?? Infinity));
    else if (sort === "score") r = [...r].sort((a, b) => b.score - a.score);
    return r;
  }, [tab, productsQ.data, type, sort]);
  const passages = useMemo(() => {
    if (tab !== "passages" || !pagesQ.data) return [];
    const r = [...pagesQ.data];
    if (sort === "page") r.sort((a, b) => a.page_number - b.page_number);
    else if (sort === "score") r.sort((a, b) => b.score - a.score);
    return r;
  }, [tab, pagesQ.data, sort]);

  return (
    <>
      <PageHeader title="Search" subtitle="Find verified products by code or description, or look up notes in catalog pages." />
      <div className="tabs" role="tablist" aria-label="Search type">
        {(["products", "passages"] as const).map((t) => (
          <button key={t} role="tab" id={`tab-${t}`} aria-selected={tab === t} aria-controls="search-panel" tabIndex={tab === t ? 0 : -1} className={`tab${tab === t ? " active" : ""}`} onClick={() => switchTab(t)}
            onKeyDown={(e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); switchTab(t === "products" ? "passages" : "products"); setTimeout(() => document.getElementById(`tab-${t === "products" ? "passages" : "products"}`)?.focus(), 0); } }}>
            {t === "products" ? "Products" : "Catalog passages"}
          </button>))}
      </div>
      <div id="search-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="section">
        <form className="search-form" onSubmit={submit} role="search">
          <Field label={tab === "products" ? "Product code or description" : "Question or topic"} error={draft.trim().length === 1 ? "Enter at least 2 characters." : draft.length > 300 ? "Use 300 characters or fewer." : null}>
            {(p) => <input {...p} type="search" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={tab === "products" ? "e.g. 56SW120-GY or 20 A weatherproof switch" : "e.g. warranty terms or mounting notes"} />}
          </Field>
          <Button type="submit" variant="primary" disabled={draft.trim().length < 2 || draft.length > 300}>Search</Button>
        </form>
        <div className="toolbar">
          {tab === "products" ? (
            <div className="field field-inline"><label htmlFor="sm">Manufacturer</label>
              <select id="sm" value={manufacturer} onChange={(e) => { update({ manufacturer: e.target.value || null, catalog: null }); rememberScope({ manufacturer: e.target.value, catalog: "" }); }}>
                <option value="">All manufacturers</option>{folders.map((f) => <option key={f.key} value={f.name}>{f.name}</option>)}</select></div>
          ) : (
            <div className="field field-inline"><label htmlFor="sm">Narrow catalog list by manufacturer</label>
              <select id="sm" value={manufacturer} onChange={(e) => { update({ manufacturer: e.target.value || null, catalog: null }); rememberScope({ manufacturer: e.target.value, catalog: "" }); }}>
                <option value="">All manufacturers</option>{folders.map((f) => <option key={f.key} value={f.name}>{f.name}</option>)}</select></div>
          )}
          <div className="field field-inline"><label htmlFor="sc">Catalog</label>
            <select id="sc" value={catalogValid ? catalogId : ""} onChange={(e) => { update({ catalog: e.target.value || null }); rememberScope({ catalog: e.target.value }); }}>
              <option value="">All catalogs</option>{scopedCatalogs.map((c) => <option key={c.id} value={c.id}>{c.catalog_name} · {c.version_label}</option>)}</select></div>
          <div className="field field-inline"><label htmlFor="ss">Sort results</label>
            <select id="ss" value={sort} onChange={(e) => { update({ sort: e.target.value === "relevance" ? null : e.target.value }); rememberScope({ sort: e.target.value }); }}>
              {(tab === "products" ? PSORTS : GSORTS).map((s) => <option key={s} value={s}>{{ relevance: "Relevance (server order)", name: "Name", price: "Price (MRP)", score: "Score", page: "Page number" }[s]}</option>)}</select></div>
          {tab === "products" && <div className="field field-inline"><label htmlFor="st">Match type</label>
            <select id="st" value={type} onChange={(e) => update({ type: e.target.value || null })}><option value="">Exact and similar</option><option value="exact">Exact only</option><option value="semantic">Similar only</option></select></div>}
        </div>
        <details className="advanced">
          <summary>Advanced</summary>
          <div className="toolbar">
            <Field label="Max results (1–20)" error={topKErr} hint="Blank uses the server default.">{(p) => <input {...p} inputMode="numeric" value={topK} onChange={(e) => update({ top_k: e.target.value || null })} />}</Field>
            <Field label="Minimum score (0–1)" error={minErr} hint="Blank uses the server threshold.">{(p) => <input {...p} inputMode="decimal" value={minScore} onChange={(e) => update({ min_score: e.target.value || null })} />}</Field>
          </div>
        </details>
        {!catalogValid && <p className="note small">The remembered catalog does not belong to this manufacturer. Choose a catalog or “All catalogs”.</p>}

        <div className="row between wrap recent-row">
          <label className="check"><input type="checkbox" checked={remember} onChange={(e) => { setRemember(e.target.checked); savePrefs({ ...prefs, rememberSearches: e.target.checked }); if (!e.target.checked) { clearRecentSearches(); setRecent([]); } }} /> Remember searches on this device</label>
          {recent.length > 0 && remember && <button className="link-btn" onClick={() => { clearRecentSearches(); setRecent([]); }}>Clear recent searches</button>}
        </div>
        {remember && recent.length > 0 && (
          <ul className="chip-list" aria-label="Recent searches">
            {recent.map((r, i) => <li key={i}><button className="chip" onClick={() => replay(r)}>{r.q}<span className="muted small"> · {r.tab === "products" ? "products" : "passages"}</span></button></li>)}
          </ul>)}

        <div aria-live="polite" className="results" aria-busy={active.isFetching}>
          {!ready && queryText.length === 0 && <EmptyState title="Start with a search">Type a product code like <code>56SW120-GY</code>, or describe what you need.</EmptyState>}
          {ready && active.isLoading && <Spinner label="Searching…" />}
          {ready && active.isError && <ErrorBanner error={active.error} onRetry={() => active.refetch()} title="Search failed." />}
          {tab === "products" && productsQ.data && (
            productsQ.data.length === 0 ? <NoResults scoped={!!(catalogId || manufacturer)} /> :
            hits.length === 0 ? <EmptyState title="No hits of this match type">Set Match type back to “Exact and similar”.</EmptyState> :
            <ProductResults hits={hits} lookup={lookup} selected={selected} onSelect={(h) => { setSelected(h); openInspector(); }} />)}
          {tab === "passages" && pagesQ.data && (pagesQ.data.length === 0 ? <NoResults scoped={!!catalogId} passages /> : <PassageResults hits={passages} lookup={lookup} />)}
        </div>
      </div>
      {tab === "products" && selected && (
        <Inspector title="Selected result">
          <ProductSummary product={selected.product} />
          <dl className="kv mt"><div><dt>Catalog</dt><dd>{lookup.label(selected.product.catalog_id)}</dd></div><div><dt>Match</dt><dd>{selected.match_type === "exact" ? "Exact reference" : "Similar"} · score {formatScore(selected.score)}</dd></div></dl>
          <div className="row gap mt wrap"><Link className="btn btn-secondary btn-sm" to={`/products/${selected.product.id}`}>Open product</Link><AddToQuote hit={selected} lookup={lookup} /></div>
        </Inspector>)}
    </>
  );
}

function NoResults({ scoped, passages }: { scoped: boolean; passages?: boolean }) {
  return (
    <EmptyState title="No results">
      Try fewer or different words{scoped ? ", remove the catalog or manufacturer filter" : ""}, or lower the minimum score under Advanced.
      {passages ? " Passage search needs an indexed catalog." : " Only verified products are searchable, and similar matches need the catalog to be indexed. Verify products and build the index from the catalog page."}
    </EmptyState>
  );
}

type Lookup = ReturnType<typeof useCatalogLookup>;
function AddToQuote({ hit, lookup }: { hit: ProductHit; lookup: Lookup }) {
  const basket = useBasket();
  const toast = useToast();
  const inBasket = basket.lines.some((l) => l.product.id === hit.product.id);
  return (
    <Button small variant="primary" disabled={inBasket} onClick={() => { basket.add(hit.product, lookup.byId.get(hit.product.catalog_id)?.manufacturer_name ?? ""); toast("Added to the quote basket."); }}>
      {inBasket ? "In quote basket" : "Add to quote"}
    </Button>
  );
}

function ProductResults({ hits, lookup, selected, onSelect }: { hits: ProductHit[]; lookup: Lookup; selected: ProductHit | null; onSelect: (h: ProductHit) => void }) {
  return (
    <div className="table-wrap tall">
      <table className="table">
        <caption className="sr-only">Product results</caption>
        <thead><tr><th scope="col">Reference</th><th scope="col">Product</th><th scope="col" className="num">MRP</th><th scope="col">Catalog</th><th scope="col">Match</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{hits.map((h) => {
          const c = lookup.byId.get(h.product.catalog_id);
          const specs = specsSummary(h.product.specs);
          return (
            <tr key={h.product.id} className={selected?.product.id === h.product.id ? "selected" : ""}>
              <th scope="row" data-label="Reference" className="ref">{h.product.reference ?? "—"}</th>
              <td data-label="Product"><div className="cell-main">{h.product.full_name}</div>{specs && <div className="cell-sub">{specs}</div>}</td>
              <td data-label="MRP" className="num">{formatInr(h.product.mrp)}</td>
              <td data-label="Catalog" className="small">{c ? <><div>{c.manufacturer_name}</div><Link to={`/catalogs/${c.id}`}>{c.catalog_name} · {c.version_label}</Link><div className="cell-sub">Page {h.product.source_page}</div></> : "—"}</td>
              <td data-label="Match"><div className="badge-stack"><Badge tone={h.match_type === "exact" ? "green" : "blue"}>{h.match_type === "exact" ? "Exact" : "Similar"}</Badge></div><div className="cell-sub">Score {formatScore(h.score)}</div></td>
              <td className="actions"><Button small aria-pressed={selected?.product.id === h.product.id} onClick={() => onSelect(h)} aria-label={`Show details for ${h.product.reference ?? h.product.full_name}`}>Details</Button><AddToQuote hit={h} lookup={lookup} /></td>
            </tr>);
        })}</tbody>
      </table>
    </div>
  );
}

function PassageResults({ hits, lookup }: { hits: PageHit[]; lookup: Lookup }) {
  const [open, setOpen] = useState<Set<number>>(new Set());
  return (
    <ul className="passages">
      {hits.map((h, i) => {
        const c = lookup.byId.get(h.catalog_id);
        const long = h.text.length > 320;
        const expanded = open.has(i);
        return (
          <li key={`${h.catalog_id}-${h.page_number}-${i}`} className="card">
            <div className="row between wrap">
              <strong>{c ? <Link to={`/catalogs/${c.id}`}>{c.catalog_name} · {c.version_label}</Link> : "Unknown catalog"}</strong>
              <span className="muted small">Page {h.page_number} · score {formatScore(h.score)}</span>
            </div>
            <p className="passage-text">{long && !expanded ? `${h.text.slice(0, 320)}…` : h.text}</p>
            {long && <button className="link-btn" aria-expanded={expanded} onClick={() => setOpen((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; })}>{expanded ? "Show less" : "Show more"}</button>}
          </li>);
      })}
    </ul>
  );
}
