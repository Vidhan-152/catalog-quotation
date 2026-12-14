import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { ACCENTS, MODES, loadTheme, saveTheme, type Accent, type Mode, type ThemePref } from "../lib/storage";

const MODE_LABEL: Record<Mode, string> = { light: "Light", dark: "Dark", system: "System" };
const ACCENT_LABEL: Record<Accent, string> = { indigo: "Indigo", teal: "Teal", amber: "Amber", rose: "Rose" };
const ACCENT_COLOR: Record<Accent, string> = { indigo: "#4f46e5", teal: "#0f766e", amber: "#c2410c", rose: "#be123c" };

interface ThemeCtx { theme: ThemePref; setMode: (m: Mode) => void; setAccent: (a: Accent) => void }
const Ctx = createContext<ThemeCtx>({ theme: { mode: "light", accent: "indigo" }, setMode: () => {}, setAccent: () => {} });
export const useTheme = () => useContext(Ctx);

const prefersDark = () => typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;

function apply(t: ThemePref) {
  const dark = t.mode === "dark" || (t.mode === "system" && prefersDark());
  const root = document.documentElement;
  root.dataset.mode = dark ? "dark" : "light";
  root.dataset.accent = t.accent;
  root.style.colorScheme = dark ? "dark" : "light";
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<ThemePref>(loadTheme);

  useEffect(() => {
    apply(theme);
    saveTheme(theme);
    if (theme.mode !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => apply(theme);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [theme]);

  const setMode = useCallback((mode: Mode) => setTheme((t) => ({ ...t, mode })), []);
  const setAccent = useCallback((accent: Accent) => setTheme((t) => ({ ...t, accent })), []);
  const value = useMemo(() => ({ theme, setMode, setAccent }), [theme, setMode, setAccent]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Top-bar button + popover for choosing light/dark/system and the accent colour. */
export function ThemeMenu() {
  const { theme, setMode, setAccent } = useTheme();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); btn.current?.focus(); } };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  return (
    <div className="theme-menu" ref={wrap}>
      <button ref={btn} type="button" className="btn btn-secondary" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(!open)}>
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" /><path d="M8 1.75a6.25 6.25 0 0 1 0 12.5z" fill="currentColor" /></svg><span className="hide-sm">Theme</span>
      </button>
      {open && (
        <div className="popover" role="dialog" aria-label="Appearance">
          <fieldset>
            <legend className="popover-label">Mode</legend>
            <div className="seg">
              {MODES.map((m) => (
                <label key={m}><input type="radio" name="theme-mode" checked={theme.mode === m} onChange={() => setMode(m)} /><span>{MODE_LABEL[m]}</span></label>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend className="popover-label">Accent colour</legend>
            <div className="swatches">
              {ACCENTS.map((a) => (
                <label key={a}>
                  <input type="radio" name="theme-accent" checked={theme.accent === a} onChange={() => setAccent(a)} aria-label={ACCENT_LABEL[a]} />
                  <span className="sw" style={{ "--sw": ACCENT_COLOR[a] } as CSSProperties} aria-hidden="true" />
                  <span className="sw-name">{ACCENT_LABEL[a]}</span>
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      )}
    </div>
  );
}
