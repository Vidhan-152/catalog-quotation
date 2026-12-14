import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useCatalogs } from "../../api/queries";
import { Button, EmptyState, ErrorBanner, PageHeader, Spinner, CatalogStatusBadge } from "../../components/ui";
import { groupFolders, normalizeManufacturer } from "../../lib/manufacturer";
import { clearRecentIds, loadLastFolder, loadRecentIds, saveLastFolder } from "../../lib/storage";
import { useDocumentTitle } from "../../lib/hooks";
import { UploadDialog } from "./UploadDialog";
import { useCatalogLookup } from "../../app/context";

export function FolderCard({ name, keyName, count }: { name: string; keyName: string; count: number }) {
  return (
    <Link className="folder-card" to={`/catalogs/folder/${encodeURIComponent(keyName)}`} onClick={() => saveLastFolder(keyName)}>
      <span className="folder-tab" aria-hidden="true" />
      <span className="folder-name">{name}</span>
      <span className="muted">{count} {count === 1 ? "catalog" : "catalogs"}</span>
    </Link>
  );
}

export function RecentCatalogs() {
  const { byId } = useCatalogLookup();
  const [ids, setIds] = useState(loadRecentIds("catalogs"));
  const items = ids.map((id) => byId.get(id)).filter(Boolean);
  if (!items.length) return null;
  return (
    <section className="recent" aria-labelledby="recent-cat">
      <div className="row between"><h2 id="recent-cat">Recent catalogs</h2><button className="link-btn" onClick={() => { clearRecentIds("catalogs"); setIds([]); }}>Clear recent</button></div>
      <ul className="chip-list">
        {items.map((c) => c && <li key={c.id}><Link to={`/catalogs/${c.id}`}>{c.catalog_name} <span className="muted">· {c.version_label}</span></Link> <CatalogStatusBadge status={c.status} /></li>)}
      </ul>
    </section>
  );
}

export function CatalogsPage() {
  useDocumentTitle("Catalogs");
  const q = useCatalogs();
  const [filter, setFilter] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const folders = useMemo(() => groupFolders(q.data ?? []), [q.data]);
  const shown = folders.filter((f) => f.key.includes(normalizeManufacturer(filter)));
  const last = loadLastFolder();
  const lastFolder = folders.find((f) => f.key === last);

  return (
    <>
      <PageHeader title="Catalogs" subtitle="Manufacturer folders are created from the catalogs you upload."
        actions={<Button variant="primary" onClick={() => setUploadOpen(true)}>Upload PDF</Button>} />
      {q.isLoading && <Spinner label="Loading catalogs…" />}
      {q.isError && <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load catalogs." />}
      {q.data && q.data.length === 0 && (
        <EmptyState title="No catalogs yet" action={<Button variant="primary" onClick={() => setUploadOpen(true)}>Upload PDF</Button>}>
          Upload a manufacturer's PDF price list to create the first folder and start extracting products.
        </EmptyState>
      )}
      {q.data && q.data.length > 0 && (
        <>
          <div className="toolbar">
            <div className="field field-inline grow">
              <label htmlFor="mf-filter">Filter manufacturers</label>
              <input id="mf-filter" type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search folders" />
            </div>
            {lastFolder && <Link className="btn btn-ghost" to={`/catalogs/folder/${encodeURIComponent(lastFolder.key)}`}>Last opened: {lastFolder.name}</Link>}
          </div>
          {shown.length === 0 ? <EmptyState title="No manufacturer matches">Try a different name or clear the filter.</EmptyState> : (
            <ul className="folder-grid" aria-label="Manufacturer folders">
              {shown.map((f) => <li key={f.key}><FolderCard name={f.name} keyName={f.key} count={f.catalogs.length} /></li>)}
            </ul>
          )}
          <RecentCatalogs />
        </>
      )}
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} />
    </>
  );
}
