import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { keys, retryRead } from "../../api/queries";
import type { Product } from "../../api/types";
import { Button, Dialog, EmptyState, ErrorBanner, Field, Spinner } from "../../components/ui";
import { useCatalogLookup } from "../../app/context";
import { formatInr, formatScore, specsSummary } from "../../lib/format";

interface Props { open: boolean; onClose: () => void; onSelect: (p: Product, manufacturer: string) => void; title?: string; initialQuery?: string }

/** Verified-product search in a dialog. Used for manual selection in orders and for adding draft lines. */
export function ProductPicker({ open, onClose, onSelect, title = "Choose a verified product", initialQuery = "" }: Props) {
  const [draft, setDraft] = useState(initialQuery);
  const [q, setQ] = useState("");
  const lookup = useCatalogLookup();
  useEffect(() => { if (open) { setDraft(initialQuery); setQ(""); } }, [open, initialQuery]);
  const ready = q.length >= 2;
  const res = useQuery({ queryKey: keys.searchProducts({ q }), queryFn: ({ signal }) => api.searchProducts({ q }, signal), enabled: open && ready, retry: retryRead });

  return (
    <Dialog open={open} onClose={onClose} title={title} wide footer={<Button onClick={onClose}>Close</Button>}>
      <form className="search-form" onSubmit={(e) => { e.preventDefault(); const v = draft.trim().replace(/\s+/g, " "); if (v.length >= 2) setQ(v); }}>
        <Field label="Product code or description">{(p) => <input {...p} type="search" value={draft} onChange={(e) => setDraft(e.target.value)} />}</Field>
        <Button type="submit" variant="primary" disabled={draft.trim().length < 2}>Search</Button>
      </form>
      <div aria-live="polite">
        {res.isLoading && <Spinner label="Searching…" />}
        {res.isError && <ErrorBanner error={res.error} onRetry={() => res.refetch()} title="Search failed." />}
        {res.data && res.data.length === 0 && <EmptyState title="No verified products found">Try other words. Only verified products can be quoted.</EmptyState>}
        {res.data && res.data.length > 0 && (
          <ul className="pick-list">
            {res.data.map((h) => {
              const c = lookup.byId.get(h.product.catalog_id);
              return (
                <li key={h.product.id} className="pick-item">
                  <div>
                    <strong>{h.product.reference ?? "—"}</strong> · {h.product.full_name}
                    <div className="muted small">{specsSummary(h.product.specs)}</div>
                    <div className="muted small">{c ? `${c.manufacturer_name} · ${c.catalog_name} ${c.version_label}` : ""} · page {h.product.source_page} · {formatInr(h.product.mrp)} · {h.match_type === "exact" ? "exact" : `similar ${formatScore(h.score)}`}</div>
                  </div>
                  <Button small variant="primary" onClick={() => onSelect(h.product, c?.manufacturer_name ?? "")} aria-label={`Select ${h.product.reference ?? h.product.full_name}`}>Select</Button>
                </li>);
            })}
          </ul>)}
      </div>
    </Dialog>
  );
}
