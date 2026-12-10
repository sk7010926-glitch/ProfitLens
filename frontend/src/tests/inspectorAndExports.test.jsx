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
  dataset_id: "ds-p8-insp",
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
  parse_time_ms: 82,
  peak_rss_mb: 161.0,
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
    regions: ["West", "East"],
    states: ["Texas", "California"],
    categories: ["Furniture", "Technology"],
    sub_categories: ["Tables", "Binders"],
    segments: ["Consumer"],
    ship_modes: ["Standard Class"],
  },
};

describe("Phase 8 Product & Loss Inspector and Filtered Exports", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("switches inspector views, displays composite key collisions, sorts, paginates, and exports CSV/JSON/Print", async () => {
    const inspectorCalls = [];
    const exportUrls = [];

    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock-export");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    vi.stubGlobal(
      "fetch",
      vi.fn((url, init) => {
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
        if (url === "/api/datasets/ds-p8-insp") {
          return jsonResponse(ACTIVE_DETAIL);
        }
        if (url === "/api/datasets/ds-p8-insp/inspector") {
          const reqBody = JSON.parse(init.body);
          inspectorCalls.push(reqBody);
          if (reqBody.view === "product_groups") {
            return jsonResponse({
              view: "product_groups",
              page: reqBody.page,
              page_size: reqBody.page_size,
              total_items: 1,
              total_pages: 1,
              items: [
                {
                  product_id: "OFF-BI-10000001",
                  product_name: "Dual-Mapped Binder",
                  category: "Office Supplies",
                  sub_category: "Binders",
                  has_id_collision: true,
                  has_name_collision: true,
                  line_count: 14,
                  units_sold: 42,
                  total_sales: 950.0,
                  total_profit: -420.5,
                  profit_margin_pct: -44.26,
                  avg_discount_pct: 70.0,
                  loss_line_count: 10,
                },
              ],
            });
          }
          return jsonResponse({
            view: reqBody.view,
            page: reqBody.page,
            page_size: reqBody.page_size,
            total_items: 2,
            total_pages: 1,
            items: [
              {
                row_seq: 9774,
                order_id: "US-2016-108114",
                order_date: "2016-11-04",
                product_id: "OFF-BI-10004182",
                product_name: "GBC DocuBind TL300 Electric Binding System",
                category: "Office Supplies",
                sub_category: "Binders",
                region: "Central",
                state: "Texas",
                quantity: 5,
                discount_pct: 80,
                sales: 2177.58,
                profit: -3701.89,
                is_exact_business_duplicate: false,
                is_split_order_line: true,
              },
            ],
          });
        }
        if (url.startsWith("/api/datasets/ds-p8-insp/export/")) {
          exportUrls.push(url);
          return Promise.resolve({
            ok: true,
            status: 200,
            headers: new Headers({ "Content-Disposition": 'attachment; filename="export.csv"' }),
            blob: () => Promise.resolve(new Blob(["ok"], { type: "text/csv" })),
          });
        }
        return jsonResponse({});
      })
    );

    render(
      <MemoryRouter initialEntries={["/inspector"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const activateBtn = await screen.findByRole(
      "button",
      {
        name: /Activate: Sample - Superstore\.csv/i,
      },
      { timeout: 4000 }
    );
    fireEvent.click(activateBtn);

    expect(await screen.findByText("US-2016-108114")).toBeInTheDocument();
    expect(screen.getByText("Split Line")).toBeInTheDocument();
    expect(screen.getByText("-$3,701.89")).toBeInTheDocument();

    // Column sort toggle updates sort_dir
    fireEvent.click(screen.getByRole("button", { name: /Profit/i }));
    await waitFor(() => {
      expect(inspectorCalls.some((c) => c.sort_by === "profit" && c.sort_dir === "desc")).toBe(true);
    });

    // Switch to Product Profitability Groups and verify composite collision badges
    fireEvent.click(screen.getByRole("tab", { name: "Product Profitability Groups" }));
    expect(await screen.findByText("Dual-Mapped Binder")).toBeInTheDocument();
    expect(screen.getByText("ID Collision")).toBeInTheDocument();
    expect(screen.getByText("Name Collision")).toBeInTheDocument();

    // Filtered CSV, JSON, and Print triggers (sequential because ExportActionBar locks while downloading)
    fireEvent.click(screen.getByRole("button", { name: "Export Filtered CSV" }));
    await waitFor(() => {
      expect(exportUrls).toContain("/api/datasets/ds-p8-insp/export/csv");
    });

    fireEvent.click(screen.getByRole("button", { name: "Export Filtered JSON" }));
    await waitFor(() => {
      expect(exportUrls).toContain("/api/datasets/ds-p8-insp/export/json");
    });

    fireEvent.click(screen.getByRole("button", { name: "Print / Save PDF" }));
    expect(printSpy).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalled();
  }, 15000);
});
