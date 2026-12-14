import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import { keys, useAddLine, useConfirmQuotation, useDeleteLine, usePatchLine, usePatchQuotation, useQuotation } from "../../api/queries";
import type { LinePatch, Product, Quotation, QuotationLine, QuotationPatch, SupplyType } from "../../api/types";
import { Banner, Button, Dialog, EmptyState, ErrorBanner, Field, KeyValue, LinkButton, PageHeader, QuotationStatusBadge, Spinner, useToast } from "../../components/ui";
import { Inspector } from "../../app/context";
import { formatDate, formatDateTime, formatGst, formatInr, formatQty } from "../../lib/format";
import { chargesError, discountError, gstError, gstinError, normalizeGstin, quantityError } from "../../lib/validation";
import { useDocumentTitle } from "../../lib/hooks";
import { pushRecentId } from "../../lib/storage";
import { ProductPicker } from "../search/ProductPicker";
import { SUPPLY_LABEL } from "./shared";

interface HeaderForm { name: string; address: string; gstin: string; supply: SupplyType; validUntil: string; terms: string; discount: string; charges: string; chargesGst: string }
const toHeader = (q: Quotation): HeaderForm => ({
  name: q.customer_name, address: q.customer_address ?? "", gstin: q.customer_gstin ?? "", supply: q.supply_type,
  validUntil: q.valid_until ?? "", terms: q.terms ?? "", discount: q.totals.discount_percent, charges: q.additional_charges, chargesGst: q.additional_charges_gst_rate,
});
const sameNum = (a: string, b: string) => a.trim() !== "" && b.trim() !== "" && Number(a) === Number(b);

export function TotalsCard({ q }: { q: Quotation }) {
  const t = q.totals;
  const intra = q.supply_type === "intra_state";
  return (
    <dl className="totals" aria-label="Quotation totals">
      <div><dt>Subtotal</dt><dd>{formatInr(t.subtotal)}</dd></div>
      <div><dt>Discount ({formatQty(t.discount_percent)}%)</dt><dd>−{formatInr(t.discount_amount)}</dd></div>
      <div><dt>Additional charges</dt><dd>{formatInr(t.additional_charges)}</dd></div>
      <div><dt>Taxable total</dt><dd>{formatInr(t.taxable_total)}</dd></div>
      {intra ? <><div><dt>CGST</dt><dd>{formatInr(t.cgst)}</dd></div><div><dt>SGST</dt><dd>{formatInr(t.sgst)}</dd></div></> : <div><dt>IGST</dt><dd>{formatInr(t.igst)}</dd></div>}
      <div><dt>Total before round-off</dt><dd>{formatInr(t.total_before_round_off)}</dd></div>
      <div><dt>Round-off</dt><dd>{formatInr(t.round_off)}</dd></div>
      <div className="grand"><dt>Grand total</dt><dd>{formatInr(t.grand_total)}</dd></div>
    </dl>
  );
}

export function QuotationDetailPage() {
  const { quotationId } = useParams();
  const id = quotationId ?? "";
  const q = useQuotation(quotationId);
  const qc = useQueryClient();
  const toast = useToast();
  const data = q.data;
  useDocumentTitle(data?.number ?? "Quotation");
  const patchQ = usePatchQuotation(id);
  const addLine = useAddLine(id);
  const patchLine = usePatchLine(id);
  const delLine = useDeleteLine(id);
  const confirm = useConfirmQuotation(id);

  const [form, setForm] = useState<HeaderForm | null>(null);
  const [supplyTouched, setSupplyTouched] = useState(false);
  const [formKey, setFormKey] = useState("");
  const [pickOpen, setPickOpen] = useState(false);
  const [adding, setAdding] = useState<{ product: Product } | null>(null);
  const [editing, setEditing] = useState<QuotationLine | null>(null);
  const [removing, setRemoving] = useState<QuotationLine | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [dl, setDl] = useState<{ busy: boolean; error: unknown }>({ busy: false, error: null });

  useEffect(() => { if (data) pushRecentId("quotations", data.id); }, [data?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  // Initialise the header form from the server record on load and after each saved change.
  const serverKey = data ? JSON.stringify([data.id, data.customer_name, data.customer_address, data.customer_gstin, data.supply_type, data.valid_until, data.terms, data.totals.discount_percent, data.additional_charges, data.additional_charges_gst_rate, data.status]) : "";
  useEffect(() => { if (data && serverKey !== formKey) { setForm(toHeader(data)); setSupplyTouched(false); setFormKey(serverKey); } }, [data, serverKey, formKey]);

  const changes = useMemo<QuotationPatch>(() => {
    if (!data || !form) return {};
    const c: QuotationPatch = {};
    const name = form.name.trim().replace(/\s+/g, " ");
    if (name !== data.customer_name) c.customer_name = name;
    if (form.address.trim() !== (data.customer_address ?? "")) c.customer_address = form.address.trim() || null;
    if (normalizeGstin(form.gstin) !== (data.customer_gstin ?? "")) c.customer_gstin = normalizeGstin(form.gstin) || null;
    if (supplyTouched && form.supply !== data.supply_type) c.supply_type = form.supply; // only when intentionally changed
    if (form.validUntil !== (data.valid_until ?? "")) c.valid_until = form.validUntil || null;
    if (form.terms.trim() !== (data.terms ?? "").trim()) c.terms = form.terms.trim() || null;
    if (!sameNum(form.discount, data.totals.discount_percent)) c.discount_percent = form.discount.trim();
    if (!sameNum(form.charges, data.additional_charges)) c.additional_charges = form.charges.trim();
    if (!sameNum(form.chargesGst, data.additional_charges_gst_rate)) c.additional_charges_gst_rate = form.chargesGst.trim();
    return c;
  }, [data, form, supplyTouched]);

  if (q.isLoading) return <Spinner label="Loading quotation…" />;
  if (q.isError && !data) {
    return q.error instanceof ApiError && q.error.status === 404
      ? <EmptyState title="Quotation not found" action={<LinkButton to="/quotations">Back to Quotations</LinkButton>}>It may have been removed, or the link is wrong.</EmptyState>
      : <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load quotation." />;
  }
  if (!data || !form) return null;

  const draft = data.status === "draft";
  const busy = patchQ.isPending || addLine.isPending || patchLine.isPending || delLine.isPending || confirm.isPending;
  const dirty = Object.keys(changes).length > 0;
  const hErr = {
    name: !form.name.trim() ? "Customer name is required." : form.name.trim().length > 200 ? "Use 200 characters or fewer." : null,
    address: form.address.trim().length > 500 ? "Use 500 characters or fewer." : null,
    gstin: gstinError(form.gstin),
    terms: form.terms.length > 4000 ? "Use 4,000 characters or fewer." : null,
    discount: discountError(form.discount) ?? (form.discount.trim() === "" ? "Enter 0 for no discount." : null),
    charges: chargesError(form.charges),
    chargesGst: gstError(form.chargesGst) ?? (form.chargesGst.trim() === "" ? "GST rate is required." : null),
  };
  const hInvalid = Object.values(hErr).some(Boolean);
  const serverField = (f: string) => (patchQ.error instanceof ApiError ? patchQ.error.issueFor(f) : undefined);
  const set = (p: Partial<HeaderForm>) => setForm({ ...form, ...p });
  const refreshOnConflict = (e: unknown) => { if (e instanceof ApiError && (e.status === 409 || e.status === 404)) qc.invalidateQueries({ queryKey: keys.quotation(id) }); };

  const saveHeader = (e: React.FormEvent) => {
    e.preventDefault();
    if (!dirty || hInvalid || busy) return;
    patchQ.mutate(changes, { onSuccess: () => toast("Quotation details saved."), onError: refreshOnConflict });
  };
  const download = async () => {
    setDl({ busy: true, error: null });
    try {
      const { blob, filename } = await api.downloadExcel(id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename ?? `${data.number ?? "quotation"}.xlsx`;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setDl({ busy: false, error: null });
    } catch (e) { setDl({ busy: false, error: e }); }
  };
  const gstMissing = data.lines.filter((l) => l.gst_rate === null).map((l) => l.line_no);

  const totals = <TotalsCard q={data} />;
  return (
    <>
      <PageHeader
        crumbs={[{ label: "Quotations", to: "/quotations" }, { label: data.number ?? "Draft" }]}
        title={<>{data.number ?? "Draft quotation"} <QuotationStatusBadge status={data.status} /></>}
        subtitle={`${data.customer_name} · created ${formatDate(data.created_at)}${data.confirmed_at ? ` · confirmed ${formatDateTime(data.confirmed_at)}` : ""}`}
        actions={<>
          <Button onClick={download} busy={dl.busy}>Download Excel</Button>
          {draft && <Button variant="primary" onClick={() => { confirm.reset(); setConfirmOpen(true); }} disabled={busy}>Confirm quotation</Button>}
        </>}
      />
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Showing the last loaded data." />}
      {draft ? <p className="muted small">The Excel for a draft is marked DRAFT. Confirm the quotation to issue a final copy.</p> : <Banner tone="success">This quotation is confirmed and read-only. You can still download the Excel file.</Banner>}
      <ErrorBanner error={dl.error} title="Download failed." onRetry={download} />
      {data.warnings.length > 0 && <div className="banner banner-warn" role="alert"><div className="banner-body"><strong>Warnings</strong><ul className="banner-list">{data.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></div></div>}

      <section className="section" aria-labelledby="lines-h">
        <div className="row between wrap"><h2 id="lines-h">Lines ({data.lines.length})</h2>{draft && <Button variant="primary" onClick={() => setPickOpen(true)} disabled={busy}>Add product</Button>}</div>
        <ErrorBanner error={delLine.error ?? addLine.error ?? patchLine.error} title="Could not change the lines." />
        <div className="table-wrap"><table className="table lines-table">
          <caption className="sr-only">Quotation lines</caption>
          <thead><tr><th scope="col" className="num">#</th><th scope="col">Item</th><th scope="col">Source</th><th scope="col">Unit</th><th scope="col" className="num">Qty</th><th scope="col" className="num">Unit price</th><th scope="col" className="num">GST</th><th scope="col" className="num">Taxable</th>
            {data.supply_type === "intra_state" ? <><th scope="col" className="num">CGST</th><th scope="col" className="num">SGST</th></> : <th scope="col" className="num">IGST</th>}
            <th scope="col" className="num">Line total</th>{draft && <th scope="col"><span className="sr-only">Actions</span></th>}</tr></thead>
          <tbody>{data.lines.map((l) => (
            <tr key={l.id}>
              <td className="num" data-label="#">{l.line_no}</td>
              <th scope="row" data-label="Item"><strong>{l.reference}</strong><div className="muted small">{l.description}</div><div className="muted small">{l.manufacturer}</div></th>
              <td data-label="Source" className="small">{l.source}<div className="muted">Page {l.source_page}</div></td>
              <td data-label="Unit">{l.unit ?? "—"}</td>
              <td className="num" data-label="Qty">{formatQty(l.quantity)}</td>
              <td className="num" data-label="Unit price">{formatInr(l.unit_price)}</td>
              <td className="num" data-label="GST">{l.gst_rate === null ? <span className="missing">Not set</span> : formatGst(l.gst_rate)}</td>
              <td className="num" data-label="Taxable">{formatInr(l.taxable)}</td>
              {data.supply_type === "intra_state" ? <><td className="num" data-label="CGST">{formatInr(l.cgst)}</td><td className="num" data-label="SGST">{formatInr(l.sgst)}</td></> : <td className="num" data-label="IGST">{formatInr(l.igst)}</td>}
              <td className="num" data-label="Line total">{formatInr(l.total)}</td>
              {draft && <td className="actions"><Button small disabled={busy} onClick={() => { patchLine.reset(); setEditing(l); }} aria-label={`Edit line ${l.line_no}`}>Edit</Button><Button small variant="ghost" disabled={busy || data.lines.length <= 1} title={data.lines.length <= 1 ? "A quotation needs at least one line" : undefined} onClick={() => { delLine.reset(); setRemoving(l); }} aria-label={`Remove line ${l.line_no}`}>Remove</Button></td>}
            </tr>))}</tbody>
        </table></div>
        {draft && data.lines.length <= 1 && <p className="muted small">A quotation must keep at least one line, so the last line cannot be removed. Add another product first to replace it.</p>}
        <div className="only-narrow card"><h3 className="h3">Totals</h3>{totals}</div>
      </section>

      <section className="section" aria-labelledby="cust-h">
        <h2 id="cust-h">Customer and terms</h2>
        <form className="card form-grid two-col" onSubmit={saveHeader} noValidate>
          <fieldset disabled={!draft || busy} className="contents span-2 form-grid two-col">
            <Field label="Customer name" required error={hErr.name ?? serverField("customer_name")}>{(p) => <input {...p} value={form.name} onChange={(e) => set({ name: e.target.value })} />}</Field>
            <Field label="Customer GSTIN" error={hErr.gstin ?? serverField("customer_gstin")} hint="Changing the GSTIN may change the supply type; the server decides.">{(p) => <input {...p} value={form.gstin} spellCheck={false} onChange={(e) => set({ gstin: e.target.value.toUpperCase() })} />}</Field>
            <Field label="Customer address" error={hErr.address ?? serverField("customer_address")}>{(p) => <textarea {...p} rows={2} value={form.address} onChange={(e) => set({ address: e.target.value })} />}</Field>
            <Field label="Supply type" hint={`Currently ${SUPPLY_LABEL[data.supply_type]}.`}>{(p) => <select {...p} value={form.supply} onChange={(e) => { set({ supply: e.target.value as SupplyType }); setSupplyTouched(true); }}><option value="intra_state">{SUPPLY_LABEL.intra_state}</option><option value="inter_state">{SUPPLY_LABEL.inter_state}</option></select>}</Field>
            <Field label="Valid until" error={serverField("valid_until")}>{(p) => <input {...p} type="date" value={form.validUntil} onChange={(e) => set({ validUntil: e.target.value })} />}</Field>
            <Field label="Discount on total bill (%)" error={hErr.discount ?? serverField("discount_percent")} hint="Applies to all items, not to additional charges.">{(p) => <input {...p} inputMode="decimal" value={form.discount} onChange={(e) => set({ discount: e.target.value })} />}</Field>
            <Field label="Additional charges (₹)" error={hErr.charges ?? serverField("additional_charges")} hint="Freight, packing and similar. Use 0 for none.">{(p) => <input {...p} inputMode="decimal" value={form.charges} onChange={(e) => set({ charges: e.target.value })} />}</Field>
            <Field label="GST on additional charges (%)" error={hErr.chargesGst ?? serverField("additional_charges_gst_rate")}>{(p) => <input {...p} inputMode="decimal" value={form.chargesGst} onChange={(e) => set({ chargesGst: e.target.value })} />}</Field>
            <Field label="Terms" error={hErr.terms ?? serverField("terms")}>{(p) => <textarea {...p} rows={5} value={form.terms} onChange={(e) => set({ terms: e.target.value })} />}</Field>
          </fieldset>
          {draft && (
            <div className="span-2 stack">
              <ErrorBanner error={patchQ.error} title="Could not save." />
              <div className="row gap"><Button type="submit" variant="primary" busy={patchQ.isPending} disabled={!dirty || hInvalid || busy}>Save details</Button>
                <Button variant="ghost" disabled={!dirty || busy} onClick={() => { setForm(toHeader(data)); setSupplyTouched(false); patchQ.reset(); }}>Discard changes</Button></div>
            </div>)}
        </form>
      </section>

      <Inspector title="Totals">
        <div className="stack">{totals}
          <KeyValue rows={[["Status", draft ? "Draft" : "Confirmed"], ["Supply", SUPPLY_LABEL[data.supply_type]], ["Valid until", formatDate(data.valid_until)], ["Lines", String(data.lines.length)]]} />
          {gstMissing.length > 0 && <p className="note small">GST rate missing on line{gstMissing.length > 1 ? "s" : ""} {gstMissing.join(", ")}. Set it before confirming.</p>}
        </div>
      </Inspector>

      <ProductPicker open={pickOpen} onClose={() => setPickOpen(false)} title="Add a verified product" onSelect={(product) => { setPickOpen(false); addLine.reset(); setAdding({ product }); }} />
      <LineDialog
        key={adding?.product.id ?? editing?.id ?? "none"}
        open={!!adding || !!editing}
        title={adding ? "Add line" : `Edit line ${editing?.line_no ?? ""}`}
        subject={adding ? `${adding.product.reference ?? ""} ${adding.product.full_name}` : editing ? `${editing.reference} ${editing.description}` : ""}
        initial={adding ? { quantity: "", unit: adding.product.unit ?? "", gst: "" } : editing ? { quantity: editing.quantity, unit: editing.unit ?? "", gst: editing.gst_rate ?? "" } : null}
        mode={adding ? "add" : "edit"}
        pending={addLine.isPending || patchLine.isPending}
        error={adding ? addLine.error : patchLine.error}
        onClose={() => { setAdding(null); setEditing(null); }}
        onSubmit={(v) => {
          if (adding) addLine.mutate({ product_id: adding.product.id, quantity: v.quantity, ...(v.unit ? { unit: v.unit } : {}) }, { onSuccess: () => { setAdding(null); toast("Line added."); }, onError: refreshOnConflict });
          else if (editing) {
            const body: LinePatch = {};
            if (!sameNum(v.quantity, editing.quantity)) body.quantity = v.quantity;
            if (v.unit !== (editing.unit ?? "")) body.unit = v.unit || null;
            if (!(v.gst === "" ? editing.gst_rate === null : editing.gst_rate !== null && Number(v.gst) === Number(editing.gst_rate))) body.gst_rate = v.gst === "" ? null : v.gst;
            if (Object.keys(body).length === 0) { setEditing(null); return; }
            patchLine.mutate({ lineId: editing.id, body }, { onSuccess: () => { setEditing(null); toast("Line updated."); }, onError: refreshOnConflict });
          }
        }}
      />
      <Dialog open={!!removing} onClose={() => !delLine.isPending && setRemoving(null)} title={`Remove line ${removing?.line_no ?? ""}?`}
        footer={<><Button onClick={() => setRemoving(null)} disabled={delLine.isPending}>Keep line</Button>
          <Button variant="danger" busy={delLine.isPending} onClick={() => removing && delLine.mutate(removing.id, { onSuccess: () => { setRemoving(null); toast("Line removed."); }, onError: refreshOnConflict })}>Remove line</Button></>}>
        <p>{removing?.reference} · {removing?.description}</p>
        <p className="muted">Line numbers and totals are recalculated by the server.</p>
        <ErrorBanner error={delLine.error} title="Could not remove the line." />
      </Dialog>
      <Dialog open={confirmOpen} onClose={() => !confirm.isPending && setConfirmOpen(false)} title="Confirm quotation"
        footer={<><Button onClick={() => setConfirmOpen(false)} disabled={confirm.isPending}>Not yet</Button>
          <Button variant="primary" busy={confirm.isPending} onClick={() => confirm.mutate(undefined, { onSuccess: () => { setConfirmOpen(false); toast(`${data.number ?? "Quotation"} confirmed.`); }, onError: refreshOnConflict })}>Confirm quotation</Button></>}>
        <KeyValue rows={[["Quote number", data.number ?? "—"], ["Customer", data.customer_name], ["Grand total", formatInr(data.totals.grand_total)]]} />
        <p>Confirming makes this quotation <strong>read-only</strong>. You will still be able to view it and download the Excel file.</p>
        {gstMissing.length > 0 && <Banner tone="warn">GST rate is missing on line{gstMissing.length > 1 ? "s" : ""} {gstMissing.join(", ")}. Edit those lines before confirming.</Banner>}
        <ErrorBanner error={confirm.error} title="Could not confirm.">
          {confirm.error instanceof ApiError && confirm.error.status === 409 && <p className="small">The quotation was refreshed. It may already have been confirmed in another tab.</p>}
          {confirm.error instanceof ApiError && confirm.error.uncertain && <p className="small">The result is unknown. Reload this quotation to see whether it was confirmed before trying again.</p>}
        </ErrorBanner>
      </Dialog>
    </>
  );
}

interface LineValues { quantity: string; unit: string; gst: string }
function LineDialog({ open, title, subject, initial, mode, pending, error, onClose, onSubmit }: { open: boolean; title: string; subject: string; initial: LineValues | null; mode: "add" | "edit"; pending: boolean; error: unknown; onClose: () => void; onSubmit: (v: LineValues) => void }) {
  const [v, setV] = useState<LineValues>(initial ?? { quantity: "", unit: "", gst: "" });
  const [touched, setTouched] = useState(false);
  const e = { quantity: quantityError(v.quantity), unit: v.unit.trim().length > 30 ? "Use 30 characters or fewer." : null, gst: v.gst.trim() ? gstError(v.gst) : null };
  const api = error instanceof ApiError ? error : null;
  return (
    <Dialog open={open} onClose={() => !pending && onClose()} title={title}
      footer={<><Button onClick={onClose} disabled={pending}>Cancel</Button><Button variant="primary" type="submit" form="line-form" busy={pending}>{mode === "add" ? "Add line" : "Save line"}</Button></>}>
      <form id="line-form" className="form-grid" noValidate onSubmit={(ev) => { ev.preventDefault(); setTouched(true); if (Object.values(e).some(Boolean)) return; onSubmit({ quantity: v.quantity.trim(), unit: v.unit.trim(), gst: v.gst.trim() }); }}>
        <p className="muted">{subject}</p>
        <Field label="Quantity" required error={(touched ? e.quantity : null) ?? api?.issueFor("quantity")}>{(p) => <input {...p} inputMode="decimal" value={v.quantity} onChange={(x) => setV({ ...v, quantity: x.target.value })} />}</Field>
        <Field label="Unit" error={e.unit ?? api?.issueFor("unit")}>{(p) => <input {...p} value={v.unit} onChange={(x) => setV({ ...v, unit: x.target.value })} />}</Field>
        {mode === "edit" && <Field label="GST rate (%)" error={e.gst ?? api?.issueFor("gst_rate")} hint="Blank means not set (required before confirming). 0 is a valid zero rate.">{(p) => <input {...p} inputMode="decimal" value={v.gst} onChange={(x) => setV({ ...v, gst: x.target.value })} />}</Field>}
        <p className="muted small">Unit price and product source come from the catalog and cannot be edited here.</p>
        <ErrorBanner error={error} title="Could not save the line." />
      </form>
    </Dialog>
  );
}
