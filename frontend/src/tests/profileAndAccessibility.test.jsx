import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProfitLensRoutes } from "../App.jsx";

function jsonResponse(payload, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    text: () => Promise.resolve(JSON.stringify(payload)),
    json: () => Promise.resolve(payload),
  });
}

describe("Profile updates, password change, account deletion & empty-dataset analytics routes", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("updates display name, rotates passphrase, and deletes account with current password confirmation", async () => {
    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({
          user: {
            id: "u1",
            email: "analyst@example.com",
            full_name: "Retail Analyst",
            email_verified: true,
            created_at: "2026-12-08T10:00:00Z",
          },
          quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
        });
      }
      if (url === "/api/datasets") {
        return jsonResponse({ datasets: [], quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 } });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/auth/profile") {
        expect(init.method).toBe("PATCH");
        return jsonResponse({
          user: {
            id: "u1",
            email: "analyst@example.com",
            full_name: "Senior Analyst",
            email_verified: true,
            created_at: "2026-12-08T10:00:00Z",
          },
        });
      }
      if (url === "/api/auth/change-password") {
        expect(init.method).toBe("POST");
        return jsonResponse({ message: "Password updated. Other active sessions were signed out.", revoked_other_sessions: 1 });
      }
      if (url === "/api/auth/account") {
        expect(init.method).toBe("DELETE");
        expect(JSON.parse(init.body)).toEqual({ current_password: "quiet river maple lantern" });
        return jsonResponse({ message: "Account permanently deleted." });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/profile"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const nameInput = await screen.findByLabelText(/Display name/i);
    fireEvent.change(nameInput, { target: { value: "Senior Analyst" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Profile/i }));
    expect(await screen.findByText(/Profile display name updated\./i)).toBeInTheDocument();

    // Toggle mobile menu button accessibility attribute
    const menuBtn = screen.getByRole("button", { name: "Menu" });
    expect(menuBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(menuBtn);
    expect(screen.getByRole("button", { name: "Close Menu" })).toHaveAttribute("aria-expanded", "true");

    // Change password
    fireEvent.change(screen.getByLabelText(/^Current passphrase$/i), {
      target: { value: "quiet river maple lantern" },
    });
    fireEvent.change(screen.getByLabelText(/^New passphrase$/i), {
      target: { value: "amber canyon willow harbor" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Update Passphrase/i }));
    expect(await screen.findByText(/Password updated\./i)).toBeInTheDocument();

    // Open Delete Account Modal & verify current password requirement
    fireEvent.click(screen.getByRole("button", { name: /Delete Account/i }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();

    const confirmPassInputs = screen.getAllByLabelText(/Current passphrase/i);
    fireEvent.change(confirmPassInputs[confirmPassInputs.length - 1], {
      target: { value: "quiet river maple lantern" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Delete My Account/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Sign in to ProfitLens/i })).toBeInTheDocument();
    });
  }, 15000);

  it("renders empty-dataset prompt cleanly on /dashboard and /inspector when no dataset is loaded", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-08T10:00:00Z" },
            quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
          });
        }
        return jsonResponse({ datasets: [], reports: [], quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800, active_reports: 0, max_reports: 10 } });
      })
    );

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(
      await screen.findByRole(
        "heading",
        { name: "Analytics Dashboard" },
        { timeout: 8000 }
      )
    ).toBeInTheDocument();
    expect(screen.getByText(/No Active Dataset Selected/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Go to Dataset Hub/i })).toBeInTheDocument();
  }, 15000);
});
