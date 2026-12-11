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

const ACTIVE_LIST_ITEM = {
  dataset_id: "ds-p8-dash",
  source_type: "builtin",
  display_name: "Sample - Superstore.csv",
  encoding_used: "cp1252",
  row_count: 9994,
  compressed_size_bytes: 310240,
  created_at: "2026-12-10T10:00:00Z",
  last_accessed_at: "2026-12-10T10:00:00Z",
  expires_at: "2026-12-10T14:00:00Z",
};

const ACTIVE_DETAIL = {
  ...ACTIVE_LIST_ITEM,
  validation_status: "WARN",
  parse_time_ms: 88,
  peak_rss_mb: 162.5,
  warnings: [],
  validation_summary: {
    whitespace_cells_with_edge_spaces: 0,
    non_breaking_spaces_detected: 0,
    postal_codes_needing_padding: 0,
    postal_codes_shared_across_cities: 0,
    missing_text_cells_total: 0,
    missing_text_by_column: {},
    missing_ship_date_rows: 0,
  },
  filter_bounds: {
    date_min: "2014-01-03",
    date_max: "2017-12-30",
    discount_min: 0,
    discount_max: 0.8,
    regions: ["West", "East", "Central", "South"],
    states: ["California", "Texas", "New York"],
    categories: ["Furniture", "Office Supplies", "Technology"],
    sub_categories: ["Chairs", "Tables", "Phones"],
    segments: ["Consumer", "Corporate", "Home Office"],
    ship_modes: ["Standard Class", "Second Class"],
  },
};

function makeDashboardPayload({
  sales = 2297200.86,
  profit = 286397.02,
  margin = 12.47,
  rowCount = 9994,
  nonPositive = false,
} = {}) {
  return {
    dataset_id: "ds-p8-dash",
    filter_echo: {},
    row_count: rowCount,
    contains_non_positive_rows: nonPositive,
    kpis: {
      total_sales: sales,
      total_order_line_profit: profit,
      profit_margin_pct: margin,
      total_loss_amount: rowCount === 0 ? 0 : 156131.29,
      unique_orders: rowCount === 0 ? 0 : 5009,
      units_sold: rowCount === 0 ? 0 : 37873,
      aov: rowCount === 0 ? null : 458.61,
      simple_mean_discount_pct: rowCount === 0 ? null : 15.62,
      break_even_lines: rowCount === 0 ? 0 : 65,
      loss_making_lines: rowCount === 0 ? 0 : 1871,
      loss_making_line_rate_pct: rowCount === 0 ? null : 18.72,
      orders_with_any_loss_line: rowCount === 0 ? 0 : 1383,
      orders_with_any_loss_rate_pct: rowCount === 0 ? null : 27.61,
      net_loss_making_orders: rowCount === 0 ? 0 : 1030,
      net_loss_making_order_rate_pct: rowCount === 0 ? null : 20.56,
    },
    trends: rowCount === 0 ? [] : [{ period: "2017-12", sales: 83829.32, profit: 8482.75, profit_margin_pct: 10.12, orders: 224, line_count: 462 }],
    by_category: rowCount === 0 ? [] : [{ category: "Technology", sales: 836154.03, profit: 145454.95, profit_margin_pct: 17.4, loss_amount: 1000, avg_discount_pct: 13.2, line_count: 1847 }],
    by_sub_category: rowCount === 0 ? [] : [{ category: "Furniture", sub_category: "Tables", sales: 206965.53, profit: -17725.48, profit_margin_pct: -8.56, loss_amount: 32412.15, avg_discount_pct: 26.1, line_count: 319 }],
    by_region: rowCount === 0 ? [] : [{ region: "West", sales: 725457.82, profit: 108418.45, profit_margin_pct: 14.94, loss_amount: 22720.96, avg_discount_pct: 10.9, line_count: 3203 }],
    by_state: rowCount === 0 ? [] : [{ state: "Texas", sales: 170188.05, profit: -25729.36, profit_margin_pct: -15.12, loss_amount: 36813.19, avg_discount_pct: 37.0, line_count: 985 }],
    by_segment: rowCount === 0 ? [] : [{ segment: "Consumer", unique_orders: 2586, sales: 1161401.34, profit: 134119.21, profit_margin_pct: 11.55, loss_amount: 84945.71, avg_discount_pct: 15.8, line_count: 5191 }],
    by_ship_mode: rowCount === 0 ? [] : [{ ship_mode: "Standard Class", line_count: 5968, avg_lead_time_days: 5.01, sales: 1358215.74, profit: 164088.79, profit_margin_pct: 12.08, loss_amount: 90000, avg_discount_pct: 16.0 }],
    by_discount_tier: rowCount === 0 ? [] : [{ tier_label: "0%", discount_min: 0, discount_max: 0, sales: 1087908.47, profit: 320987.6, profit_margin_pct: 29.51, loss_line_count: 0, line_count: 4798, loss_line_rate_pct: 0 }],
    by_product: [],
    disclaimers: {
      profit_scope: "All profit values reflect order-line profit from transaction records, not accounting Net P&L.",
      discount_causality: "Discount-tier comparisons show observed historical association only; correlation does not prove causation.",
    },
  };
}

function makeMatrixPayload(sales = 2297200.86, profit = 286397.02, rowCount = 9994) {
  return {
    dataset_id: "ds-p8-dash",
    row_count: rowCount,
    total_product_groups: rowCount === 0 ? 0 : 1894,
    returned_points: rowCount === 0 ? 0 : 1,
    thresholds: { sales: 500, margin_pct: 0, sales_mode: "median" },
    quadrant_counts: { stars: rowCount === 0 ? 0 : 1, bleeders: 0, niche: 0, drag: 0 },
    quadrant_totals: {
      stars: { product_count: rowCount === 0 ? 0 : 1, total_sales: sales, total_profit: profit },
      bleeders: { product_count: 0, total_sales: 0, total_profit: 0 },
      niche: { product_count: 0, total_sales: 0, total_profit: 0 },
      drag: { product_count: 0, total_sales: 0, total_profit: 0 },
    },
    points: rowCount === 0 ? [] : [{
      product_id: "TEC-CO-10004722",
      product_name: "Canon imageCLASS 2200",
      category: "Technology",
      sub_category: "Copiers",
      quadrant: "stars",
      has_id_collision: false,
      has_name_collision: false,
      line_count: 5,
      units_sold: 20,
      total_sales: 61599.82,
      total_profit: 25199.93,
      profit_margin_pct: 40.91,
      avg_discount_pct: 6.0,
    }],
    matrix_2d: rowCount === 0 ? [] : [{ category: "Technology", region: "West", line_count: 599, sales, profit, profit_margin_pct: 12.47, loss_amount: 500, avg_discount_pct: 12.0 }],
    disclaimers: {
      profit_scope: "Order-line profit scope.",
      discount_causality: "Correlation does not prove causation.",
    },
  };
}

describe("Phase 8 Dashboard, Unified GlobalFilterBar, Profitability Matrix & Edge Cases", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders KPIs, charts, non-causality notices, matrix reconciliation, and handles filters + stale out-of-order responses", async () => {
    let resolveSlowDash;
    let dashCallCount = 0;

    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({
          user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-10T09:00:00Z" },
          quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 },
        });
      }
      if (url === "/api/datasets") {
        return jsonResponse({ datasets: [ACTIVE_LIST_ITEM], quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 } });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/ds-p8-dash") {
        return jsonResponse(ACTIVE_DETAIL);
      }
      if (url === "/api/datasets/ds-p8-dash/dashboard") {
        dashCallCount += 1;
        const body = JSON.parse(init.body);
        if (body.filters?.regions?.includes("West")) {
          // Deliberately delay this response to test stale out-of-order cancellation/sequencing
          return new Promise((resolve) => {
            resolveSlowDash = () => resolve(jsonResponse(makeDashboardPayload({ sales: 999.0, profit: -123.0, margin: -12.3 })));
          });
        }
        if (body.filters?.regions?.includes("East")) {
          return jsonResponse(makeDashboardPayload({ sales: 678781.24, profit: 91522.78, margin: 13.48 }));
        }
        return jsonResponse(makeDashboardPayload());
      }
      if (url === "/api/datasets/ds-p8-dash/matrix") {
        return jsonResponse(makeMatrixPayload());
      }
      return jsonResponse({});
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const activateBtn = await screen.findByRole(
      "button",
      {
        name: /Activate: Sample - Superstore\.csv/i,
      },
      { timeout: 14000 }
    );
    fireEvent.click(activateBtn);

    const salesMatches = await screen.findAllByText("$2,297,200.86");
    expect(salesMatches.length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByText(/Category × Region Matrix Breakdown/i)).toBeInTheDocument();
    expect(screen.getAllByText("$286,397.02").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/correlation does not prove causation/i)).toBeInTheDocument();

    // Trigger West filter (delayed) then quickly add/switch to East (fast)
    fireEvent.click(screen.getByRole("button", { name: "West" }));
    fireEvent.click(screen.getByRole("button", { name: "West" })); // toggle West off
    fireEvent.click(screen.getByRole("button", { name: "East" }));

    expect(await screen.findByText("$678,781.24")).toBeInTheDocument();

    // Resolve delayed stale West response and ensure $678,781.24 is NOT overwritten by $999.00
    resolveSlowDash?.();
    await waitFor(() => {
      expect(screen.queryByText("$999.00")).not.toBeInTheDocument();
    });
    expect(screen.getByText("$678,781.24")).toBeInTheDocument();
    expect(dashCallCount).toBeGreaterThanOrEqual(3);

    // Reset Filters restores full Superstore KPIs
    fireEvent.click(screen.getByRole("button", { name: /Reset Filters/i }));
    await waitFor(() => {
      expect(screen.getAllByText("$2,297,200.86").length).toBeGreaterThanOrEqual(1);
    });
  }, 25000);

  it("handles zero-row filtered states, null margin N/A guard, and 503 retry cleanly", async () => {
    let failOnce = true;

    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-10T09:00:00Z" },
            quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 },
          });
        }
        if (url === "/api/datasets") {
          return jsonResponse({ datasets: [ACTIVE_LIST_ITEM], quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 } });
        }
        if (url === "/api/datasets/error-reports") {
          return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
        }
        if (url === "/api/datasets/ds-p8-dash") {
          return jsonResponse(ACTIVE_DETAIL);
        }
        if (url === "/api/datasets/ds-p8-dash/dashboard") {
          if (failOnce) {
            failOnce = false;
            return jsonResponse({ code: "BUSY", message: "Server busy." }, 503);
          }
          return jsonResponse(
            makeDashboardPayload({ sales: 0, profit: 0, margin: null, rowCount: 0, nonPositive: true })
          );
        }
        if (url === "/api/datasets/ds-p8-dash/matrix") {
          return jsonResponse(makeMatrixPayload(0, 0, 0));
        }
        return jsonResponse({});
      })
    );

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const activateBtn = await screen.findByRole(
      "button",
      {
        name: /Activate: Sample - Superstore\.csv/i,
      },
      { timeout: 14000 }
    );
    fireEvent.click(activateBtn);

    expect(await screen.findByText(/Analytics Service Busy/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText(/No Matching Order Lines/i)).toBeInTheDocument();
    expect(screen.getByText(/Non-Positive Sales or Quantity Rows Included/i)).toBeInTheDocument();
    expect(screen.getAllByText("N/A").length).toBeGreaterThanOrEqual(1);
  }, 25000);
});
