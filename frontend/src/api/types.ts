// Types mirror backend/app/schemas/*. Decimals are strings on the wire.
export type CatalogStatus = "uploaded" | "processing" | "extracting" | "validating" | "indexed" | "failed";

export interface Catalog {
  id: string;
  manufacturer_name: string;
  catalog_name: string;
  version_label: string;
  original_filename: string;
  status: CatalogStatus;
  page_count: number | null;
  error_message: string | null;
}
export interface CatalogDetail extends Catalog {
  product_count: number;
  needs_review_count: number;
  verified_count: number;
  unparsed_price_pages: number[];
}
export interface VerifyCleanOut { verified: number }
export interface IndexResult { products: number; passages: number }

export interface Product {
  id: string;
  catalog_id: string;
  reference: string | null;
  family: string | null;
  section: string | null;
  name: string | null;
  full_name: string;
  specs: Record<string, unknown>;
  unit: string | null;
  mrp: string | null;
  gst_rate: string | null;
  source_page: number;
  source_text: string;
  needs_review: boolean;
  review_reason: string | null;
  verified: boolean;
  created_at: string;
  updated_at: string;
}
export interface ProductPatch {
  reference?: string | null;
  family?: string | null;
  section?: string | null;
  name?: string | null;
  unit?: string | null;
  specs?: Record<string, string>;
  mrp?: string | null;
  gst_rate?: string | null;
}
export interface ProductListParams {
  page: number;
  page_size: number;
  needs_review?: boolean;
  verified?: boolean;
}

export interface ProductHit { product: Product; score: number; match_type: "exact" | "semantic" }
export interface PageHit { catalog_id: string; page_number: number; score: number; text: string }
export interface SearchParams {
  q: string;
  top_k?: number;
  catalog_id?: string;
  manufacturer?: string;
  min_score?: number;
}

export interface ParsedOrderItem {
  description: string;
  quantity: string | null;
  unit: string | null;
  manufacturer: string | null;
  reference: string | null;
  specs: Record<string, string>;
  issues: string[];
}
export interface ParsedOrder { items: ParsedOrderItem[]; questions: string[]; warnings: string[] }
export type MatchStatus = "exact" | "single" | "choose" | "partial" | "none";
export interface Candidate {
  product: Product;
  manufacturer: string;
  score: number;
  match_type: "exact" | "semantic";
  reasons: string[];
  mismatches: string[];
}
export interface ItemMatch {
  item: ParsedOrderItem;
  status: MatchStatus;
  selected_product_id: string | null;
  candidates: Candidate[];
}
export interface MatchedOrder { items: ItemMatch[]; questions: string[]; warnings: string[] }

export type QuotationStatus = "draft" | "confirmed";
export type SupplyType = "intra_state" | "inter_state";
export interface LineIn { product_id: string; quantity: string; unit?: string | null }
export interface QuotationCreate {
  customer_name: string;
  customer_address?: string | null;
  customer_gstin?: string | null;
  supply_type?: SupplyType;
  discount_percent?: string;
  lines: LineIn[];
}
export interface QuotationPatch {
  customer_name?: string;
  customer_address?: string | null;
  customer_gstin?: string | null;
  supply_type?: SupplyType;
  valid_until?: string | null;
  terms?: string | null;
  discount_percent?: string;
  additional_charges?: string;
  additional_charges_gst_rate?: string;
}
export interface LinePatch { quantity?: string; unit?: string | null; gst_rate?: string | null }
export interface QuotationLine {
  id: string;
  line_no: number;
  product_id: string | null;
  reference: string;
  description: string;
  manufacturer: string;
  source: string;
  source_page: number;
  unit: string | null;
  quantity: string;
  unit_price: string;
  gst_rate: string | null;
  amount: string;
  discount: string;
  taxable: string;
  cgst: string;
  sgst: string;
  igst: string;
  total: string;
}
export interface Totals {
  subtotal: string;
  discount_percent: string;
  discount_amount: string;
  additional_charges: string;
  taxable_total: string;
  cgst: string;
  sgst: string;
  igst: string;
  total_before_round_off: string;
  round_off: string;
  grand_total: string;
}
export interface Quotation {
  id: string;
  number: string | null;
  status: QuotationStatus;
  supply_type: SupplyType;
  customer_name: string;
  customer_address: string | null;
  customer_gstin: string | null;
  valid_until: string | null;
  terms: string | null;
  additional_charges: string;
  additional_charges_gst_rate: string;
  confirmed_at: string | null;
  created_at: string;
  lines: QuotationLine[];
  totals: Totals;
  warnings: string[];
}
export interface QuotationSummary {
  id: string;
  number: string | null;
  status: QuotationStatus;
  customer_name: string;
  created_at: string;
}
