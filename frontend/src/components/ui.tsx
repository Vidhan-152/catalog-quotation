import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api/client";
import { statusLabel } from "../lib/manufacturer";

// ---- Buttons ---------------------------------------------------------------
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; busy?: boolean; small?: boolean };
export function Button({ variant = "secondary", busy, small, className = "", children, disabled, type = "button", ...rest }: BtnProps) {
  return (
    <button type={type} className={`btn btn-${variant}${small ? " btn-sm" : ""} ${className}`} disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
      {busy && <span className="spinner" aria-hidden="true" />}
      {children}
    </button>
  );
}
export function LinkButton({ to, variant = "secondary", small, children, ...rest }: { to: string; variant?: "primary" | "secondary" | "ghost"; small?: boolean; children: ReactNode } & Omit<React.ComponentProps<typeof Link>, "to">) {
  return <Link to={to} className={`btn btn-${variant}${small ? " btn-sm" : ""}`} {...rest}>{children}</Link>;
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return <div className="state state-loading" role="status"><span className="spinner" aria-hidden="true" />{label}</div>;
}

// ---- Badges ----------------------------------------------------------------
export function Badge({ tone = "gray", children }: { tone?: "gray" | "blue" | "green" | "amber" | "red"; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}
export function CatalogStatusBadge({ status }: { status: string }) {
  const tone = status === "failed" ? "red" : status === "indexed" ? "green" : status === "validating" ? "blue" : "amber";
  return <Badge tone={tone}>{statusLabel(status)}</Badge>;
}
export function QuotationStatusBadge({ status }: { status: string }) {
  return <Badge tone={status === "confirmed" ? "green" : "amber"}>{status === "confirmed" ? "Confirmed" : "Draft"}</Badge>;
}

// ---- Errors / empty ---------------------------------------------------------
export function describeError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "llm_unavailable") return "The language model (Ollama) is not reachable, so the order cannot be understood right now. Start Ollama and retry, or build a quotation manually from Search.";
    if (err.code === "llm_bad_response") return "The language model returned an answer the server could not use. Retry, or rephrase the order with simpler lines.";
    if (err.code === "embedding_model_mismatch") return err.message;
    return err.message;
  }
  return err instanceof Error ? err.message : "Something went wrong.";
}

export function ErrorBanner({ error, onRetry, title, children }: { error: unknown; onRetry?: () => void; title?: string; children?: ReactNode }) {
  if (!error) return null;
  const api = error instanceof ApiError ? error : null;
  const extras: string[] = [];
  if (api?.details) {
    const d = api.details as Record<string, unknown>;
    if (Array.isArray(d.lines_missing_gst)) extras.push(`Lines missing a GST rate: ${(d.lines_missing_gst as number[]).join(", ")}.`);
    if (Array.isArray(d.missing)) extras.push(`Missing: ${(d.missing as string[]).join(", ")}.`);
    if (typeof d.status === "string") extras.push(`Catalog status: ${d.status}.`);
    if (Array.isArray(d.issues)) for (const i of api.issues) extras.push(`${i.field.filter((f) => f !== "body").join(".") || "request"}: ${i.message}`);
  }
  return (
    <div className="banner banner-error" role="alert">
      <div className="banner-body">
        {title && <strong>{title} </strong>}
        <span>{describeError(error)}</span>
        {extras.length > 0 && <ul className="banner-list">{extras.map((e, i) => <li key={i}>{e}</li>)}</ul>}
        {children}
        {api?.requestId && <div className="muted small">Request ID: <code>{api.requestId}</code> <CopyButton text={api.requestId} /></div>}
      </div>
      {onRetry && <Button small onClick={onRetry}>Retry</Button>}
    </div>
  );
}
export function Banner({ tone = "info", children }: { tone?: "info" | "warn" | "success"; children: ReactNode }) {
  return <div className={`banner banner-${tone}`} role={tone === "warn" ? "alert" : "status"}><div className="banner-body">{children}</div></div>;
}
export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="state state-empty"><h3>{title}</h3>{children && <p>{children}</p>}{action}</div>;
}

export function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="link-btn" onClick={async () => { try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* clipboard blocked */ } }}>
      {done ? "Copied" : "Copy"}
    </button>
  );
}

// ---- Form fields -----------------------------------------------------------
export function Field({ label, error, hint, children, htmlFor, required }: { label: string; error?: string | null; hint?: ReactNode; children: (p: { id: string; "aria-invalid"?: boolean; "aria-describedby"?: string }) => ReactNode; htmlFor?: string; required?: boolean }) {
  const auto = useId();
  const id = htmlFor ?? auto;
  const descId = `${id}-desc`;
  return (
    <div className={`field${error ? " field-error" : ""}`}>
      <label htmlFor={id}>{label}{required && <span className="req" aria-hidden="true"> *</span>}</label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": error || hint ? descId : undefined })}
      {(error || hint) && <div id={descId} className={error ? "field-msg err" : "field-msg"}>{error ?? hint}</div>}
    </div>
  );
}

// ---- Dialog (native <dialog>: focus trap, Esc, and focus restoration) --------
export function Dialog({ open, onClose, title, children, footer, wide, dismissable = true }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean; dismissable?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      className={`dialog${wide ? " dialog-wide" : ""}`}
      aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); if (dismissable) onClose(); }}
      onClick={(e) => { if (dismissable && e.target === ref.current) onClose(); }}
    >
      {open && (
        <div className="dialog-inner">
          <header className="dialog-head">
            <h2 id={titleId}>{title}</h2>
            {dismissable && <button type="button" className="icon-btn" aria-label="Close dialog" onClick={onClose}>×</button>}
          </header>
          <div className="dialog-body">{children}</div>
          {footer && <footer className="dialog-foot">{footer}</footer>}
        </div>
      )}
    </dialog>
  );
}

// ---- Toasts ---------------------------------------------------------------
interface Toast { id: number; text: string; tone: "success" | "error" }
const ToastCtx = createContext<(text: string, tone?: Toast["tone"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, tone: Toast["tone"] = "success") => {
    const id = Date.now() + Math.random();
    setItems((s) => [...s, { id, text, tone }]);
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite" aria-atomic="false">
        {items.map((t) => <div key={t.id} className={`toast toast-${t.tone}`}>{t.text}</div>)}
      </div>
    </ToastCtx.Provider>
  );
}

// ---- Layout bits ------------------------------------------------------------
export function PageHeader({ crumbs, title, actions, subtitle }: { crumbs?: { label: string; to?: string }[]; title: ReactNode; actions?: ReactNode; subtitle?: ReactNode }) {
  return (
    <div className="page-head">
      {crumbs && crumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="crumbs">
          <ol>
            {crumbs.map((c, i) => (
              <li key={i}>{c.to && i < crumbs.length - 1 ? <Link to={c.to}>{c.label}</Link> : <span aria-current={i === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>}</li>
            ))}
          </ol>
        </nav>
      )}
      <div className="page-title-row">
        <div className="page-title"><h1>{title}</h1>{subtitle && <div className="muted">{subtitle}</div>}</div>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function SegmentedTriState({ label, value, onChange }: { label: string; value: "" | "true" | "false"; onChange: (v: "" | "true" | "false") => void }) {
  const id = useId();
  return (
    <div className="field field-inline">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as "" | "true" | "false")}>
        <option value="">Any</option>
        <option value="true">Yes</option>
        <option value="false">No</option>
      </select>
    </div>
  );
}

export function KeyValue({ rows }: { rows: [string, ReactNode][] }) {
  return <dl className="kv">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
