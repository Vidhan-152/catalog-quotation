import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useCatalogs, useUploadCatalog } from "../../api/queries";
import { Button, Dialog, ErrorBanner, Field } from "../../components/ui";
import { groupFolders, normalizeManufacturer } from "../../lib/manufacturer";

interface Props { open: boolean; onClose: () => void; manufacturer?: string }

export function UploadDialog({ open, onClose, manufacturer }: Props) {
  const nav = useNavigate();
  const { data: catalogs } = useCatalogs();
  const folders = useMemo(() => groupFolders(catalogs ?? []), [catalogs]);
  const upload = useUploadCatalog();
  const [file, setFile] = useState<File | null>(null);
  const [mfr, setMfr] = useState("");
  const [name, setName] = useState("");
  const [version, setVersion] = useState("");
  const [touched, setTouched] = useState(false);
  const [drag, setDrag] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const listId = useId();

  // Fresh form each time the dialog opens; values survive recoverable errors while it stays open.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open && !wasOpen.current) {
      setFile(null); setName(""); setVersion(""); setTouched(false); upload.reset();
      setMfr(manufacturer ?? "");
    }
    wasOpen.current = open;
  }, [open, manufacturer]); // eslint-disable-line react-hooks/exhaustive-deps

  const existing = folders.find((f) => f.key === normalizeManufacturer(mfr));
  const isPdf = (f: File) => f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf");
  const errs = {
    file: !file ? "Choose a PDF file." : !isPdf(file) ? "Only PDF files can be uploaded." : null,
    mfr: !mfr.trim() ? "Manufacturer is required." : null,
    name: !name.trim() ? "Catalog name is required." : null,
    version: !version.trim() ? "Version label is required." : null,
  };
  const invalid = Object.values(errs).some(Boolean);
  const err = upload.error instanceof ApiError ? upload.error : null;
  const duplicateId = err?.code === "conflict" && typeof err.details?.catalog_id === "string" ? (err.details.catalog_id as string) : null;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (invalid || !file) return;
    upload.mutate(
      { file, manufacturer_name: mfr.trim().replace(/\s+/g, " "), catalog_name: name.trim(), version_label: version.trim() },
      { onSuccess: (c) => { onClose(); nav(`/catalogs/${c.id}`); } },
    );
  };
  const pick = (f: File | undefined | null) => { if (f) { setFile(f); upload.reset(); } };

  return (
    <Dialog open={open} onClose={() => !upload.isPending && onClose()} title="Upload PDF"
      footer={<>
        <Button onClick={onClose} disabled={upload.isPending}>Cancel</Button>
        <Button variant="primary" type="submit" form="upload-form" busy={upload.isPending}>{upload.isPending ? "Sending PDF…" : "Upload PDF"}</Button>
      </>}>
      <form id="upload-form" onSubmit={submit} noValidate className="form-grid">
        <div
          className={`dropzone${drag ? " drag" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
        >
          <Field label="PDF file" required error={touched ? errs.file : null} hint="Drag a PDF here or choose one. The server enforces the upload size limit (100 MiB by default).">
            {(p) => <input {...p} ref={fileInput} type="file" accept="application/pdf,.pdf" onChange={(e) => pick(e.target.files?.[0])} />}
          </Field>
          {file && <p className="small">Selected: <strong>{file.name}</strong> ({(file.size / 1024 / 1024).toFixed(1)} MiB)</p>}
        </div>
        <Field label="Manufacturer" required error={touched ? errs.mfr : null}
          hint={existing ? <>This adds a version to the existing folder “{existing.name}”. {existing.name !== mfr.trim() && <button type="button" className="link-btn" onClick={() => setMfr(existing.name)}>Use that spelling</button>}</> : mfr.trim() ? "A new manufacturer folder will be created." : undefined}>
          {(p) => <><input {...p} list={listId} value={mfr} onChange={(e) => setMfr(e.target.value)} autoComplete="off" />
            <datalist id={listId}>{folders.map((f) => <option key={f.key} value={f.name} />)}</datalist></>}
        </Field>
        <Field label="Catalog name" required error={touched ? errs.name : null}>
          {(p) => <input {...p} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Version label" required error={touched ? errs.version : null} hint="For example “2025 price list”.">
          {(p) => <input {...p} value={version} onChange={(e) => setVersion(e.target.value)} />}
        </Field>
        {upload.isPending && <div className="progress-indeterminate" role="status" aria-label="Contacting the server"><span /></div>}
        <ErrorBanner error={upload.error} title="Upload failed.">
          {duplicateId && <div className="mt"><Link className="btn btn-secondary btn-sm" to={`/catalogs/${duplicateId}`} onClick={onClose}>Open existing catalog</Link></div>}
          {err?.uncertain && <p className="small">The server may have received the file. Check the Catalogs list before uploading again.</p>}
        </ErrorBanner>
      </form>
    </Dialog>
  );
}
