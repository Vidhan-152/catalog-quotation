import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuotations } from "../../api/queries";
import { Button, EmptyState, ErrorBanner, LinkButton, PageHeader, QuotationStatusBadge, Spinner } from "../../components/ui";
import { formatDate, localDay } from "../../lib/format";
import { useDocumentTitle, useParamUpdater } from "../../lib/hooks";
import { clearRecentIds, loadObject, loadRecentIds, saveObject } from "../../lib/storage";

const SORTS = ["date", "customer", "number"] as const;

export function QuotationsPage() {
  useDocumentTitle("Quotations");
  const q = useQuotations();
  const [params, update] = useParamUpdater();
  const remembered = useMemo(() => loadObject<{ sort: string; status: string }>("filters.quotations", { sort: SORTS, status: ["", "draft", "confirmed"] }), []);
  const pick = (k: "sort" | "status") => (params.has(k) ? params.get(k) ?? "" : remembered[k] ?? "");
  const sort = (pick("sort") || "date") as (typeof SORTS)[number];
  const status = pick("status");
  const text = (params.get("q") ?? "").trim().toLowerCase();
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const remember = (patch: Record<string, string>) => saveObject("filters.quotations", { sort, status, ...patch });
  const [recentIds, setRecentIds] = useState(loadRecentIds("quotations"));

  const rows = useMemo(() => {
    let r = (q.data ?? []).filter((x) =>
      (!status || x.status === status) &&
      (!text || `${x.number ?? ""} ${x.customer_name}`.toLowerCase().includes(text)) &&
      (!from || localDay(x.created_at) >= from) && (!to || localDay(x.created_at) <= to));
    if (sort === "customer") r = [...r].sort((a, b) => a.customer_name.localeCompare(b.customer_name));
    else if (sort === "number") r = [...r].sort((a, b) => (a.number ?? "").localeCompare(b.number ?? "", undefined, { numeric: true }));
    return r; // "date" keeps the server's newest-first order
  }, [q.data, status, text, from, to, sort]);
  const recent = recentIds.map((id) => q.data?.find((x) => x.id === id)).filter(Boolean);
  const filtered = !!(status || text || from || to);

  return (
    <>
      <PageHeader title="Quotations" subtitle="Saved drafts and confirmed quotations."
        actions={<><LinkButton to="/order" variant="primary">New from order</LinkButton><LinkButton to="/search">Find products</LinkButton></>} />
      {q.isLoading && <Spinner label="Loading quotations…" />}
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load quotations." />}
      {q.data && q.data.length === 0 && <EmptyState title="No quotations yet" action={<LinkButton to="/order" variant="primary">Start from an order</LinkButton>}>Match an order or pick products in Search, then create a draft.</EmptyState>}
      {q.data && q.data.length > 0 && (
        <>
          {recent.length > 0 && (
            <section className="recent" aria-labelledby="rq"><div className="row between"><h2 id="rq">Recently opened</h2><button className="link-btn" onClick={() => { clearRecentIds("quotations"); setRecentIds([]); }}>Clear recent</button></div>
              <ul className="chip-list">{recent.map((x) => x && <li key={x.id}><Link to={`/quotations/${x.id}`}>{x.number ?? "Draft"} <span className="muted">· {x.customer_name}</span></Link></li>)}</ul></section>)}
          <div className="toolbar">
            <div className="field field-inline grow"><label htmlFor="qf">Search number or customer</label><input id="qf" type="search" value={params.get("q") ?? ""} onChange={(e) => update({ q: e.target.value })} /></div>
            <div className="field field-inline"><label htmlFor="qs">Status</label><select id="qs" value={status} onChange={(e) => { update({ status: e.target.value }); remember({ status: e.target.value }); }}><option value="">Any</option><option value="draft">Draft</option><option value="confirmed">Confirmed</option></select></div>
            <div className="field field-inline"><label htmlFor="qfrom">Created from</label><input id="qfrom" type="date" value={from} max={to || undefined} onChange={(e) => update({ from: e.target.value })} /></div>
            <div className="field field-inline"><label htmlFor="qto">Created to</label><input id="qto" type="date" value={to} min={from || undefined} onChange={(e) => update({ to: e.target.value })} /></div>
            <div className="field field-inline"><label htmlFor="qo">Sort by</label><select id="qo" value={sort} onChange={(e) => { update({ sort: e.target.value }); remember({ sort: e.target.value }); }}><option value="date">Date (newest first)</option><option value="customer">Customer</option><option value="number">Quote number</option></select></div>
            {filtered && <Button variant="ghost" onClick={() => { update({ q: null, status: "", from: null, to: null }); remember({ status: "" }); }}>Clear filters</Button>}
          </div>
          {rows.length === 0 ? <EmptyState title="No quotations match">Adjust or clear the filters.</EmptyState> : (
            <div className="table-wrap"><table className="table">
              <caption className="sr-only">Quotation history</caption>
              <thead><tr><th scope="col">Number</th><th scope="col">Customer</th><th scope="col">Status</th><th scope="col">Created</th></tr></thead>
              <tbody>{rows.map((x) => (
                <tr key={x.id}>
                  <th scope="row"><Link to={`/quotations/${x.id}`}>{x.number ?? "Draft (no number)"}</Link></th>
                  <td data-label="Customer">{x.customer_name}</td>
                  <td data-label="Status"><QuotationStatusBadge status={x.status} /></td>
                  <td data-label="Created">{formatDate(x.created_at)}</td>
                </tr>))}</tbody>
            </table></div>)}
          <p className="muted small">{rows.length} of {q.data.length} quotations. Totals appear when you open a quotation.</p>
        </>)}
    </>
  );
}
