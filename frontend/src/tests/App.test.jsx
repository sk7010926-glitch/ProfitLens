import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "../App.jsx";

describe("App Phase 1 smoke test", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: () => Promise.resolve({ status: "ok", service: "profitlens-api", version: "0.1.0" }),
        })
      )
    );
  });

  it("renders ProfitLens initialization shell and displays API status", async () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: "ProfitLens" })).toBeInTheDocument();
    expect(await screen.findByText(/profitlens-api/i)).toBeInTheDocument();
  });
});
