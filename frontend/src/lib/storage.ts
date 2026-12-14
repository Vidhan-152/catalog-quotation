// Versioned browser-local storage. Everything read back is validated; bad data is dropped.
// Never store: customer details, GSTINs, raw order text, uploads, or match payloads.
const PREFIX = "cq:v1:";

function read<T>(key: string, validate: (v: unknown) => T | null, fallback: T): T {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    if (raw === null) return fallback;
    return validate(JSON.parse(raw)) ?? fallback;
  } catch {
    return fallback;
  }
}
function write(key: string, value: unknown) {
  try { localStorage.setItem(PREFIX + key, JSON.stringify(value)); } catch { /* storage unavailable or full */ }
}
export function removeKey(key: string) {
  try { localStorage.removeItem(PREFIX + key); } catch { /* ignore */ }
}
export function resetAllPreferences() {
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(PREFIX) && k !== PREFIX + THEME_KEY).forEach((k) => localStorage.removeItem(k));
  } catch { /* ignore */ }
}

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown, allowed?: readonly string[]) =>
  typeof v === "string" && (!allowed || allowed.includes(v)) ? v : undefined;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const isUuid = (v: unknown): v is string => typeof v === "string" && UUID.test(v);

// ---- Preferences -----------------------------------------------------------
export interface Prefs {
  pageSize: number;
  density: "comfortable" | "compact";
  rememberSearches: boolean;
}
export const DEFAULT_PREFS: Prefs = { pageSize: 50, density: "comfortable", rememberSearches: true };
export function loadPrefs(): Prefs {
  return read<Prefs>("prefs", (v) => {
    if (!isObj(v)) return null;
    const ps = typeof v.pageSize === "number" && v.pageSize >= 1 && v.pageSize <= 200 ? Math.floor(v.pageSize) : DEFAULT_PREFS.pageSize;
    return {
      pageSize: ps,
      density: v.density === "compact" ? "compact" : "comfortable",
      rememberSearches: typeof v.rememberSearches === "boolean" ? v.rememberSearches : true,
    };
  }, DEFAULT_PREFS);
}
export const savePrefs = (p: Prefs) => write("prefs", p);

// ---- Generic remembered object (validated by caller-provided picker) -------
export function loadObject<T extends Record<string, string>>(key: string, fields: Record<keyof T, readonly string[] | null>): Partial<T> {
  return read<Partial<T>>(key, (v) => {
    if (!isObj(v)) return null;
    const out: Record<string, string> = {};
    for (const [f, allowed] of Object.entries(fields) as [string, readonly string[] | null][]) {
      const s = str(v[f], allowed ?? undefined);
      if (s !== undefined && s.length <= 200) out[f] = s;
    }
    return out as Partial<T>;
  }, {});
}
export const saveObject = (key: string, value: Record<string, string>) => write(key, value);

// ---- Recent ids ------------------------------------------------------------
const MAX_RECENT = 6;
export function loadRecentIds(kind: "catalogs" | "quotations"): string[] {
  return read<string[]>(`recent.${kind}`, (v) => (Array.isArray(v) ? v.filter(isUuid).slice(0, MAX_RECENT) : null), []);
}
export function pushRecentId(kind: "catalogs" | "quotations", id: string) {
  const next = [id, ...loadRecentIds(kind).filter((x) => x !== id)].slice(0, MAX_RECENT);
  write(`recent.${kind}`, next);
}
export const clearRecentIds = (kind: "catalogs" | "quotations") => removeKey(`recent.${kind}`);

// ---- Last folder -----------------------------------------------------------
export const loadLastFolder = (): string | null => read<string | null>("lastFolder", (v) => (typeof v === "string" && v.length < 200 ? v : null), null);
export const saveLastFolder = (k: string) => write("lastFolder", k);

// ---- Recent searches -------------------------------------------------------
export interface RecentSearch {
  tab: "products" | "passages";
  q: string;
  catalog?: string;
  manufacturer?: string;
}
const MAX_SEARCHES = 10;
export function loadRecentSearches(): RecentSearch[] {
  return read<RecentSearch[]>("recent.searches", (v) => {
    if (!Array.isArray(v)) return null;
    return v.flatMap((r): RecentSearch[] => {
      if (!isObj(r) || (r.tab !== "products" && r.tab !== "passages") || typeof r.q !== "string" || r.q.length < 2 || r.q.length > 300) return [];
      return [{
        tab: r.tab, q: r.q,
        catalog: isUuid(r.catalog) ? r.catalog : undefined,
        manufacturer: typeof r.manufacturer === "string" && r.manufacturer.length < 200 ? r.manufacturer : undefined,
      }];
    }).slice(0, MAX_SEARCHES);
  }, []);
}
export function pushRecentSearch(s: RecentSearch) {
  const same = (a: RecentSearch) => a.tab === s.tab && a.q === s.q && a.catalog === s.catalog && a.manufacturer === s.manufacturer;
  write("recent.searches", [s, ...loadRecentSearches().filter((a) => !same(a))].slice(0, MAX_SEARCHES));
}
export const clearRecentSearches = () => removeKey("recent.searches");
export { isUuid };

// ---- Theme (kept when preferences are reset; index.html reads the same key) ----
export const THEME_KEY = "theme";
export const MODES = ["light", "dark", "system"] as const;
export const ACCENTS = ["indigo", "teal", "amber", "rose"] as const;
export type Mode = (typeof MODES)[number];
export type Accent = (typeof ACCENTS)[number];
export interface ThemePref { mode: Mode; accent: Accent }
export const DEFAULT_THEME: ThemePref = { mode: "light", accent: "indigo" };
export function loadTheme(): ThemePref {
  return read<ThemePref>(THEME_KEY, (v) => {
    if (!isObj(v)) return null;
    return {
      mode: (MODES as readonly string[]).includes(v.mode as string) ? (v.mode as Mode) : DEFAULT_THEME.mode,
      accent: (ACCENTS as readonly string[]).includes(v.accent as string) ? (v.accent as Accent) : DEFAULT_THEME.accent,
    };
  }, DEFAULT_THEME);
}
export const saveTheme = (t: ThemePref) => write(THEME_KEY, t);
