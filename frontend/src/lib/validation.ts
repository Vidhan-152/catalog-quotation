// Mirrors the backend rules; server errors stay authoritative.
export const GSTIN_PATTERN = /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$/;

export function normalizeGstin(v: string): string {
  return v.trim().replace(/\s+/g, "").toUpperCase();
}
export function gstinError(v: string): string | null {
  const n = normalizeGstin(v);
  if (!n) return null;
  return GSTIN_PATTERN.test(n) ? null : "GSTIN must be 15 characters in the standard format (e.g. 27ABCDE1234F1Z5).";
}

/** Validates a decimal typed by a person. Returns an error message or null. */
export function decimalError(
  raw: string,
  o: { label: string; maxFrac: number; maxDigits?: number; min?: number; max?: number; positive?: boolean; required?: boolean },
): string | null {
  const v = raw.trim();
  if (!v) return o.required ? `${o.label} is required.` : null;
  if (!/^\d+(\.\d+)?$/.test(v)) return `${o.label} must be a number.`;
  const [int, frac = ""] = v.split(".");
  if (frac.length > o.maxFrac) return `${o.label} can have at most ${o.maxFrac} decimal place${o.maxFrac === 1 ? "" : "s"}.`;
  if (o.maxDigits && (int.replace(/^0+(?=\d)/, "") + frac).length > o.maxDigits) return `${o.label} is too large.`;
  const n = Number(v);
  if (o.positive && !(n > 0)) return `${o.label} must be greater than 0.`;
  if (o.min !== undefined && n < o.min) return `${o.label} must be at least ${o.min}.`;
  if (o.max !== undefined && n > o.max) return `${o.label} must be at most ${o.max}.`;
  return null;
}
export const quantityError = (v: string) => decimalError(v, { label: "Quantity", maxFrac: 3, maxDigits: 12, positive: true, required: true });
export const discountError = (v: string) => decimalError(v, { label: "Discount", maxFrac: 2, min: 0, max: 100 });
export const gstError = (v: string) => decimalError(v, { label: "GST rate", maxFrac: 2, min: 0, max: 100 });
export const mrpError = (v: string) => decimalError(v, { label: "MRP", maxFrac: 2, maxDigits: 12, min: 0 });
export const chargesError = (v: string) => decimalError(v, { label: "Additional charges", maxFrac: 2, maxDigits: 12, min: 0, required: true });
