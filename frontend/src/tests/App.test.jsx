import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.jsx";

describe("App root router smoke test", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: false,
          status: 401,
          headers: new Headers(),
          json: () =>
            Promise.resolve({
              code: "AUTH_REQUIRED",
              message: "Authentication required.",
              details: [],
            }),
        })
      )
    );
  });

  it("renders ProfitLens login screen cleanly when unauthenticated", async () => {
    window.history.pushState({}, "", "/dataset");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /Sign in to ProfitLens/i })).toBeInTheDocument();
  });
});
