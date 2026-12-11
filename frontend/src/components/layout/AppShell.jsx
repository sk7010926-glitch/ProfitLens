import { Suspense, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Alert, Badge, Button, LoadingSkeleton } from "../ui/index.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { useDataset } from "../../context/DatasetContext.jsx";
import { useFilters } from "../../context/FilterContext.jsx";
import { formatNumber } from "../../utils/formatters.js";

const NAV_ITEMS = [
  { to: "/dataset", label: "Dataset" },
  { to: "/dashboard", label: "Dashboard" },
  { to: "/inspector", label: "Inspector" },
  { to: "/insights", label: "Insights" },
  { to: "/profile", label: "Profile" },
];

export default function AppShell() {
  const { user, logout, wakingServer } = useAuth();
  const { activeDataset, clearDatasetState } = useDataset();
  const { duplicateMode } = useFilters();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      clearDatasetState();
      await logout();
      navigate("/login", { replace: true });
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div className="pl-app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className="pl-header no-print">
        <div className="pl-header-inner">
          <div className="pl-brand-group">
            <NavLink to="/dataset" className="pl-brand">
              <span className="pl-brand-mark" aria-hidden="true">
                PL
              </span>
              <span>ProfitLens</span>
            </NavLink>

            <nav className="pl-nav" aria-label="Primary workspace navigation">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) => `pl-nav-link ${isActive ? "active" : ""}`}
                >
                  <span>{item.label}</span>
                  {(item.to === "/dashboard" || item.to === "/inspector" || item.to === "/insights") &&
                    !activeDataset && (
                    <Badge tone="neutral">No dataset</Badge>
                  )}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="pl-header-status">
            {activeDataset ? (
              <div className="pl-active-dataset-pill" title={activeDataset.display_name}>
                <Badge tone={activeDataset.source_type === "builtin" ? "info" : "neutral"}>
                  {activeDataset.source_type === "builtin"
                    ? "Built-In"
                    : (
                        activeDataset.lineage?.[0]?.details?.file_format ||
                        activeDataset.display_name?.match(/\.(xlsx|xlsm|xls)$/i)?.[1] ||
                        "CSV"
                      ).toUpperCase()}
                </Badge>
                <span className="pl-active-dataset-name">{activeDataset.display_name}</span>
                <span className="tabular-nums pl-muted">
                  ({formatNumber(activeDataset.row_count)} rows)
                </span>
                <Badge tone={duplicateMode === "exclude" ? "warn" : "neutral"}>
                  {duplicateMode === "exclude" ? "Dup: Excluded" : "Dup: Included"}
                </Badge>
              </div>
            ) : (
              <Badge tone="neutral">No active dataset</Badge>
            )}

            <div className="pl-user-menu">
              <span className="pl-small pl-muted" title={user?.email}>
                {user?.full_name}
              </span>
              {!user?.email_verified && <Badge tone="warn">Unverified</Badge>}
              <Button variant="secondary" size="sm" onClick={handleLogout} loading={loggingOut}>
                Logout
              </Button>
            </div>
          </div>

          <button
            type="button"
            className="pl-mobile-toggle"
            aria-expanded={mobileOpen}
            aria-controls="mobile-nav-drawer"
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? "Close Menu" : "Menu"}
          </button>
        </div>

        <div
          id="mobile-nav-drawer"
          className={`pl-mobile-drawer ${mobileOpen ? "open" : ""}`}
        >
          <nav aria-label="Mobile workspace navigation" className="pl-stack-sm">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `pl-nav-link ${isActive ? "active" : ""}`}
                onClick={() => setMobileOpen(false)}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="pl-row-between">
            <span className="pl-small">
              {activeDataset
                ? `Active: ${activeDataset.display_name} (${formatNumber(activeDataset.row_count)} rows)`
                : "No active dataset loaded"}
            </span>
            <Button variant="secondary" size="sm" onClick={handleLogout} loading={loggingOut}>
              Logout
            </Button>
          </div>
        </div>
      </header>

      <main id="main-content" className="pl-main">
        {wakingServer && (
          <div style={{ marginBottom: 16 }}>
            <Alert tone="info">Waking analytics server (up to ~60s on free tier)...</Alert>
          </div>
        )}
        <Suspense
          fallback={
            <div className="pl-card">
              <LoadingSkeleton rows={6} />
            </div>
          }
        >
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
