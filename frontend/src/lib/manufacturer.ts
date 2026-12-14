import type { Catalog } from "../api/types";

/** Trim, collapse whitespace, case-insensitive. */
export function normalizeManufacturer(name: string): string {
  return name.trim().replace(/\s+/g, " ").toLowerCase();
}
/** URL-safe folder key (the router decodes it back to the normalized key). */
export function folderKey(name: string): string {
  return normalizeManufacturer(name);
}

export interface Folder { key: string; name: string; catalogs: Catalog[] }

/** Group in server order; the displayed spelling comes from the first returned catalog. */
export function groupFolders(catalogs: Catalog[]): Folder[] {
  const map = new Map<string, Folder>();
  for (const c of catalogs) {
    const key = normalizeManufacturer(c.manufacturer_name);
    const existing = map.get(key);
    if (existing) existing.catalogs.push(c);
    else map.set(key, { key, name: c.manufacturer_name.trim().replace(/\s+/g, " "), catalogs: [c] });
  }
  return [...map.values()];
}

const STATUS_LABEL: Record<string, string> = {
  uploaded: "Uploaded",
  processing: "Processing",
  extracting: "Extracting products",
  validating: "Ready for review",
  indexed: "Indexed",
  failed: "Failed",
};
export const statusLabel = (s: string) => STATUS_LABEL[s] ?? s;
export const isProcessing = (s: string) => s === "uploaded" || s === "processing" || s === "extracting";
const STATUS_ORDER = ["failed", "uploaded", "processing", "extracting", "validating", "indexed"];
export const statusRank = (s: string) => STATUS_ORDER.indexOf(s);
