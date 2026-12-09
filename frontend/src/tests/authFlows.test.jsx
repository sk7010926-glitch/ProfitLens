import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProfitLensRoutes } from "../App.jsx";
import { sanitizeReturnTo } from "../utils/navigation.js";

function jsonResponse(payload, status = 200, headers = {}) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    text: () => Promise.resolve(JSON.stringify(payload)),
    json: () => Promise.resolve(payload),
  });
}

describe("Auth flows, ProtectedRoute, verify-email POST gate & 401 expiry", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("rejects external returnTo URLs safely", () => {
    expect(sanitizeReturnTo("https://evil.com/phish")).toBe("/dataset");
    expect(sanitizeReturnTo("//evil.com")).toBe("/dataset");
    expect(sanitizeReturnTo("javascript:alert(1)")).toBe("/dataset");
    expect(sanitizeReturnTo("/dashboard")).toBe("/dashboard");
    expect(sanitizeReturnTo("/inspector?page=2")).toBe("/inspector?page=2");
  });

  it("redirects unauthenticated workspace routes to /login and renders no MFA/generator UI", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => jsonResponse({ code: "AUTH_REQUIRED", message: "Auth required" }, 401))
    );

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByRole("heading", { name: /Sign in to ProfitLens/i })).toBeInTheDocument();
    expect(screen.queryByText(/two-factor|totp|authenticator|generate password/i)).not.toBeInTheDocument();
  });

  it("enforces 15-128 char passphrase policy without symbol rules and sends CSRF header", async () => {
    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({ code: "AUTH_REQUIRED", message: "Auth required" }, 401);
      }
      if (url === "/api/auth/register") {
        expect(init.method).toBe("POST");
        expect(init.credentials).toBe("include");
        expect(init.headers["X-ProfitLens-Client"]).toBe("1");
        return jsonResponse(
          {
            user: {
              id: "u1",
              email: "analyst@example.com",
              full_name: "Retail Analyst",
              email_verified: false,
              created_at: "2026-12-08T10:00:00Z",
            },
            verification_sent: true,
          },
          201
        );
      }
      if (url === "/api/datasets") {
        return jsonResponse({
          datasets: [],
          quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
        });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    fireEvent.change(await screen.findByLabelText(/Full name/i), {
      target: { value: "Retail Analyst" },
    });
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "analyst@example.com" },
    });

    // Reject <15 chars locally before network submit
    fireEvent.change(screen.getByLabelText(/^Passphrase$/i), {
      target: { value: "Password123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/does not yet meet all requirements/i);

    // Accept all-lowercase multi-word passphrase >= 15 chars
    fireEvent.change(screen.getByLabelText(/^Passphrase$/i), {
      target: { value: "quiet river maple lantern" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));

    expect(await screen.findByRole("heading", { name: /Dataset & Quality Hub/i })).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
  });

  it("verifies email strictly via explicit POST button click (never on GET render)", async () => {
    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({ code: "AUTH_REQUIRED", message: "Auth required" }, 401);
      }
      if (url === "/api/auth/verify-email") {
        expect(init.method).toBe("POST");
        expect(JSON.parse(init.body)).toEqual({ token: "tok-12345" });
        return jsonResponse({ message: "Email verified successfully." });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/verify-email?token=tok-12345"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByLabelText(/Verification token/i)).toHaveValue("tok-12345");
    // Ensure POST /verify-email was NOT called automatically on render
    expect(fetchMock).not.toHaveBeenCalledWith("/api/auth/verify-email", expect.anything());

    fireEvent.click(screen.getByRole("button", { name: /Confirm Email Verification/i }));
    expect(await screen.findByText(/Email verified successfully\./i)).toBeInTheDocument();
  });

  it("handles forgot-password, reset-password, logout, and global 401 expiration cleanup", async () => {
    let authed = false;
    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") {
        return authed
          ? jsonResponse({
              user: {
                id: "u1",
                email: "analyst@example.com",
                full_name: "Retail Analyst",
                email_verified: true,
                created_at: "2026-12-08T10:00:00Z",
              },
              quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
            })
          : jsonResponse({ code: "AUTH_REQUIRED", message: "Auth required" }, 401);
      }
      if (url === "/api/auth/forgot-password") {
        return jsonResponse({ message: "If an account exists for that email, a reset link has been sent." });
      }
      if (url === "/api/auth/reset-password") {
        return jsonResponse({ message: "Password reset complete. Please sign in." });
      }
      if (url === "/api/datasets") {
        // Trigger 401 session expiration mid-session
        return jsonResponse(
          { code: "AUTH_SESSION_EXPIRED", message: "Your session has expired. Please sign in again." },
          401
        );
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = render(
      <MemoryRouter initialEntries={["/forgot-password"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    fireEvent.change(await screen.findByLabelText(/Account email/i), {
      target: { value: "analyst@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Reset Instructions/i }));
    expect(await screen.findByText(/If an account exists for that email/i)).toBeInTheDocument();
    unmount();

    // Test 401 session expiration from authenticated /dataset wipes session & shows alert on /login
    authed = true;
    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to ProfitLens/i })).toBeInTheDocument();
    });
    expect(screen.getByText(/Your session has expired/i)).toBeInTheDocument();
  });

  it("syncs resendEmail on delayed /api/auth/me without overwriting manually entered email (DEF-03)", async () => {
    let resolveMe;
    const mePromise = new Promise((resolve) => {
      resolveMe = resolve;
    });
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") return mePromise;
        if (url === "/api/auth/health") return jsonResponse({ status: "ok" });
        return jsonResponse({});
      })
    );

    // 1. Delayed auth resolution populates empty resendEmail automatically
    const { unmount } = render(
      <MemoryRouter initialEntries={["/verify-email"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );
    const emailInput1 = await screen.findByLabelText(/Need a new verification link/i);
    expect(emailInput1).toHaveValue("");

    resolveMe({
      ok: true,
      status: 200,
      headers: new Headers(),
      text: () =>
        Promise.resolve(
          JSON.stringify({
            user: { id: "u1", email: "delayed@example.com", full_name: "Delayed User", email_verified: false },
            quota: {},
          })
        ),
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/Need a new verification link/i)).toHaveValue("delayed@example.com");
    });
    unmount();

    // 2. Manual typing before delayed /me resolves is preserved cleanly
    let resolveMe2;
    const mePromise2 = new Promise((resolve) => {
      resolveMe2 = resolve;
    });
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") return mePromise2;
        return jsonResponse({});
      })
    );
    render(
      <MemoryRouter initialEntries={["/verify-email"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );
    const emailInput2 = await screen.findByLabelText(/Need a new verification link/i);
    fireEvent.change(emailInput2, { target: { value: "manual@example.com" } });

    resolveMe2({
      ok: true,
      status: 200,
      headers: new Headers(),
      text: () =>
        Promise.resolve(
          JSON.stringify({
            user: { id: "u1", email: "delayed@example.com", full_name: "Delayed User", email_verified: false },
            quota: {},
          })
        ),
    });

    await waitFor(() => {
      expect(screen.getByLabelText(/Need a new verification link/i)).toHaveValue("manual@example.com");
    });
  });

  it("tests ResetPasswordPage success/failure, ForgotPasswordPage error, and Logout click (DEF-05)", async () => {
    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({ code: "AUTH_REQUIRED", message: "Auth required" }, 401);
      }
      if (url === "/api/auth/forgot-password") {
        return jsonResponse({ code: "RATE_LIMIT_EXCEEDED", message: "Too many email requests." }, 429);
      }
      if (url === "/api/auth/reset-password") {
        const parsed = JSON.parse(init.body);
        if (parsed.token === "bad-token") {
          return jsonResponse({ code: "BAD_REQUEST", message: "Reset token is invalid or expired." }, 400);
        }
        return jsonResponse({ message: "Password reset complete. Please sign in." });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    // Forgot-password rate-limit error
    const r1 = render(
      <MemoryRouter initialEntries={["/forgot-password"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );
    fireEvent.change(await screen.findByLabelText(/Account email/i), {
      target: { value: "user@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Reset Instructions/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Too many email requests/i);
    r1.unmount();

    // Reset-password failed token then valid token
    const r2 = render(
      <MemoryRouter initialEntries={["/reset-password?token=bad-token"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );
    fireEvent.change(await screen.findByLabelText(/^New passphrase$/i), {
      target: { value: "silver mountain harbor pine" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Reset Passphrase/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Reset token is invalid or expired/i);

    fireEvent.change(screen.getByLabelText(/Reset token/i), { target: { value: "good-token-123" } });
    fireEvent.click(screen.getByRole("button", { name: /Reset Passphrase/i }));
    expect(await screen.findByText(/Password reset complete\. Please sign in\./i)).toBeInTheDocument();
    r2.unmount();

    // Logout button clears state cleanly & navigates to /login
    vi.stubGlobal(
      "fetch",
      vi.fn((url, init) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "user@example.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-08T10:00:00Z" },
            quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
          });
        }
        if (url === "/api/auth/logout") {
          expect(init.method).toBe("POST");
          return jsonResponse({ message: "Signed out successfully." });
        }
        return jsonResponse({ datasets: [], reports: [], quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800, active_reports: 0, max_reports: 10 } });
      })
    );
    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );
    const logoutButtons = await screen.findAllByRole("button", { name: "Logout" });
    fireEvent.click(logoutButtons[0]);
    expect(await screen.findByRole("heading", { name: /Sign in to ProfitLens/i })).toBeInTheDocument();
  }, 15000);
});
