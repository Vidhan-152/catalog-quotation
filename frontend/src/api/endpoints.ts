// The 22 application endpoints, in the order of the spec table.
import { getBlob, getJson, qs, sendForm, sendJson } from "./client";
import type * as T from "./types";

const enc = encodeURIComponent;

export const api = {
  // Catalogs
  listCatalogs: (signal?: AbortSignal) => getJson<T.Catalog[]>("/catalogs", signal), // 1
  uploadCatalog: (f: { file: File; manufacturer_name: string; catalog_name: string; version_label: string }) => { // 2
    const form = new FormData();
    form.append("file", f.file);
    form.append("manufacturer_name", f.manufacturer_name);
    form.append("catalog_name", f.catalog_name);
    form.append("version_label", f.version_label);
    return sendForm<T.Catalog>("/catalogs", form);
  },
  getCatalog: (id: string, signal?: AbortSignal) => getJson<T.CatalogDetail>(`/catalogs/${enc(id)}`, signal), // 3
  listProducts: (id: string, p: T.ProductListParams, signal?: AbortSignal) => // 4
    getJson<T.Product[]>(`/catalogs/${enc(id)}/products${qs({ ...p })}`, signal),
  verifyClean: (id: string) => sendJson<T.VerifyCleanOut>("POST", `/catalogs/${enc(id)}/products/verify-clean`), // 5
  // Products
  getProduct: (id: string, signal?: AbortSignal) => getJson<T.Product>(`/products/${enc(id)}`, signal), // 6
  patchProduct: (id: string, body: T.ProductPatch) => sendJson<T.Product>("PATCH", `/products/${enc(id)}`, body), // 7
  verifyProduct: (id: string) => sendJson<T.Product>("POST", `/products/${enc(id)}/verify`), // 8
  // Search
  indexCatalog: (id: string) => sendJson<T.IndexResult>("POST", `/catalogs/${enc(id)}/index`), // 9
  searchProducts: (p: T.SearchParams, signal?: AbortSignal) => getJson<T.ProductHit[]>(`/search/products${qs({ ...p })}`, signal), // 10
  searchPages: (p: Omit<T.SearchParams, "manufacturer">, signal?: AbortSignal) => getJson<T.PageHit[]>(`/search/pages${qs({ ...p })}`, signal), // 11
  // Orders
  parseOrder: (text: string) => sendJson<T.ParsedOrder>("POST", "/orders/parse", { text }), // 12
  matchOrder: (text: string) => sendJson<T.MatchedOrder>("POST", "/orders/match", { text }), // 13
  // Quotations
  listQuotations: (signal?: AbortSignal) => getJson<T.QuotationSummary[]>("/quotations", signal), // 14
  createQuotation: (b: T.QuotationCreate) => sendJson<T.Quotation>("POST", "/quotations", b), // 15
  getQuotation: (id: string, signal?: AbortSignal) => getJson<T.Quotation>(`/quotations/${enc(id)}`, signal), // 16
  patchQuotation: (id: string, b: T.QuotationPatch) => sendJson<T.Quotation>("PATCH", `/quotations/${enc(id)}`, b), // 17
  addLine: (id: string, l: T.LineIn) => sendJson<T.Quotation>("POST", `/quotations/${enc(id)}/lines`, l), // 18
  patchLine: (id: string, lineId: string, b: T.LinePatch) => sendJson<T.Quotation>("PATCH", `/quotations/${enc(id)}/lines/${enc(lineId)}`, b), // 19
  deleteLine: (id: string, lineId: string) => sendJson<T.Quotation>("DELETE", `/quotations/${enc(id)}/lines/${enc(lineId)}`), // 20
  confirmQuotation: (id: string) => sendJson<T.Quotation>("POST", `/quotations/${enc(id)}/confirm`), // 21
  downloadExcel: (id: string) => getBlob(`/quotations/${enc(id)}/excel`), // 22
};
