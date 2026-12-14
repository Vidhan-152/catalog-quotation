import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { applyQuotation, useCreateQuotation, useQuotations } from "../../api/queries";
import { ApiError } from "../../api/client";
import { Button, Dialog, EmptyState, ErrorBanner, Field } from "../../components/ui";
import { useBasket } from "../../app/context";
import { formatInr } from "../../lib/format";
import { CustomerFields, buildCreatePayload, lineErrors, lineValid, useCustomerForm } from "./shared";
import { formatDate } from "../../lib/format";

/** The shared "selected lines" workflow for products picked in Search: new draft or add to a draft. */
export function BasketDialog() {
  const basket = useBasket();
  const nav = useNavigate();
  const qc = useQueryClient();
  const create = useCreateQuotation();
  const drafts = useQuotations();
  const form = useCustomerForm();
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [draftId, setDraftId] = useState("");
  const [touched, setTouched] = useState(false);
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<unknown>(null);
  const [addNote, setAddNote] = useState<string | null>(null);
  const openDrafts = useMemo(() => (drafts.data ?? []).filter((d) => d.status === "draft"), [drafts.data]);

  useEffect(() => { if (basket.open) { create.reset(); setAddError(null); setAddNote(null); setTouched(false); } }, [basket.open]); // eslint-disable-line react-hooks/exhaustive-deps
  const linesOk = basket.lines.length > 0 && basket.lines.every(lineValid);

  const submitNew = () => {
    setTouched(true); form.setShow(true);
    if (!linesOk || !form.valid) return;
    create.mutate(buildCreatePayload(form.customer, basket.lines.map((l) => ({ productId: l.product.id, quantity: l.quantity, unit: l.unit }))), {
      onSuccess: (q) => { basket.clear(); basket.setOpen(false); nav(`/quotations/${q.id}`); },
    });
  };
  // Lines are added one at a time and in order; stop at the first failure and keep the rest in the basket.
  const submitExisting = async () => {
    setTouched(true);
    if (!linesOk || !draftId) return;
    setAdding(true); setAddError(null); setAddNote(null);
    let added = 0;
    try {
      for (const l of [...basket.lines]) {
        const q = await api.addLine(draftId, { product_id: l.product.id, quantity: l.quantity.trim(), ...(l.unit.trim() ? { unit: l.unit.trim() } : {}) });
        applyQuotation(qc, q, { history: false });
        basket.remove(l.key); added += 1;
      }
      basket.setOpen(false); nav(`/quotations/${draftId}`);
    } catch (e) {
      setAddError(e);
      setAddNote(added ? `${added} ${added === 1 ? "line was" : "lines were"} added before the error. The rest are still in the basket.` : null);
    } finally { setAdding(false); }
  };
  const uncertain = create.error instanceof ApiError && create.error.uncertain;

  return (
    <Dialog open={basket.open} onClose={() => !create.isPending && !adding && basket.setOpen(false)} title="Quote basket" wide
      footer={basket.lines.length === 0 ? <Button onClick={() => basket.setOpen(false)}>Close</Button> : <>
        <Button variant="ghost" onClick={() => basket.clear()} disabled={create.isPending || adding}>Empty basket</Button>
        <Button onClick={() => basket.setOpen(false)} disabled={create.isPending || adding}>Keep shopping</Button>
        {mode === "new"
          ? <Button variant="primary" busy={create.isPending} onClick={submitNew}>Create draft quotation</Button>
          : <Button variant="primary" busy={adding} disabled={!draftId} onClick={submitExisting}>Add lines to draft</Button>}
      </>}>
      {basket.lines.length === 0 ? (
        <EmptyState title="Your basket is empty">Use Add to quote on a Search result to collect verified products here. The basket lives only in this browser tab.</EmptyState>
      ) : (
        <div className="stack">
          <div className="table-wrap"><table className="table">
            <caption className="sr-only">Products in the basket</caption>
            <thead><tr><th scope="col">Product</th><th scope="col">MRP</th><th scope="col">Quantity</th><th scope="col">Unit</th><th scope="col"><span className="sr-only">Remove</span></th></tr></thead>
            <tbody>{basket.lines.map((l) => {
              const e = lineErrors(l);
              const label = l.product.reference ?? l.product.full_name;
              return (
                <tr key={l.key}>
                  <th scope="row" data-label="Product">{label}<div className="muted small">{l.product.full_name}</div></th>
                  <td data-label="MRP">{formatInr(l.product.mrp)}</td>
                  <td data-label="Quantity"><input aria-label={`Quantity for ${label}`} aria-invalid={touched && !!e.quantity} inputMode="decimal" value={l.quantity} onChange={(ev) => basket.update(l.key, { quantity: ev.target.value })} />{touched && e.quantity && <div className="field-msg err">{e.quantity}</div>}</td>
                  <td data-label="Unit"><input aria-label={`Unit for ${label}`} value={l.unit} onChange={(ev) => basket.update(l.key, { unit: ev.target.value })} />{e.unit && <div className="field-msg err">{e.unit}</div>}</td>
                  <td><Button small variant="ghost" onClick={() => basket.remove(l.key)} aria-label={`Remove ${label} from basket`}>Remove</Button></td>
                </tr>);
            })}</tbody>
          </table></div>
          <fieldset className="radio-row"><legend className="sr-only">Destination</legend>
            <label><input type="radio" name="dest" checked={mode === "new"} onChange={() => setMode("new")} /> New quotation</label>
            <label><input type="radio" name="dest" checked={mode === "existing"} onChange={() => setMode("existing")} /> Add to an existing draft</label>
          </fieldset>
          {mode === "new" ? <CustomerFields value={form.customer} onChange={form.setCustomer} show={form.show} serverError={create.error} /> : (
            <Field label="Draft quotation" error={touched && !draftId ? "Choose a draft." : null} hint={drafts.isLoading ? "Loading drafts…" : openDrafts.length === 0 ? "There are no drafts yet. Create a new quotation instead." : undefined}>
              {(p) => <select {...p} value={draftId} onChange={(e) => setDraftId(e.target.value)}><option value="">Select a draft</option>{openDrafts.map((d) => <option key={d.id} value={d.id}>{d.number ?? "Draft"} · {d.customer_name} · {formatDate(d.created_at)}</option>)}</select>}
            </Field>)}
          <ErrorBanner error={create.error ?? addError} title="Could not complete.">
            {addNote && <p>{addNote}</p>}
            {uncertain && <p className="small">The server may have created the draft before the connection failed. Check Quotations before trying again.</p>}
          </ErrorBanner>
        </div>)}
    </Dialog>
  );
}
