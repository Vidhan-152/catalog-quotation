import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../../api/client";
import { invalidateCatalogData, useCatalog, useIndexCatalog, useVerifyClean } from "../../api/queries";
import { Banner, Button, CatalogStatusBadge, Dialog, EmptyState, ErrorBanner, KeyValue, LinkButton, PageHeader, Spinner, useToast } from "../../components/ui";
import { isProcessing, normalizeManufacturer } from "../../lib/manufacturer";
import { pushRecentId } from "../../lib/storage";
import { useDocumentTitle } from "../../lib/hooks";
import { ProductsPanel } from "../products/ProductsPanel";
import { UploadDialog } from "./UploadDialog";

export function CatalogDetailPage() {
  const { catalogId } = useParams();
  const q = useCatalog(catalogId);
  const qc = useQueryClient();
  const toast = useToast();
  const c = q.data;
  useDocumentTitle(c?.catalog_name ?? "Catalog");
  const [verifyOpen, setVerifyOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const verify = useVerifyClean(catalogId ?? "");
  const index = useIndexCatalog(catalogId ?? "");

  useEffect(() => { if (c) pushRecentId("catalogs", c.id); }, [c?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  // When processing finishes, refresh everything that depends on the extracted products.
  const prev = useRef<string | undefined>();
  useEffect(() => {
    if (c && prev.current && isProcessing(prev.current) && !isProcessing(c.status)) invalidateCatalogData(qc, c.id);
    prev.current = c?.status;
  }, [c?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  if (q.isLoading) return <Spinner label="Loading catalog…" />;
  if (q.isError && !c) {
    const nf = q.error instanceof ApiError && q.error.status === 404;
    return nf
      ? <EmptyState title="Catalog not found" action={<LinkButton to="/catalogs">Back to Catalogs</LinkButton>}>This catalog does not exist or was archived.</EmptyState>
      : <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load catalog." />;
  }
  if (!c) return null;

  const canIndex = c.status === "validating" || c.status === "indexed";
  const processing = isProcessing(c.status);
  const folder = normalizeManufacturer(c.manufacturer_name);

  const inspector = (
    <div className="stack">
      <div className="row gap wrap"><CatalogStatusBadge status={c.status} />{processing && <span className="muted small">Checking every few seconds…</span>}</div>
      <KeyValue rows={[["Manufacturer", c.manufacturer_name], ["Catalog", c.catalog_name], ["Version", c.version_label], ["File", c.original_filename], ["Pages", c.page_count?.toString() ?? "—"], ["Products", String(c.product_count)], ["Needs review", String(c.needs_review_count)], ["Verified", String(c.verified_count)]]} />
    </div>
  );

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Catalogs", to: "/catalogs" }, { label: c.manufacturer_name, to: `/catalogs/folder/${encodeURIComponent(folder)}` }, { label: c.catalog_name }]}
        title={<>{c.catalog_name} <span className="muted title-sub">{c.version_label}</span></>}
        subtitle={<span className="row gap wrap"><CatalogStatusBadge status={c.status} /><span>{c.original_filename}</span></span>}
        actions={<>
          <Button onClick={() => q.refetch()} busy={q.isFetching && !q.isLoading}>Refresh</Button>
          <LinkButton to={`/search?tab=products&catalog=${c.id}`}>Search this catalog</LinkButton>
          <Button onClick={() => setUploadOpen(true)}>Upload another version</Button>
        </>}
      />
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Showing the last loaded data." />}
      {processing && <Banner>This PDF is still being processed (<strong>{c.status}</strong>). The page updates automatically; you can leave and come back. Counts below fill in as products are extracted.</Banner>}
      {c.status === "failed" && <ErrorBanner error={new Error(c.error_message || "Processing failed without a message.")} title="Processing failed." />}
      {c.status === "validating" && <Banner tone="success">Ready for review. Check flagged products, verify them, then build the search index.</Banner>}

      <ul className="stat-grid" aria-label="Catalog counts">
        <li><span className="stat">{c.page_count ?? "—"}</span><span className="muted">Pages</span></li>
        <li><span className="stat">{c.product_count}</span><span className="muted">Products</span></li>
        <li><span className="stat">{c.needs_review_count}</span><span className="muted">Needs review</span></li>
        <li><span className="stat">{c.verified_count}</span><span className="muted">Verified</span></li>
      </ul>

      {c.unparsed_price_pages.length > 0 && (
        <div className="note" role="note">
          <strong>Pages that may be missing products ({c.unparsed_price_pages.length}).</strong> These pages look like price pages but no products were extracted from them: {c.unparsed_price_pages.join(", ")}.
        </div>
      )}

      <section className="card stack" aria-labelledby="act-h">
        <h2 id="act-h" className="h3">Verify and index</h2>
        <div className="row gap wrap">
          <Button onClick={() => setVerifyOpen(true)} disabled={c.product_count === 0 || processing}>Verify clean products</Button>
          <Button variant="primary" onClick={() => index.mutate(undefined, { onSuccess: (r) => toast(`Indexed ${r.products} products and ${r.passages} passages.`) })} busy={index.isPending} disabled={!canIndex}>
            {c.status === "indexed" ? "Rebuild search index" : "Build search index"}
          </Button>
        </div>
        {!canIndex && <p className="muted small">Indexing is available once the catalog is Ready for review or Indexed.</p>}
        <p className="muted small">Search only finds verified products. After you verify or edit products, rebuild the index so semantic search reflects the change; exact reference lookups use the database directly.</p>
        {index.data && <Banner tone="success">Index built: {index.data.products} products and {index.data.passages} page passages.</Banner>}
        <ErrorBanner error={index.error} title="Indexing failed." onRetry={() => index.mutate()} />
        {verify.data && !verifyOpen && <Banner tone="success">Verified {verify.data.verified} products. <Link to={`?`} onClick={(e) => { e.preventDefault(); index.mutate(); }}>Rebuild the search index</Link> to include them in search.</Banner>}
      </section>

      <ProductsPanel catalog={c} catalogInspector={inspector} />

      <Dialog open={verifyOpen} onClose={() => !verify.isPending && setVerifyOpen(false)} title="Verify clean products"
        footer={verify.data ? <Button variant="primary" onClick={() => setVerifyOpen(false)}>Done</Button> : <>
          <Button onClick={() => setVerifyOpen(false)} disabled={verify.isPending}>Cancel</Button>
          <Button variant="primary" busy={verify.isPending} onClick={() => verify.mutate()}>Verify clean products</Button></>}>
        {verify.data ? (
          <Banner tone="success">Verified {verify.data.verified} {verify.data.verified === 1 ? "product" : "products"}. Counts and tables have been refreshed.</Banner>
        ) : (
          <div className="stack">
            <p>This applies to the <strong>entire catalog</strong>, not only the page you are viewing. It verifies every product that is not flagged for review, is not yet verified, has a reference, and has an MRP above zero.</p>
            <p className="muted">Products needing review are never touched. You can still edit any product afterwards; editing clears its verified flag.</p>
            <ErrorBanner error={verify.error} title="Bulk verification failed." />
          </div>
        )}
      </Dialog>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} manufacturer={c.manufacturer_name} />
    </>
  );
}
