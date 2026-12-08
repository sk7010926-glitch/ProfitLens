import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import ErrorBoundary from "./components/common/ErrorBoundary.jsx";
import AppShell from "./components/layout/AppShell.jsx";
import { ProtectedRoute, PublicOnlyRoute } from "./components/routing/RouteGuards.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { DatasetProvider } from "./context/DatasetContext.jsx";
import { FilterProvider } from "./context/FilterContext.jsx";
import DatasetPage from "./pages/DatasetPage.jsx";
import Phase8PlaceholderPage from "./pages/Phase8PlaceholderPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage.jsx";
import LoginPage from "./pages/auth/LoginPage.jsx";
import RegisterPage from "./pages/auth/RegisterPage.jsx";
import ResetPasswordPage from "./pages/auth/ResetPasswordPage.jsx";
import VerifyEmailPage from "./pages/auth/VerifyEmailPage.jsx";

export function ProfitLensRoutes() {
  return (
    <ErrorBoundary>
      <FilterProvider>
        <AuthProvider>
          <DatasetProvider>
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
                  <Route
                    path="/dashboard"
                    element={<Phase8PlaceholderPage section="dashboard" />}
                  />
                  <Route
                    path="/inspector"
                    element={<Phase8PlaceholderPage section="inspector" />}
                  />
                  <Route path="/profile" element={<ProfilePage />} />
                </Route>
              </Route>

              <Route path="*" element={<Navigate to="/dataset" replace />} />
            </Routes>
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
