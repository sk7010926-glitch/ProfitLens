import { Navigate, Outlet, useLocation } from "react-router-dom";
import { Spinner } from "../ui/Spinner.jsx";
import { useAuth } from "../../context/AuthContext.jsx";
import { sanitizeReturnTo } from "../../utils/navigation.js";

export function ProtectedRoute() {
  const { authStatus, isAuthenticated, wakingServer } = useAuth();
  const location = useLocation();

  if (authStatus === "loading") {
    return (
      <main className="pl-auth-shell">
        <div className="pl-auth-card" style={{ textAlign: "center" }}>
          <Spinner label="Checking your session..." />
          {wakingServer && (
            <p className="pl-field-hint" style={{ marginTop: 12 }}>
              Waking analytics server (up to ~60s on free tier)...
            </p>
          )}
        </div>
      </main>
    );
  }

  if (!isAuthenticated) {
    const rawTarget = `${location.pathname}${location.search || ""}`;
    const safeReturnTo = sanitizeReturnTo(rawTarget, "/dataset");
    const targetUrl =
      safeReturnTo && safeReturnTo !== "/dataset"
        ? `/login?returnTo=${encodeURIComponent(safeReturnTo)}`
        : "/login";
    return <Navigate to={targetUrl} replace />;
  }

  return <Outlet />;
}

export function PublicOnlyRoute() {
  const { authStatus, isAuthenticated } = useAuth();

  if (authStatus === "loading") {
    return (
      <main className="pl-auth-shell">
        <div className="pl-auth-card" style={{ textAlign: "center" }}>
          <Spinner label="Loading ProfitLens..." />
        </div>
      </main>
    );
  }

  if (isAuthenticated) {
    return <Navigate to="/dataset" replace />;
  }

  return <Outlet />;
}
