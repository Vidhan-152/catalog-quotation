import { useMemo, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import { useCreateQuotation } from "../../api/queries";
import type { Candidate, ItemMatch, MatchStatus, ParsedOrder, ParsedOrderItem, Product } from "../../api/types";
import { Badge, Banner, Button, Dialog, EmptyState, ErrorBanner, Field, PageHeader } from "../../components/ui";
import { useOrderSession, type RowState } from "../../app/context";
import { formatInr, formatQty, formatScore, specsSummary } from "../../lib/format";
import { useDocumentTitle } from "../../lib/hooks";
import { CustomerFields, buildCreatePayload, lineErrors, lineValid, useCustomerForm } from "../quotations/shared";
import { ProductPicker } from "../search/ProductPicker";

const EXAMPLE = "10 pcs 56SW120-GY and 4 IP66 switches, 20 A";
const STATUS: Record<MatchStatus, { label: string; tone: "green" | "blue" | "amber" | "red" | "gray"; help: string }> = {
  exact: { label: "Exact match", tone: "green", help: "The product code matched one verified product." },
  single: { label: "Single match", tone: "green", help: "Every stated requirement matches exactly one product." },
  choose: { label: "Choose a product", tone: "blue", help: "Several products fit. Pick the right one." },
  partial: { label: "Partial match", tone: "amber", help: "No product meets every requirement. Check the unmet items before choosing." },
  none: { label: "No match", tone: "red", help: "No verified product was found for this item." },
};

function initialRows(items: ItemMatch[]): RowState[] {
  return items.map((m) => {
    const preselect = (m.status === "exact" || m.status === "single") && m.selected_product_id && m.candidates.some((c) => c.product.id === m.selected_product_id) ? m.selected_product_id : "pending";
    const prod = m.candidates.find((c) => c.product.id === preselect)?.product;
    return { choice: preselect, quantity: m.item.quantity != null ? String(m.item.quantity) : "", unit: m.item.unit ?? prod?.unit ?? "" };
  });
}

export function OrderPage() {
  useDocumentTitle("Order to Quote");
  const [s, patch] = useOrderSession();
  const textRef = useRef<HTMLTextAreaElement>(null);
  const [picking, setPicking] = useState<number | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const trimmed = s.text.trim();
  const textErr = trimmed.length < 3 ? "Enter at least 3 characters." : s.text.length > 2000 ? "Use 2,000 characters or fewer." : null;

  const parse = useMutation({ mutationFn: (text: string) => api.parseOrder(text).then((data) => ({ text, data })), retry: false, onSuccess: (r) => patch({ parsed: r }) });
  const match = useMutation({
    mutationFn: (text: string) => api.matchOrder(text).then((data) => ({ text, data })), retry: false,
    onSuccess: (r) => patch({ matched: r, rows: initialRows(r.data.items) }),
  });
  const parsedStale = !!s.parsed && s.parsed.text !== s.text;
  const matchedStale = !!s.matched && s.matched.text !== s.text;
  const setRow = (i: number, p: Partial<RowState>) => patch({ rows: s.rows.map((r, j) => (j === i ? { ...r, ...p } : r)) });

  const items = s.matched?.data.items ?? [];
  const selected = items.flatMap((m, i) => {
    const r = s.rows[i];
    if (!r || r.choice === "pending" || r.choice === "exclude") return [];
    const product = r.manual?.product.id === r.choice ? r.manual.product : m.candidates.find((c) => c.product.id === r.choice)?.product;
    return product ? [{ i, row: r, product, manufacturer: r.manual?.product.id === r.choice ? r.manual.manufacturer : m.candidates.find((c) => c.product.id === r.choice)?.manufacturer ?? "" }] : [];
  });
  const pending = items.filter((_, i) => s.rows[i]?.choice === "pending").length;
  const invalidLines = selected.filter((x) => !lineValid(x.row)).length;
  const canCreate = !!s.matched && !matchedStale && selected.length > 0 && pending === 0 && invalidLines === 0;

  return (
    <>
      <PageHeader title="Order to Quote" subtitle="Describe an order in plain language, check what was understood, match verified products, then create a draft quotation." />
      <section className="card stack" aria-labelledby="order-in">
        <h2 id="order-in" className="h3">Order text</h2>
        <Field label="Plain-language order" error={s.text.length > 0 ? textErr : null} hint={`${s.text.length}/2000 characters. Example: “${EXAMPLE}”`}>
          {(p) => <textarea {...p} ref={textRef} rows={5} value={s.text} onChange={(e) => patch({ text: e.target.value })} />}
        </Field>
        <div className="row gap wrap">
          <Button onClick={() => parse.mutate(s.text)} busy={parse.isPending} disabled={!!textErr || match.isPending}>Preview parsed items</Button>
          <Button variant="primary" onClick={() => match.mutate(s.text)} busy={match.isPending} disabled={!!textErr || parse.isPending}>Find matching products</Button>
          <Button variant="ghost" onClick={() => patch({ text: EXAMPLE })} disabled={parse.isPending || match.isPending}>Use example</Button>
        </div>
        <p className="muted small">Understanding the order uses a local language model (Ollama). If it is unavailable you can still build a quotation from <Link to="/search">Search</Link>.</p>
        <ErrorBanner error={parse.error} title="Could not preview the order." onRetry={() => parse.mutate(s.text)} />
        <ErrorBanner error={match.error} title="Could not match the order." onRetry={() => match.mutate(s.text)} />
      </section>

      {s.parsed && (
        <section className="section" aria-labelledby="parsed-h">
          <h2 id="parsed-h">Parsed items</h2>
          {parsedStale && <Banner tone="warn">The order text changed after this preview. Preview again to refresh it.</Banner>}
          <ParsedView data={s.parsed.data} />
        </section>)}

      {s.matched && (
        <section className="section" aria-labelledby="match-h">
          <div className="row between wrap"><h2 id="match-h">Matches</h2>
            <span className="muted small" aria-live="polite">{selected.length} to quote · {pending} unresolved · {items.length - selected.length - pending} left out</span></div>
          {matchedStale && <Banner tone="warn">The order text changed after these matches were found. Find matching products again before creating a quotation.</Banner>}
          <Messages questions={s.matched.data.questions} warnings={s.matched.data.warnings} />
          {items.length === 0 && <EmptyState title="No items were found in the order">Rewrite the order with one product per line, then try again.</EmptyState>}
          <ul className="match-list">
            {items.map((m, i) => s.rows[i] && (
              <MatchRow key={i} index={i} match={m} row={s.rows[i]} stale={matchedStale}
                onChange={(p) => setRow(i, p)} onPick={() => setPicking(i)}
                onRevise={() => { textRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); textRef.current?.focus(); }} />))}
          </ul>
          <div className="card row between wrap sticky-bar">
            <div className="small" aria-live="polite">
              {pending > 0 ? <strong>{pending} {pending === 1 ? "item needs" : "items need"} a product or must be left out.</strong>
                : selected.length === 0 ? "Choose at least one product to quote."
                : invalidLines > 0 ? `${invalidLines} ${invalidLines === 1 ? "line has" : "lines have"} a quantity or unit to fix.`
                : `${selected.length} ${selected.length === 1 ? "line" : "lines"} ready.`}
            </div>
            <Button variant="primary" disabled={!canCreate} onClick={() => setCreateOpen(true)}>Create draft quotation</Button>
          </div>
        </section>)}

      <ProductPicker open={picking !== null} onClose={() => setPicking(null)} initialQuery={picking !== null ? items[picking]?.item.reference ?? items[picking]?.item.description ?? "" : ""}
        title="Choose a verified product"
        onSelect={(product, manufacturer) => {
          if (picking === null) return;
          const unit = s.rows[picking].unit || product.unit || "";
          setRow(picking, { choice: product.id, manual: { product, manufacturer }, unit });
          setPicking(null);
        }} />
      <CreateDialog open={createOpen} onClose={() => setCreateOpen(false)} lines={selected.map((x) => ({ productId: x.product.id, quantity: x.row.quantity, unit: x.row.unit, label: `${x.product.reference ?? ""} ${x.product.full_name}` }))} />
    </>
  );
}

function Messages({ questions, warnings }: { questions: string[]; warnings: string[] }) {
  if (!questions.length && !warnings.length) return null;
  return (
    <div className="stack">
      {warnings.length > 0 && <div className="banner banner-warn" role="status"><div className="banner-body"><strong>Warnings</strong><ul className="banner-list">{warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></div></div>}
      {questions.length > 0 && <div className="banner banner-info"><div className="banner-body"><strong>Questions to resolve</strong><ul className="banner-list">{questions.map((w, i) => <li key={i}>{w}</li>)}</ul></div></div>}
    </div>
  );
}

function ItemFacts({ item }: { item: ParsedOrderItem }) {
  const specs = Object.entries(item.specs ?? {});
  return (
    <div className="item-facts">
      <strong>{item.description}</strong>
      <div className="muted small">
        {item.quantity != null ? `Qty ${formatQty(String(item.quantity))}` : "Quantity not stated"}{item.unit ? ` ${item.unit}` : ""}
        {item.reference ? ` · Code ${item.reference}` : ""}{item.manufacturer ? ` · ${item.manufacturer}` : ""}
      </div>
      {specs.length > 0 && <div className="small">Requirements: {specs.map(([k, v]) => `${k}: ${v}`).join("; ")}</div>}
      {item.issues.length > 0 && <ul className="issues">{item.issues.map((x, i) => <li key={i}>{x}</li>)}</ul>}
    </div>
  );
}

function ParsedView({ data }: { data: ParsedOrder }) {
  return (
    <div className="stack">
      <Messages questions={data.questions} warnings={data.warnings} />
      {data.items.length === 0 ? <EmptyState title="Nothing was understood">Try listing one product per line with a quantity.</EmptyState> : (
        <ul className="match-list">{data.items.map((it, i) => <li key={i} className="card"><ItemFacts item={it} /></li>)}</ul>)}
    </div>
  );
}

function CandidateView({ c, manual }: { c: { product: Product; manufacturer: string; score?: number; match_type?: string; reasons?: string[]; mismatches?: string[] }; manual?: boolean }) {
  const p = c.product;
  return (
    <div className="cand">
      <div><strong>{p.reference ?? "—"}</strong> · {p.full_name} {manual && <Badge tone="blue">Chosen manually</Badge>}</div>
      <div className="muted small">{specsSummary(p.specs, 5)}</div>
      <div className="muted small">{c.manufacturer} · page {p.source_page} · {formatInr(p.mrp)}{c.match_type ? ` · ${c.match_type === "exact" ? "exact" : "similar"} ${formatScore(c.score ?? 0)}` : ""}</div>
      {c.reasons && c.reasons.length > 0 && <ul className="reasons">{c.reasons.map((r, i) => <li key={i}>✓ {r}</li>)}</ul>}
      {c.mismatches && c.mismatches.length > 0 && <ul className="mismatches">{c.mismatches.map((r, i) => <li key={i}>✗ {r}</li>)}</ul>}
    </div>
  );
}

function MatchRow({ index, match: m, row, stale, onChange, onPick, onRevise }: { index: number; match: ItemMatch; row: RowState; stale: boolean; onChange: (p: Partial<RowState>) => void; onPick: () => void; onRevise: () => void }) {
  const st = STATUS[m.status];
  const excluded = row.choice === "exclude";
  const e = lineErrors(row);
  const showLine = row.choice !== "pending" && !excluded;
  const group = `item-${index}`;
  const initialChoice = (m.status === "exact" || m.status === "single") && m.selected_product_id ? m.selected_product_id : "pending";
  return (
    <li className={`card match-row${excluded ? " excluded" : ""}`}>
      <div className="row between wrap"><ItemFacts item={m.item} /><div className="stack end"><Badge tone={st.tone}>{st.label}</Badge><span className="muted small">{st.help}</span></div></div>
      {!excluded && (
        <fieldset className="cands" disabled={stale}>
          <legend className="sr-only">Products for item {index + 1}</legend>
          {row.manual && !m.candidates.some((c) => c.product.id === row.manual!.product.id) && (
            <label className={`cand-opt${row.choice === row.manual.product.id ? " on" : ""}`}><input type="radio" name={group} checked={row.choice === row.manual.product.id} onChange={() => onChange({ choice: row.manual!.product.id })} /><CandidateView c={{ product: row.manual.product, manufacturer: row.manual.manufacturer }} manual /></label>)}
          {m.candidates.map((c: Candidate) => (
            <label key={c.product.id} className={`cand-opt${row.choice === c.product.id ? " on" : ""}`}>
              <input type="radio" name={group} checked={row.choice === c.product.id} onChange={() => onChange({ choice: c.product.id, unit: row.unit || c.product.unit || "" })} />
              <CandidateView c={c} />
            </label>))}
          {m.candidates.length === 0 && !row.manual && <p className="muted">No candidates were found.</p>}
        </fieldset>)}
      {excluded && <p className="muted">This item is left out of the quotation.</p>}
      <div className="row gap wrap">
        {!excluded && <Button small onClick={onPick} disabled={stale}>{m.status === "none" || m.candidates.length === 0 ? "Search verified products" : "Pick a different product"}</Button>}
        {m.status === "none" && !excluded && <Button small variant="ghost" onClick={onRevise}>Revise the order</Button>}
        {excluded
          ? <Button small onClick={() => onChange({ choice: row.manual ? row.manual.product.id : initialChoice })}>Include this item again</Button>
          : <Button small variant="ghost" onClick={() => onChange({ choice: "exclude" })}>Leave out this item</Button>}
        {row.choice === "pending" && <span className="note small">Choose a product or leave this item out.</span>}
      </div>
      {showLine && (
        <div className="line-inputs">
          <Field label="Quantity" required error={e.quantity ?? undefined} hint={m.item.quantity == null ? "Not stated in the order. Enter a quantity." : undefined}>{(p) => <input {...p} inputMode="decimal" value={row.quantity} onChange={(x) => onChange({ quantity: x.target.value })} disabled={stale} />}</Field>
          <Field label="Unit" error={e.unit ?? undefined}>{(p) => <input {...p} value={row.unit} onChange={(x) => onChange({ unit: x.target.value })} disabled={stale} />}</Field>
        </div>)}
    </li>
  );
}

function CreateDialog({ open, onClose, lines }: { open: boolean; onClose: () => void; lines: { productId: string; quantity: string; unit: string; label: string }[] }) {
  const nav = useNavigate();
  const form = useCustomerForm();
  const create = useCreateQuotation();
  const uncertain = create.error instanceof ApiError && create.error.uncertain;
  const submit = (ev: React.FormEvent) => {
    ev.preventDefault(); form.setShow(true);
    if (!form.valid) return;
    create.mutate(buildCreatePayload(form.customer, lines), { onSuccess: (q) => { onClose(); nav(`/quotations/${q.id}`); } });
  };
  const summary = useMemo(() => lines, [lines]);
  return (
    <Dialog open={open} onClose={() => !create.isPending && onClose()} title="Create draft quotation"
      footer={<><Button onClick={onClose} disabled={create.isPending}>Back to matches</Button><Button variant="primary" type="submit" form="order-create" busy={create.isPending}>Create draft</Button></>}>
      <form id="order-create" onSubmit={submit} noValidate className="stack">
        <p className="muted">{summary.length} {summary.length === 1 ? "line" : "lines"}: {summary.map((l) => `${l.label.trim()} × ${formatQty(l.quantity)}`).join("; ")}</p>
        <CustomerFields value={form.customer} onChange={form.setCustomer} show={form.show} serverError={create.error} />
        <ErrorBanner error={create.error} title="Could not create the quotation.">
          {uncertain && <p className="small">The server may have created the draft before the connection failed. Check Quotations before trying again.</p>}
        </ErrorBanner>
      </form>
    </Dialog>
  );
}
