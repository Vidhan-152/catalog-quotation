import { useState } from "react";
import { ApiError } from "../../api/client";
import type { QuotationCreate, SupplyType } from "../../api/types";
import { Field } from "../../components/ui";
import { discountError, gstinError, normalizeGstin, quantityError } from "../../lib/validation";

export interface CustomerForm { name: string; address: string; gstin: string; supply: "" | SupplyType; discount: string }
export const emptyCustomer: CustomerForm = { name: "", address: "", gstin: "", supply: "", discount: "" };
export interface DraftLineInput { productId: string; quantity: string; unit: string }

export const SUPPLY_LABEL: Record<SupplyType, string> = { intra_state: "Intra-state (CGST + SGST)", inter_state: "Inter-state (IGST)" };

export function customerErrors(c: CustomerForm) {
  return {
    name: !c.name.trim() ? "Customer name is required." : c.name.trim().length > 200 ? "Use 200 characters or fewer." : null,
    address: c.address.trim().length > 500 ? "Use 500 characters or fewer." : null,
    gstin: gstinError(c.gstin),
    discount: c.discount.trim() ? discountError(c.discount) : null,
  };
}
export function lineErrors(l: { quantity: string; unit: string }) {
  return { quantity: quantityError(l.quantity), unit: l.unit.trim().length > 30 ? "Use 30 characters or fewer." : null };
}
export const lineValid = (l: { quantity: string; unit: string }) => Object.values(lineErrors(l)).every((e) => !e);

export function buildCreatePayload(c: CustomerForm, lines: DraftLineInput[]): QuotationCreate {
  const gstin = normalizeGstin(c.gstin);
  return {
    customer_name: c.name.trim().replace(/\s+/g, " "),
    ...(c.address.trim() ? { customer_address: c.address.trim() } : {}),
    ...(gstin ? { customer_gstin: gstin } : {}),
    ...(c.supply ? { supply_type: c.supply } : {}),
    ...(c.discount.trim() ? { discount_percent: c.discount.trim() } : {}),
    lines: lines.map((l) => ({
      product_id: l.productId,
      quantity: l.quantity.trim(),
      ...(l.unit.trim() ? { unit: l.unit.trim() } : {}),
    })),
  };
}

/** Map server issues onto customer fields so the message sits beside the input. */
export function CustomerFields({ value, onChange, show, serverError }: { value: CustomerForm; onChange: (c: CustomerForm) => void; show: boolean; serverError?: unknown }) {
  const errs = customerErrors(value);
  const api = serverError instanceof ApiError ? serverError : null;
  const set = (p: Partial<CustomerForm>) => onChange({ ...value, ...p });
  return (
    <div className="form-grid">
      <Field label="Customer name" required error={(show ? errs.name : null) ?? api?.issueFor("customer_name")}>
        {(p) => <input {...p} value={value.name} onChange={(e) => set({ name: e.target.value })} autoComplete="organization" />}
      </Field>
      <Field label="Customer address" error={(show ? errs.address : null) ?? api?.issueFor("customer_address")}>
        {(p) => <textarea {...p} rows={2} value={value.address} onChange={(e) => set({ address: e.target.value })} />}
      </Field>
      <Field label="Customer GSTIN" error={(show ? errs.gstin : null) ?? api?.issueFor("customer_gstin")} hint="Optional. Letters are converted to uppercase.">
        {(p) => <input {...p} value={value.gstin} onChange={(e) => set({ gstin: e.target.value.toUpperCase() })} maxLength={20} autoComplete="off" spellCheck={false} />}
      </Field>
      <Field label="Discount on total bill (%)" error={(show ? errs.discount : null) ?? api?.issueFor("discount_percent")} hint="Optional. Applies to all items, not to additional charges.">
        {(p) => <input {...p} inputMode="decimal" placeholder="0" value={value.discount} onChange={(e) => set({ discount: e.target.value })} />}
      </Field>
      <Field label="Supply type" hint="When both GSTINs are valid the server decides from their state codes. Otherwise this choice is used (intra-state if left on automatic).">
        {(p) => (
          <select {...p} value={value.supply} onChange={(e) => set({ supply: e.target.value as CustomerForm["supply"] })}>
            <option value="">Automatic</option>
            <option value="intra_state">{SUPPLY_LABEL.intra_state}</option>
            <option value="inter_state">{SUPPLY_LABEL.inter_state}</option>
          </select>)}
      </Field>
    </div>
  );
}

export function useCustomerForm() {
  const [customer, setCustomer] = useState<CustomerForm>(emptyCustomer);
  const [show, setShow] = useState(false);
  const errs = customerErrors(customer);
  return { customer, setCustomer, show, setShow, valid: !errs.name && !errs.address && !errs.gstin && !errs.discount };
}
