import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { MatchedOrder, ParsedOrder, Product } from "../api/types";
import { useCatalogs } from "../api/queries";
import type { Catalog } from "../api/types";

// ---- Inspector slot -----------------------------------------------------------
interface ShellCtx {
  inspectorEl: HTMLElement | null;
  setHasInspector: (v: boolean) => void;
  inspectorOpen: boolean;
  setInspectorOpen: (v: boolean) => void;
}
export const ShellContext = createContext<ShellCtx>({ inspectorEl: null, setHasInspector: () => {}, inspectorOpen: false, setInspectorOpen: () => {} });

/** Renders its children into the right-hand inspector of the shell. */
export function Inspector({ title, children }: { title: string; children: ReactNode }) {
  const { inspectorEl, setHasInspector, setInspectorOpen } = useContext(ShellContext);
  useEffect(() => { setHasInspector(true); return () => { setHasInspector(false); setInspectorOpen(false); }; }, [setHasInspector, setInspectorOpen]);
  if (!inspectorEl) return null;
  return createPortal(<section aria-label={title}><h2 className="inspector-title">{title}</h2>{children}</section>, inspectorEl);
}

/** Opens the details drawer (needed on screens too narrow to dock the inspector). */
export function useOpenInspector() {
  const { setInspectorOpen } = useContext(ShellContext);
  return useCallback(() => setInspectorOpen(true), [setInspectorOpen]);
}

// ---- Catalog lookup (id -> catalog) ---------------------------------------------
export function useCatalogLookup() {
  const q = useCatalogs();
  const byId = useMemo(() => new Map((q.data ?? []).map((c) => [c.id, c] as const)), [q.data]);
  const label = useCallback((id: string) => { const c = byId.get(id); return c ? `${c.catalog_name} · ${c.version_label}` : "Unknown catalog"; }, [byId]);
  return { byId, label, ...q } as { byId: Map<string, Catalog>; label: (id: string) => string } & typeof q;
}

// ---- Quote basket (in memory only) ------------------------------------------------
export interface BasketLine { key: string; product: Product; manufacturer: string; quantity: string; unit: string }
interface BasketCtx {
  lines: BasketLine[];
  add: (product: Product, manufacturer: string) => boolean;
  update: (key: string, patch: Partial<Pick<BasketLine, "quantity" | "unit">>) => void;
  remove: (key: string) => void;
  clear: () => void;
  open: boolean;
  setOpen: (v: boolean) => void;
}
const BasketContext = createContext<BasketCtx | null>(null);
export function BasketProvider({ children }: { children: ReactNode }) {
  const [lines, setLines] = useState<BasketLine[]>([]);
  const [open, setOpen] = useState(false);
  const add = useCallback((product: Product, manufacturer: string) => {
    let added = true;
    setLines((cur) => {
      if (cur.some((l) => l.product.id === product.id)) { added = false; return cur; }
      return [...cur, { key: product.id, product, manufacturer, quantity: "", unit: product.unit ?? "" }];
    });
    return added;
  }, []);
  const value = useMemo<BasketCtx>(() => ({
    lines, add, open, setOpen,
    update: (key, patch) => setLines((cur) => cur.map((l) => (l.key === key ? { ...l, ...patch } : l))),
    remove: (key) => setLines((cur) => cur.filter((l) => l.key !== key)),
    clear: () => setLines([]),
  }), [lines, add, open]);
  return <BasketContext.Provider value={value}>{children}</BasketContext.Provider>;
}
export function useBasket() { const c = useContext(BasketContext); if (!c) throw new Error("BasketProvider missing"); return c; }

// ---- Order-to-quote session (in memory only; raw order text is never persisted) ----
export interface RowState {
  /** "pending" = unresolved, "exclude" = left out, otherwise the chosen product id. */
  choice: string;
  manual?: { product: Product; manufacturer: string };
  quantity: string;
  unit: string;
}
export interface OrderSession {
  text: string;
  parsed: { text: string; data: ParsedOrder } | null;
  matched: { text: string; data: MatchedOrder } | null;
  rows: RowState[];
}
const OrderCtx = createContext<[OrderSession, (p: Partial<OrderSession>) => void] | null>(null);
export function OrderSessionProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<OrderSession>({ text: "", parsed: null, matched: null, rows: [] });
  const patch = useCallback((p: Partial<OrderSession>) => setS((cur) => ({ ...cur, ...p })), []);
  return <OrderCtx.Provider value={[s, patch]}>{children}</OrderCtx.Provider>;
}
export function useOrderSession() { const c = useContext(OrderCtx); if (!c) throw new Error("OrderSessionProvider missing"); return c; }
