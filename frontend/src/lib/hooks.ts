import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

/** Update URL params in place (replace) while dropping empty values. */
export function useParamUpdater() {
  const [params, setParams] = useSearchParams();
  const update = useCallback(
    (patch: Record<string, string | null | undefined>, opts: { push?: boolean } = {}) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(patch)) {
          if (v === null || v === undefined || v === "") next.delete(k);
          else next.set(k, v);
        }
        return next;
      }, { replace: !opts.push });
    },
    [setParams],
  );
  return [params, update] as const;
}

/** Remembers the last element focus and restores nothing itself; <dialog> handles that. */
export function useDocumentTitle(title: string) {
  useEffect(() => { document.title = `${title} · Catalog Quotation`; }, [title]);
}

export function useEscape(active: boolean, onEscape: () => void) {
  const ref = useRef(onEscape);
  ref.current = onEscape;
  useEffect(() => {
    if (!active) return;
    const h = (e: KeyboardEvent) => { if (e.key === "Escape") ref.current(); };
    document.addEventListener("keydown", h);
    return () => document.removeEventListener("keydown", h);
  }, [active]);
}
