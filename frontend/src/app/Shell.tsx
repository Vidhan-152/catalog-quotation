import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { ShellContext, useBasket, useCatalogLookup } from "./context";
import { groupFolders, folderKey } from "../lib/manufacturer";
import { useCatalogs } from "../api/queries";
import { BasketDialog } from "../features/quotations/BasketDialog";
import { resetAllPreferences, saveLastFolder } from "../lib/storage";
import { ThemeMenu } from "./theme";

const NAV = [
  { to: "/catalogs", label: "Catalogs", icon: "▣" },
  { to: "/search", label: "Search", icon: "⌕" },
  { to: "/order", label: "Order to Quote", icon: "✎" },
  { to: "/quotations", label: "Quotations", icon: "☰" },
];

function Sidebar({ onNavigate }: { onNavigate: () => void }) {
  const { data } = useCatalogs();
  const folders = useMemo(() => groupFolders(data ?? []), [data]);
  const loc = useLocation();
  const { folderKey: activeKey } = useParams();
  const [open, setOpen] = useState(true);
  const inCatalogs = loc.pathname.startsWith("/catalogs");
  const { byId } = useCatalogLookup();
  const catalogMatch = /^\/catalogs\/([0-9a-f-]{36})/i.exec(loc.pathname);
  const activeFolder = catalogMatch ? folderKey(byId.get(catalogMatch[1])?.manufacturer_name ?? "") : activeKey ? decodeURIComponent(activeKey) : "";
  return (
    <nav aria-label="Main" className="sidebar-nav">
      <div className="brand"><span className="brand-mark" aria-hidden="true">CQ</span><span className="brand-name">Catalog Quotation</span></div>
      <div className="nav-label">Workspace</div>
      <ul>
        {NAV.map((n) => (
          <li key={n.to}>
            {n.to === "/catalogs" ? (
              <div className="nav-row">
                <NavLink to={n.to} onClick={onNavigate} className={({ isActive }) => `nav-link${isActive || inCatalogs ? " active" : ""}`} end={false}>
                  <span aria-hidden="true" className="nav-icon">{n.icon}</span>{n.label}
                </NavLink>
                <button type="button" className="icon-btn" aria-expanded={open} aria-controls="folder-tree" aria-label={open ? "Collapse manufacturer folders" : "Expand manufacturer folders"} onClick={() => setOpen(!open)}>{open ? "▾" : "▸"}</button>
              </div>
            ) : (
              <NavLink to={n.to} onClick={onNavigate} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}><span aria-hidden="true" className="nav-icon">{n.icon}</span>{n.label}</NavLink>
            )}
            {n.to === "/catalogs" && open && (
              <ul id="folder-tree" className="subtree">
                {folders.length === 0 && <li className="muted small subtree-empty">No manufacturers yet</li>}
                {folders.map((f) => (
                  <li key={f.key}>
                    <NavLink to={`/catalogs/folder/${encodeURIComponent(f.key)}`} onClick={() => { saveLastFolder(f.key); onNavigate(); }} className={`nav-link sub${f.key === activeFolder ? " active" : ""}`}>
                      <span className="truncate">{f.name}</span><span className="count">{f.catalogs.length}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <div className="sidebar-foot">
        <button type="button" className="link-btn" onClick={() => { if (window.confirm("Reset saved filters, sorts, page size and recent items on this device?")) { resetAllPreferences(); window.location.reload(); } }}>Reset saved preferences</button>
      </div>
    </nav>
  );
}

export function Shell() {
  const [navOpen, setNavOpen] = useState(false);
  const [hasInspector, setHasInspector] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [inspectorEl, setInspectorEl] = useState<HTMLElement | null>(null);
  const loc = useLocation();
  const nav = useNavigate();
  const basket = useBasket();
  const menuBtn = useRef<HTMLButtonElement>(null);
  const detailsBtn = useRef<HTMLButtonElement>(null);
  const mainRef = useRef<HTMLElement>(null);

  // Close drawers and reset scroll/focus target on navigation.
  useEffect(() => { setNavOpen(false); setInspectorOpen(false); mainRef.current?.scrollTo?.(0, 0); }, [loc.pathname]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (navOpen) { setNavOpen(false); menuBtn.current?.focus(); }
      else if (inspectorOpen) { setInspectorOpen(false); detailsBtn.current?.focus(); }
    };
    document.addEventListener("keydown", h);
    return () => document.removeEventListener("keydown", h);
  }, [navOpen, inspectorOpen]);

  const ctx = useMemo(() => ({ inspectorEl, setHasInspector, inspectorOpen, setInspectorOpen }), [inspectorEl, inspectorOpen]);

  return (
    <ShellContext.Provider value={ctx}>
      <a href="#main" className="skip-link">Skip to content</a>
      <div className={`app${hasInspector ? " has-inspector" : ""}${navOpen ? " nav-open" : ""}${inspectorOpen ? " inspector-open" : ""}`}>
        <aside className="sidebar" id="sidebar"><Sidebar onNavigate={() => setNavOpen(false)} /></aside>
        {navOpen && <div className="scrim" onClick={() => setNavOpen(false)} aria-hidden="true" />}
        <div className="workspace">
          <header className="topbar">
            <button ref={menuBtn} type="button" className="btn btn-ghost menu-btn" aria-expanded={navOpen} aria-controls="sidebar" onClick={() => setNavOpen(!navOpen)}><span aria-hidden="true">☰</span><span className="hide-sm">Menu</span></button>
            <button type="button" className="btn btn-ghost" aria-label="Go back" onClick={() => nav(-1)}><span aria-hidden="true">←</span><span className="hide-sm">Back</span></button>
            <div className="topbar-spacer" />
            <ThemeMenu />
            <button type="button" className="btn btn-secondary" onClick={() => basket.setOpen(true)}>
              Quote basket{basket.lines.length > 0 && <span className="pill">{basket.lines.length}</span>}
            </button>
            {hasInspector && (
              <button ref={detailsBtn} type="button" className="btn btn-secondary details-btn" aria-expanded={inspectorOpen} aria-controls="inspector" onClick={() => setInspectorOpen(!inspectorOpen)}><span aria-hidden="true">▤</span><span className="hide-sm">Details</span></button>
            )}
          </header>
          <main id="main" ref={mainRef} className="main" tabIndex={-1}><div className="main-inner"><Outlet /></div></main>
        </div>
        <aside id="inspector" className="inspector" ref={setInspectorEl} aria-label="Details" hidden={!hasInspector}>
          {inspectorOpen && <button type="button" className="btn btn-ghost inspector-close" onClick={() => { setInspectorOpen(false); detailsBtn.current?.focus(); }}>Close details ✕</button>}
        </aside>
        {inspectorOpen && <div className="scrim scrim-right" onClick={() => setInspectorOpen(false)} aria-hidden="true" />}
      </div>
      <BasketDialog />
    </ShellContext.Provider>
  );
}
