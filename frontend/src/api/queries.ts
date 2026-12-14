import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { api } from "./endpoints";
import { ApiError } from "./client";
import type * as T from "./types";
import { isProcessing } from "../lib/manufacturer";

export const keys = {
  catalogs: ["catalogs"] as const,
  catalog: (id: string) => ["catalog", id] as const,
  products: (id: string, p: T.ProductListParams) => ["products", id, p] as const,
  productsOf: (id: string) => ["products", id] as const,
  product: (id: string) => ["product", id] as const,
  searchProducts: (p: T.SearchParams) => ["search", "products", p] as const,
  searchPages: (p: Omit<T.SearchParams, "manufacturer">) => ["search", "pages", p] as const,
  quotations: ["quotations"] as const,
  quotation: (id: string) => ["quotation", id] as const,
};

// Never auto-retry mutations; reads retry once except for 4xx.
export const retryRead = (count: number, err: unknown) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 1;

export const useCatalogs = () =>
  useQuery({ queryKey: keys.catalogs, queryFn: ({ signal }) => api.listCatalogs(signal), retry: retryRead });

/** Polls every 3 s only while the PDF is still being processed. */
export const useCatalog = (id: string | undefined) =>
  useQuery({
    queryKey: keys.catalog(id ?? ""),
    queryFn: ({ signal }) => api.getCatalog(id!, signal),
    enabled: !!id,
    retry: retryRead,
    refetchInterval: (q) => (q.state.data && isProcessing(q.state.data.status) ? 3000 : false),
  });

export const useProducts = (id: string | undefined, p: T.ProductListParams, enabled = true) =>
  useQuery({
    queryKey: keys.products(id ?? "", p),
    queryFn: ({ signal }) => api.listProducts(id!, p, signal),
    enabled: !!id && enabled,
    placeholderData: keepPreviousData,
    retry: retryRead,
  });

export const useProduct = (id: string | undefined) =>
  useQuery({ queryKey: keys.product(id ?? ""), queryFn: ({ signal }) => api.getProduct(id!, signal), enabled: !!id, retry: retryRead });

export const useQuotations = () =>
  useQuery({ queryKey: keys.quotations, queryFn: ({ signal }) => api.listQuotations(signal), retry: retryRead });

export const useQuotation = (id: string | undefined) =>
  useQuery({ queryKey: keys.quotation(id ?? ""), queryFn: ({ signal }) => api.getQuotation(id!, signal), enabled: !!id, retry: retryRead });

// ---- Cache reconciliation ---------------------------------------------------
export function invalidateCatalogData(qc: QueryClient, catalogId?: string) {
  qc.invalidateQueries({ queryKey: keys.catalogs });
  if (catalogId) {
    qc.invalidateQueries({ queryKey: keys.catalog(catalogId) });
    qc.invalidateQueries({ queryKey: keys.productsOf(catalogId) });
  } else {
    qc.invalidateQueries({ queryKey: ["catalog"] });
    qc.invalidateQueries({ queryKey: ["products"] });
  }
  qc.invalidateQueries({ queryKey: ["search"] });
}
/** The returned product is canonical for its own query; lists and counts refetch. */
export function applyProduct(qc: QueryClient, p: T.Product) {
  qc.setQueryData(keys.product(p.id), p);
  invalidateCatalogData(qc, p.catalog_id);
}
export function applyQuotation(qc: QueryClient, q: T.Quotation, opts: { history?: boolean } = {}) {
  qc.setQueryData(keys.quotation(q.id), q);
  if (opts.history !== false) qc.invalidateQueries({ queryKey: keys.quotations });
}

// ---- Mutations --------------------------------------------------------------
export function useUploadCatalog() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.uploadCatalog,
    retry: false,
    onSuccess: (c) => { qc.setQueryData(keys.catalog(c.id), undefined); invalidateCatalogData(qc); },
  });
}
export function useVerifyClean(catalogId: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.verifyClean(catalogId), retry: false, onSettled: () => { invalidateCatalogData(qc, catalogId); qc.invalidateQueries({ queryKey: ["product"] }); } });
}
export function useIndexCatalog(catalogId: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.indexCatalog(catalogId), retry: false, onSettled: () => { invalidateCatalogData(qc, catalogId); qc.invalidateQueries({ queryKey: ["product"] }); } });
}
export function usePatchProduct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (v: { id: string; body: T.ProductPatch }) => api.patchProduct(v.id, v.body), retry: false, onSuccess: (p) => applyProduct(qc, p) });
}
export function useVerifyProduct() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: string) => api.verifyProduct(id), retry: false, onSuccess: (p) => applyProduct(qc, p) });
}
export function useCreateQuotation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.createQuotation, retry: false, onSuccess: (q) => applyQuotation(qc, q) });
}
export function usePatchQuotation(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (b: T.QuotationPatch) => api.patchQuotation(id, b), retry: false, onSuccess: (q) => applyQuotation(qc, q) });
}
export function useAddLine(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (l: T.LineIn) => api.addLine(id, l), retry: false, onSuccess: (q) => applyQuotation(qc, q, { history: false }) });
}
export function usePatchLine(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (v: { lineId: string; body: T.LinePatch }) => api.patchLine(id, v.lineId, v.body), retry: false, onSuccess: (q) => applyQuotation(qc, q, { history: false }) });
}
export function useDeleteLine(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (lineId: string) => api.deleteLine(id, lineId), retry: false, onSuccess: (q) => applyQuotation(qc, q, { history: false }) });
}
export function useConfirmQuotation(id: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: () => api.confirmQuotation(id), retry: false, onSuccess: (q) => applyQuotation(qc, q) });
}
