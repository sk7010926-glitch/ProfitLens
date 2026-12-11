import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import ErrorBoundary from "./components/common/ErrorBoundary.jsx";
import AppShell from "./components/layout/AppShell.jsx";
import { ProtectedRoute, PublicOnlyRoute } from "./components/routing/RouteGuards.jsx";
import { LoadingSkeleton } from "./components/ui/Spinner.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { DatasetProvider } from "./context/DatasetContext.jsx";
import { FilterProvider } from "./context/FilterContext.jsx";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage.jsx";
import LoginPage from "./pages/auth/LoginPage.jsx";
import RegisterPage from "./pages/auth/RegisterPage.jsx";
import ResetPasswordPage from "./pages/auth/ResetPasswordPage.jsx";
import VerifyEmailPage from "./pages/auth/VerifyEmailPage.jsx";

const DatasetPage = lazy(() => import("./pages/DatasetPage.jsx"));
const DashboardPage = lazy(() => import("./pages/DashboardPage.jsx"));
const InspectorPage = lazy(() => import("./pages/InspectorPage.jsx"));
const InsightsPage = lazy(() => import("./pages/InsightsPage.jsx"));
const ProfilePage = lazy(() => import("./pages/ProfilePage.jsx"));

function RouteFallback() {
  return (
    <div className="pl-card">
      <LoadingSkeleton rows={6} />
    </div>
  );
}

export function ProfitLensRoutes() {
  return (
    <ErrorBoundary>
      <FilterProvider>
        <AuthProvider>
          <DatasetProvider>
            <Suspense fallback={<RouteFallback />}>
              <Routes>
                <Route element={<PublicOnlyRoute />}>
                  <Route path="/login" element={<LoginPage />} />
                  <Route path="/register" element={<RegisterPage />} />
                  <Route path="/forgot-password" element={<ForgotPasswordPage />} />
                  <Route path="/reset-password" element={<ResetPasswordPage />} />
                </Route>

                {/* Accessible both signed-in (unverified) and signed-out */}
                <Route path="/verify-email" element={<VerifyEmailPage />} />

                <Route element={<ProtectedRoute />}>
                  <Route element={<AppShell />}>
                    <Route path="/" element={<Navigate to="/dataset" replace />} />
                    <Route path="/dataset" element={<DatasetPage />} />
                    <Route path="/dashboard" element={<DashboardPage />} />
                    <Route path="/inspector" element={<InspectorPage />} />
                    <Route path="/insights" element={<InsightsPage />} />
                    <Route path="/profile" element={<ProfilePage />} />
                  </Route>
                </Route>

                <Route path="*" element={<Navigate to="/dataset" replace />} />
              </Routes>
            </Suspense>
          </DatasetProvider>
        </AuthProvider>
      </FilterProvider>
    </ErrorBoundary>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ProfitLensRoutes />
    </BrowserRouter>
  );
}
