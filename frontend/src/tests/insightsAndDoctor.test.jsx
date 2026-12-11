import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProfitLensRoutes } from "../App.jsx";

function jsonResponse(payload, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(payload), {
      status,
      headers: { "Content-Type": "application/json" },
    })
  );
}

const ACTIVE_LIST_ITEM = {
  dataset_id: "ds-v2a-1",
  source_type: "builtin",
  display_name: "Sample - Superstore.csv",
  encoding_used: "utf-8",
  row_count: 9994,
  compressed_size_bytes: 310240,
  created_at: "2026-12-11T10:00:00Z",
  last_accessed_at: "2026-12-11T10:00:00Z",
  expires_at: "2026-12-11T12:00:00Z",
};

const ACTIVE_DETAIL = {
  dataset_id: "ds-v2a-1",
  source_type: "builtin",
  display_name: "Sample - Superstore.csv",
  validation_status: "WARN",
  encoding_used: "utf-8",
  parse_time_ms: 90,
  peak_rss_mb: 165.0,
  row_count: 9994,
  validation_summary: { invalid_rows_count: 0, non_critical_warnings_count: 1 },
  cleaning_summary: {
    before_after: { rows_before: 9994, rows_after: 9994, rows_deleted: 0 },
    exact_business_duplicate_rows_flagged: 1,
    postal_codes_padded: 1,
  },
  data_health: { overall_score: 97.5, grade: "Excellent", sub_scores: {} },
  lineage: [],
  warnings: [],
  filter_bounds: {
    date_min: "2014-01-03",
    date_max: "2017-12-30",
    regions: ["Central", "East", "South", "West"],
    states: ["California", "Texas"],
    categories: ["Furniture", "Office Supplies", "Technology"],
    sub_categories: ["Chairs", "Tables"],
    segments: ["Consumer", "Corporate", "Home Office"],
    ship_modes: ["Standard Class", "Second Class"],
  },
  created_at: "2026-12-11T10:00:00Z",
  expires_at: "2026-12-11T12:00:00Z",
};

function makeInsightsPayload({ rowCount = 9994, filteredLabel = "All" } = {}) {
  return {
    dataset_id: "ds-v2a-1",
    filter_echo: {},
    row_count: rowCount,
    contains_non_positive_rows: false,
    kpis: {
      total_sales: rowCount === 0 ? 0 : filteredLabel === "West" ? 725457.82 : 2297200.86,
      total_order_line_profit: rowCount === 0 ? 0 : 286397.02,
      profit_margin_pct: rowCount === 0 ? null : 12.47,
      total_loss_amount: rowCount === 0 ? 0 : 156131.29,
      unique_orders: rowCount === 0 ? 0 : 5009,
      units_sold: rowCount === 0 ? 0 : 37873,
      aov: rowCount === 0 ? null : 458.61,
      simple_mean_discount_pct: rowCount === 0 ? null : 15.62,
      break_even_lines: 0,
      loss_making_lines: rowCount === 0 ? 0 : 1871,
      loss_making_line_rate_pct: rowCount === 0 ? null : 18.72,
      orders_with_any_loss_line: 0,
      orders_with_any_loss_rate_pct: 0,
      net_loss_making_orders: rowCount === 0 ? 0 : 991,
      net_loss_making_order_rate_pct: rowCount === 0 ? null : 19.78,
    },
    summary_counts:
      rowCount === 0
        ? { total_findings: 0, loss_diagnosis: 0, driver_insight: 0, anomaly: 0, critical: 0, warning: 0, info: 0 }
        : { total_findings: 3, loss_diagnosis: 1, driver_insight: 1, anomaly: 1, critical: 1, warning: 1, info: 1 },
    findings:
      rowCount === 0
        ? []
        : [
            {
              id: "diag-subcategory-bleeders",
              kind: "loss_diagnosis",
              severity: "critical",
              title:
                filteredLabel === "West"
                  ? "West Tables Sub-Category Margin Watch"
                  : "3 Net Loss-Making Sub-Category Group(s) Led by Tables",
              observation: "Observed negative cumulative profit in Tables.",
              threshold_applied: "Profit < $0.00",
              limitation: "Excludes COGS and overhead.",
              metrics: { worst_sub_category: "Tables" },
            },
            {
              id: "insight-category-segment-drivers",
              kind: "driver_insight",
              severity: "info",
              title: "Revenue Concentration Led by Technology",
              observation: "Technology leads category sales share under active filters.",
              threshold_applied: "Descending sales share",
              limitation: "Revenue share does not equate to margin share.",
              metrics: {},
            },
            {
              id: "anomaly-order_line_discount_pct",
              kind: "anomaly",
              severity: "warning",
              title: "45 Statistical Outlier(s) Flagged in Order-Line Discount (%)",
              observation: "Extreme discount tiers flagged via statistical bounds read-only.",
              threshold_applied: "IQR fence fallback",
              limitation: "Read-only flag; no rows deleted.",
              metrics: {},
            },
          ],
    anomaly_detectors:
      rowCount === 0
        ? []
        : [
            {
              detector_id: "order_line_discount_pct",
              label: "Order-Line Discount (%)",
              unit: "%",
              status: "flagged",
              method: "iqr_fallback",
              sample_count: rowCount,
              flagged_count: 45,
              flagged_rate_pct: 0.45,
              median: 20.0,
              mad: 0.0,
              q1: 0.0,
              q3: 20.0,
              iqr: 20.0,
              lower_bound: -30.0,
              upper_bound: 50.0,
              threshold_description: "MAD == 0; IQR fence fallback [0 - 30, 20 + 30]%",
              examples: [
                {
                  order_id: "CA-2016-1001",
                  order_date: "2016-05-10",
                  product_id: "FUR-TA-1",
                  product_name: "Sample Table",
                  category: "Furniture",
                  sub_category: "Tables",
                  observed_value: 80.0,
                  score: 1.5,
                  direction: "high",
                },
              ],
            },
          ],
    disclaimers: {
      profit_scope: "Order-line profit only.",
      discount_causality: "Correlation does not prove causation.",
      diagnostic_scope: "Statistical association does not establish causation, and no recovery outcome is guaranteed.",
      anomaly_policy: "Read-only Modified Z / IQR detection; never deletes rows.",
    },
  };
}

describe("V2-A Insights, Profit Doctor (NF-03), Automated Insights (FU-03) & Anomalies (NF-06)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders empty-dataset state cleanly on /insights before any dataset is loaded", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-11T10:00:00Z" },
            quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
          });
        }
        if (url === "/api/datasets") return jsonResponse({ datasets: [], quota: {} });
        if (url === "/api/datasets/error-reports") return jsonResponse({ reports: [], quota: {} });
        return jsonResponse({});
      })
    );

    render(
      <MemoryRouter initialEntries={["/insights"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText(/No Active Dataset Selected/i)).toBeInTheDocument();
  });

  it("renders Profit Doctor, Business Insights, Anomalies tabs, 503 retry, filter sync, stale guard & 0-row state", async () => {
    let failFirst = true;
    let resolveSlowCentral;
    let insightsCalls = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn((url, init) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-11T10:00:00Z" },
            quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 },
          });
        }
        if (url === "/api/datasets") {
          return jsonResponse({ datasets: [ACTIVE_LIST_ITEM], quota: {} });
        }
        if (url === "/api/datasets/error-reports") return jsonResponse({ reports: [], quota: {} });
        if (url === "/api/datasets/ds-v2a-1") return jsonResponse(ACTIVE_DETAIL);
        if (url === "/api/datasets/ds-v2a-1/insights") {
          insightsCalls += 1;
          const body = JSON.parse(init.body || "{}");
          const regions = body?.filters?.regions || [];
          if (failFirst) {
            failFirst = false;
            return jsonResponse({ code: "SERVICE_BUSY", message: "Analytics queue busy." }, 503);
          }
          if (regions.includes("Central")) {
            return new Promise((resolve) => {
              resolveSlowCentral = () =>
                resolve(
                  new Response(
                    JSON.stringify({
                      ...makeInsightsPayload({ rowCount: 100 }),
                      findings: [
                        {
                          id: "stale-central",
                          kind: "loss_diagnosis",
                          severity: "critical",
                          title: "STALE CENTRAL RESPONSE SHOULD BE IGNORED",
                          observation: "Stale.",
                          threshold_applied: "Stale",
                          limitation: "Stale",
                          metrics: {},
                        },
                      ],
                    }),
                    { status: 200, headers: { "Content-Type": "application/json" } }
                  )
                );
            });
          }
          if (regions.includes("East")) {
            return jsonResponse(makeInsightsPayload({ rowCount: 0 }));
          }
          if (regions.includes("West")) {
            return jsonResponse(makeInsightsPayload({ rowCount: 706, filteredLabel: "West" }));
          }
          return jsonResponse(makeInsightsPayload({ rowCount: 9994 }));
        }
        return jsonResponse({});
      })
    );

    render(
      <MemoryRouter initialEntries={["/insights"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const activateBtn = await screen.findByRole(
      "button",
      { name: /Activate: Sample - Superstore\.csv/i },
      { timeout: 14000 }
    );
    fireEvent.click(activateBtn);

    // 503 retry check
    expect(await screen.findByText(/Analytics Service Busy/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByText(/3 Net Loss-Making Sub-Category Group\(s\) Led by Tables/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Statistical association does not establish causation/i)).toBeInTheDocument();
    expect(screen.getByText(/IQR Fence Fallback \(MAD=0\)/i)).toBeInTheDocument();
    expect(screen.getByText("CA-2016-1001")).toBeInTheDocument();

    // Tab filtering
    fireEvent.click(screen.getByRole("tab", { name: /Profit Doctor \(1\)/i }));
    expect(screen.getByText(/3 Net Loss-Making Sub-Category Group/i)).toBeInTheDocument();
    expect(screen.queryByText(/Revenue Concentration Led by Technology/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /All Findings \(3\)/i }));
    expect(screen.getByText(/Revenue Concentration Led by Technology/i)).toBeInTheDocument();

    // Stale-response guard: trigger delayed Central then quickly switch to West
    fireEvent.click(screen.getByRole("button", { name: "Central" }));
    fireEvent.click(screen.getByRole("button", { name: "Central" }));
    fireEvent.click(screen.getByRole("button", { name: "West" }));

    expect(await screen.findByText(/West Tables Sub-Category Margin Watch/i)).toBeInTheDocument();
    resolveSlowCentral?.();
    await waitFor(() => {
      expect(screen.queryByText(/STALE CENTRAL RESPONSE SHOULD BE IGNORED/i)).not.toBeInTheDocument();
    });

    // Empty filtered slice (East -> 0 rows)
    fireEvent.click(screen.getByRole("button", { name: "West" }));
    fireEvent.click(screen.getByRole("button", { name: "East" }));
    expect(await screen.findByText(/No Matching Order Lines/i)).toBeInTheDocument();
    expect(insightsCalls).toBeGreaterThanOrEqual(4);
  }, 25000);
});
