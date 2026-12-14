import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useCatalogs } from "../../api/queries";
import { Button, CatalogStatusBadge, EmptyState, ErrorBanner, LinkButton, PageHeader, Spinner } from "../../components/ui";
import { groupFolders, isProcessing, statusLabel, statusRank } from "../../lib/manufacturer";
import { useDocumentTitle, useParamUpdater } from "../../lib/hooks";
import { loadObject, saveLastFolder, saveObject } from "../../lib/storage";
import { UploadDialog } from "./UploadDialog";
import { useEffect } from "react";
import { Inspector } from "../../app/context";
import { KeyValue } from "../../components/ui";

const SORTS = ["server", "name", "version", "status"] as const;
const STATUSES = ["", "uploaded", "processing", "extracting", "validating", "indexed", "failed"] as const;

export function FolderPage() {
  const { folderKey = "" } = useParams();
  const key = decodeURIComponent(folderKey);
  const q = useCatalogs();
  const [params, update] = useParamUpdater();
  const remembered = useMemo(() => loadObject<{ sort: string }>("folder.sort", { sort: SORTS }), []);
  const sort = (params.get("sort") ?? remembered.sort ?? "server") as (typeof SORTS)[number];
  const status = params.get("status") ?? "";
  const text = params.get("q") ?? "";
  const [uploadOpen, setUploadOpen] = useState(false);

  const folder = useMemo(() => groupFolders(q.data ?? []).find((f) => f.key === key), [q.data, key]);
  useDocumentTitle(folder?.name ?? "Folder");
  useEffect(() => { if (folder) saveLastFolder(folder.key); }, [folder]);

  const rows = useMemo(() => {
    if (!folder) return [];
    const t = text.trim().toLowerCase();
    let r = folder.catalogs.filter((c) =>
      (!status || c.status === status) &&
      (!t || [c.catalog_name, c.original_filename, c.version_label].some((s) => s.toLowerCase().includes(t))));
    if (sort !== "server") {
      r = [...r].sort((a, b) =>
        sort === "name" ? a.catalog_name.localeCompare(b.catalog_name)
        : sort === "version" ? a.version_label.localeCompare(b.version_label, undefined, { numeric: true })
        : statusRank(a.status) - statusRank(b.status));
    }
    return r;
  }, [folder, text, status, sort]);

  if (q.isLoading) return <Spinner label="Loading catalogs…" />;
  if (q.isError) return <ErrorBanner error={q.error} onRetry={() => q.refetch()} title="Could not load catalogs." />;
  if (!folder) return <EmptyState title="Folder not found" action={<LinkButton to="/catalogs">Back to Catalogs</LinkButton>}>No catalogs exist for this manufacturer.</EmptyState>;

  return (
    <>
      <PageHeader crumbs={[{ label: "Catalogs", to: "/catalogs" }, { label: folder.name }]} title={folder.name}
        subtitle={`${folder.catalogs.length} ${folder.catalogs.length === 1 ? "catalog version" : "catalog versions"}`}
        actions={<>
          <LinkButton to={`/search?tab=products&manufacturer=${encodeURIComponent(folder.name)}`}>Search this manufacturer</LinkButton>
          <Button variant="primary" onClick={() => setUploadOpen(true)}>Upload PDF</Button>
        </>} />
      <div className="toolbar">
        <div className="field field-inline grow"><label htmlFor="cf">Filter catalogs</label><input id="cf" type="search" value={text} onChange={(e) => update({ q: e.target.value })} placeholder="Name, file or version" /></div>
        <div className="field field-inline"><label htmlFor="cs">Status</label>
          <select id="cs" value={status} onChange={(e) => update({ status: e.target.value })}>{STATUSES.map((s) => <option key={s} value={s}>{s ? statusLabel(s) : "Any status"}</option>)}</select></div>
        <div className="field field-inline"><label htmlFor="so">Sort by</label>
          <select id="so" value={sort} onChange={(e) => { update({ sort: e.target.value === "server" ? null : e.target.value }); saveObject("folder.sort", { sort: e.target.value }); }}>
            <option value="server">Newest first (server order)</option><option value="name">Catalog name</option><option value="version">Version label</option><option value="status">Status</option></select></div>
      </div>
      {rows.length === 0 ? <EmptyState title="No catalogs match these filters">Clear the filters to see all versions in this folder.</EmptyState> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th scope="col">Catalog</th><th scope="col">Version</th><th scope="col">File</th><th scope="col">Pages</th><th scope="col">Status</th></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.id}>
              <th scope="row"><Link to={`/catalogs/${c.id}`}>{c.catalog_name}</Link></th>
              <td data-label="Version">{c.version_label}</td>
              <td data-label="File" className="truncate-cell">{c.original_filename}</td>
              <td data-label="Pages">{c.page_count ?? "—"}</td>
              <td data-label="Status"><CatalogStatusBadge status={c.status} />{isProcessing(c.status) && <span className="muted small"> working…</span>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
      <Inspector title="Folder">
        <KeyValue rows={[["Manufacturer", folder.name], ["Catalog versions", String(folder.catalogs.length)], ["Indexed", String(folder.catalogs.filter((c) => c.status === "indexed").length)], ["Still processing", String(folder.catalogs.filter((c) => isProcessing(c.status)).length)]]} />
      </Inspector>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} manufacturer={folder.name} />
    </>
  );
}
