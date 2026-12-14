/** Format a Decimal string as INR with Indian digit grouping, without going through floats. */
export function formatInr(value: string | null | undefined, opts: { symbol?: boolean } = {}): string {
  if (value === null || value === undefined || value === "") return "—";
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!m) return value;
  const [, sign, int, frac = ""] = m;
  const last3 = int.slice(-3);
  const rest = int.slice(0, -3);
  const grouped = rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + last3 : last3;
  const decimals = (frac + "00").slice(0, 2);
  const symbol = opts.symbol === false ? "" : "₹";
  return `${sign}${symbol}${grouped}.${decimals}`;
}

/** Strip pointless trailing zeros for quantities such as "10.000". */
export function formatQty(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return value.includes(".") ? value.replace(/\.?0+$/, "") || "0" : value;
}

/** GST: null is "not set", 0 is a real zero rate. */
export function formatGst(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "Not set";
  return `${formatQty(value)}%`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
/** YYYY-MM-DD of a timestamp in local time, for date-range filters. */
export function localDay(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function formatScore(score: number): string {
  return score.toFixed(2);
}

export function specsSummary(specs: Record<string, unknown>, max = 3): string {
  const entries = Object.entries(specs ?? {});
  if (!entries.length) return "—";
  const shown = entries.slice(0, max).map(([k, v]) => `${k}: ${displaySpecValue(v)}`);
  return shown.join(" · ") + (entries.length > max ? ` · +${entries.length - max} more` : "");
}
export function displaySpecValue(v: unknown): string {
  if (v === null || v === undefined) return "";
  return typeof v === "string" ? v : typeof v === "number" || typeof v === "boolean" ? String(v) : JSON.stringify(v);
}
