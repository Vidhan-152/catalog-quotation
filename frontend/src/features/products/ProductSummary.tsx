import type { Product } from "../../api/types";
import { Badge, KeyValue } from "../../components/ui";
import { displaySpecValue, formatGst, formatInr } from "../../lib/format";

export function ReviewBadge({ p }: { p: Product }) {
  return p.needs_review ? <Badge tone="amber">Needs review</Badge> : <Badge tone="gray">No flags</Badge>;
}
export function VerifiedBadge({ p }: { p: Product }) {
  return p.verified ? <Badge tone="green">Verified</Badge> : <Badge tone="gray">Not verified</Badge>;
}


/** Read-only product facts, used by the inspector and the detail page. */
export function ProductSummary({ product: p, withSource = false }: { product: Product; withSource?: boolean }) {
  const specs = Object.entries(p.specs ?? {});
  return (
    <div className="stack">
      <div><strong>{p.full_name}</strong><div className="muted">{p.reference ?? "No reference"}</div></div>
      <div className="row gap wrap"><ReviewBadge p={p} /><VerifiedBadge p={p} /></div>
      {p.review_reason && <div className="note"><strong>Review reason: </strong>{p.review_reason}</div>}
      <KeyValue rows={[
        ["MRP", p.mrp === null ? "Not set" : formatInr(p.mrp)],
        ["GST", formatGst(p.gst_rate)],
        ["Unit", p.unit ?? "—"],
        ["Family", p.family ?? "—"],
        ["Section", p.section ?? "—"],
        ["Source page", String(p.source_page)],
      ]} />
      <div><h3 className="h3">Specs</h3>{specs.length === 0 ? <p className="muted">No specs extracted.</p> : (
        <KeyValue rows={specs.map(([k, v]) => [k, displaySpecValue(v)] as [string, string])} />)}</div>
      {withSource && <div><h3 className="h3">Source text</h3><pre className="source">{p.source_text}</pre></div>}
    </div>
  );
}
