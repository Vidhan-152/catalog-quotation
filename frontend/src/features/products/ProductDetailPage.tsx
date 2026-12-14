import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { usePatchProduct, useProduct, useVerifyProduct } from "../../api/queries";
import type { Product, ProductPatch } from "../../api/types";
import { Banner, Button, EmptyState, ErrorBanner, Field, KeyValue, LinkButton, PageHeader, Spinner, useToast } from "../../components/ui";
import { displaySpecValue, formatDateTime } from "../../lib/format";
import { mrpError, gstError } from "../../lib/validation";
import { useDocumentTitle } from "../../lib/hooks";
import { Inspector, useCatalogLookup } from "../../app/context";
import { normalizeManufacturer } from "../../lib/manufacturer";
import { ReviewBadge, VerifiedBadge } from "./ProductSummary";

interface SpecRow { id: number; key: string; value: string }
interface FormState { reference: string; family: string; section: string; name: string; unit: string; mrp: string; gst: string; specs: SpecRow[] }

const clean = (s: string) => s.trim().replace(/\s+/g, " ");
let rowId = 0;
function toForm(p: Product): FormState {
  return {
    reference: p.reference ?? "", family: p.family ?? "", section: p.section ?? "", name: p.name ?? "", unit: p.unit ?? "",
    mrp: p.mrp ?? "", gst: p.gst_rate ?? "",
    specs: Object.entries(p.specs ?? {}).map(([key, v]) => ({ id: ++rowId, key, value: displaySpecValue(v) })),
  };
}
const sameNum = (a: string, b: string) => (a.trim() === "" && b.trim() === "") || (a.trim() !== "" && b.trim() !== "" && Number(a) === Number(b));

/** Only changed fields; null is an intentional clear. specs, when sent, replaces the whole map. */
export function buildPatch(p: Product, f: FormState): ProductPatch {
  const patch: ProductPatch = {};
  for (const k of ["reference", "family", "section", "name", "unit"] as const) {
    if (clean(f[k]) !== (p[k] ?? "")) patch[k] = clean(f[k]) || null;
  }
  if (!sameNum(f.mrp, p.mrp ?? "")) patch.mrp = f.mrp.trim() === "" ? null : f.mrp.trim();
  if (!sameNum(f.gst, p.gst_rate ?? "")) patch.gst_rate = f.gst.trim() === "" ? null : f.gst.trim();
  const next = Object.fromEntries(f.specs.filter((r) => r.key.trim()).map((r) => [r.key.trim(), r.value.trim()]));
  const orig = Object.fromEntries(Object.entries(p.specs ?? {}).map(([k, v]) => [k, displaySpecValue(v)]));
  if (JSON.stringify(Object.entries(next).sort()) !== JSON.stringify(Object.entries(orig).sort())) patch.specs = next;
  return patch;
}

export function ProductDetailPage() {
  const { productId } = useParams();
  const q = useProduct(productId);
  const p = q.data;
  useDocumentTitle(p?.reference ?? p?.full_name ?? "Product");
  const { byId } = useCatalogLookup();
  const toast = useToast();
  const patch = usePatchProduct();
  const verify = useVerifyProduct();
  const [form, setForm] = useState<FormState | null>(null);
  const [formFor, setFormFor] = useState<string>("");
  const [saveVerifyNote, setSaveVerifyNote] = useState<string | null>(null);

  // (Re)initialise the form from the canonical server record, never from stale edits.
  useEffect(() => {
    if (p && formFor !== `${p.id}@${p.updated_at}`) { setForm(toForm(p)); setFormFor(`${p.id}@${p.updated_at}`); }
  }, [p, formFor]);

  const changes = useMemo(() => (p && form ? buildPatch(p, form) : {}), [p, form]);
  const dirty = Object.keys(changes).length > 0;
  const dupKeys = useMemo(() => { const seen = new Set<string>(); for (const r of form?.specs ?? []) { const k = r.key.trim(); if (!k) continue; if (seen.has(k)) return k; seen.add(k); } return null; }, [form]);

  if (q.isLoading) return <Spinner label="Loading product…" />;
  if (q.isError && !p) {
    return q.error instanceof ApiError && q.error.status === 404
      ? <EmptyState title="Product not found" action={<LinkButton to="/catalogs">Back to Catalogs</LinkButton>}>This product does not exist.</EmptyState>
      : <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load product." />;
  }
  if (!p || !form) return null;

  const cat = byId.get(p.catalog_id);
  const set = (patchF: Partial<FormState>) => setForm({ ...form, ...patchF });
  const err = (patch.error instanceof ApiError ? patch.error : null) ?? (verify.error instanceof ApiError ? verify.error : null);
  const missing = Array.isArray(err?.details?.missing) ? (err!.details!.missing as string[]) : [];
  const fieldErr = (name: string, local: string | null) => local ?? err?.issueFor(name) ?? (missing.includes(name) ? `A ${name === "mrp" ? "positive MRP" : name} is required to verify.` : null);
  const localErrs = { mrp: mrpError(form.mrp), gst: gstError(form.gst) };
  const invalid = !!localErrs.mrp || !!localErrs.gst || !!dupKeys;
  const busy = patch.isPending || verify.isPending;

  const save = (thenVerify: boolean) => {
    setSaveVerifyNote(null); verify.reset();
    patch.mutate({ id: p.id, body: changes }, {
      onSuccess: (saved) => {
        toast(saved.verified ? "Saved." : "Saved. Verification was cleared by the edit.");
        if (thenVerify) verify.mutate(saved.id, {
          onSuccess: () => toast("Product verified."),
          onError: () => setSaveVerifyNote("Your edits were saved, but verification failed. Fix the fields below and verify again."),
        });
      },
    });
  };
  const verifyNow = () => { setSaveVerifyNote(null); patch.reset(); verify.mutate(p.id, { onSuccess: () => toast("Product verified.") }); };

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Catalogs", to: "/catalogs" }, ...(cat ? [{ label: cat.manufacturer_name, to: `/catalogs/folder/${encodeURIComponent(normalizeManufacturer(cat.manufacturer_name))}` }, { label: cat.catalog_name, to: `/catalogs/${cat.id}` }] : []), { label: p.reference ?? "Product" }]}
        title={p.full_name || p.reference || "Product"}
        subtitle={<span className="row gap wrap"><ReviewBadge p={p} /><VerifiedBadge p={p} /><span>Source page {p.source_page}</span></span>}
        actions={<><Button onClick={() => q.refetch()} busy={q.isFetching && !q.isLoading}>Refresh</Button>{cat && <LinkButton to={`/catalogs/${cat.id}`}>Back to catalog</LinkButton>}</>}
      />
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Showing the last loaded data." />}
      {p.needs_review && <Banner tone="warn"><strong>Review reason: </strong>{p.review_reason ?? "Flagged without a stated reason."}</Banner>}

      <form className="card form-grid two-col" noValidate onSubmit={(e) => { e.preventDefault(); if (dirty && !invalid) save(false); }}>
        <Field label="Reference" error={fieldErr("reference", null)} hint="Required to verify.">{(x) => <input {...x} value={form.reference} onChange={(e) => set({ reference: e.target.value })} />}</Field>
        <Field label="Name" hint="The displayed full name is derived by the server.">{(x) => <input {...x} value={form.name} onChange={(e) => set({ name: e.target.value })} />}</Field>
        <Field label="Family">{(x) => <input {...x} value={form.family} onChange={(e) => set({ family: e.target.value })} />}</Field>
        <Field label="Section">{(x) => <input {...x} value={form.section} onChange={(e) => set({ section: e.target.value })} />}</Field>
        <Field label="Unit">{(x) => <input {...x} value={form.unit} onChange={(e) => set({ unit: e.target.value })} />}</Field>
        <Field label="MRP (₹)" error={fieldErr("mrp", localErrs.mrp)} hint="Up to two decimals. Must be above 0 to verify; leave blank to clear.">{(x) => <input {...x} inputMode="decimal" value={form.mrp} onChange={(e) => set({ mrp: e.target.value })} />}</Field>
        <Field label="GST rate (%)" error={fieldErr("gst_rate", localErrs.gst)} hint="0–100. Blank means not set, which is different from 0%.">{(x) => <input {...x} inputMode="decimal" value={form.gst} onChange={(e) => set({ gst: e.target.value })} />}</Field>

        <fieldset className="span-2 specs">
          <legend>Specs</legend>
          <p className="muted small">Saving specs replaces the whole set. Leave this section untouched to keep the extracted specs as they are.</p>
          {form.specs.length === 0 && <p className="muted">No specs.</p>}
          {form.specs.map((r, i) => (
            <div className="spec-row" key={r.id}>
              <input aria-label={`Spec ${i + 1} name`} value={r.key} onChange={(e) => set({ specs: form.specs.map((x) => (x.id === r.id ? { ...x, key: e.target.value } : x)) })} />
              <input aria-label={`Spec ${i + 1} value`} value={r.value} onChange={(e) => set({ specs: form.specs.map((x) => (x.id === r.id ? { ...x, value: e.target.value } : x)) })} />
              <Button small variant="ghost" aria-label={`Remove spec ${r.key || i + 1}`} onClick={() => set({ specs: form.specs.filter((x) => x.id !== r.id) })}>Remove</Button>
            </div>))}
          {dupKeys && <div className="field-msg err">Spec “{dupKeys}” appears more than once.</div>}
          <Button small onClick={() => set({ specs: [...form.specs, { id: ++rowId, key: "", value: "" }] })}>Add spec</Button>
        </fieldset>

        <div className="span-2 stack">
          {p.verified && <p className="note small">This product is verified. Saving any edit clears the verified flag, so you will need to verify it again.</p>}
          {saveVerifyNote && <Banner tone="warn">{saveVerifyNote}</Banner>}
          <ErrorBanner error={patch.error ?? verify.error} title={patch.error ? "Could not save." : "Could not verify."} />
          <div className="row gap wrap">
            <Button type="submit" variant="primary" disabled={!dirty || invalid || busy} busy={patch.isPending && !verify.isPending}>Save changes</Button>
            <Button disabled={!dirty || invalid || busy} onClick={() => save(true)} busy={verify.isPending && patch.isSuccess}>Save and verify</Button>
            <Button disabled={p.verified || dirty || busy} busy={verify.isPending && !patch.isPending && !patch.isSuccess} onClick={verifyNow}>Verify product</Button>
            <Button variant="ghost" disabled={!dirty || busy} onClick={() => { setForm(toForm(p)); patch.reset(); verify.reset(); }}>Discard edits</Button>
          </div>
          {dirty && <p className="muted small">Verify product acts on the saved record. Save your edits first, or use Save and verify.</p>}
        </div>
      </form>

      <Inspector title="Source">
        <div className="stack">
          <KeyValue rows={[["Catalog", cat ? `${cat.catalog_name} · ${cat.version_label}` : "—"], ["Manufacturer", cat?.manufacturer_name ?? "—"], ["Source page", String(p.source_page)], ["Full name", p.full_name || "—"], ["Updated", formatDateTime(p.updated_at)]]} />
          <h3 className="h3">Source text</h3>
          <pre className="source">{p.source_text}</pre>
        </div>
      </Inspector>
    </>
  );
}
