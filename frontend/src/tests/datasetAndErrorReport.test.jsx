import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProfitLensRoutes } from "../App.jsx";

function jsonResponse(payload, status = 200, headers = {}) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    text: () => Promise.resolve(JSON.stringify(payload)),
    json: () => Promise.resolve(payload),
  });
}

const VERIFIED_ME = {
  user: {
    id: "u1",
    email: "analyst@example.com",
    full_name: "Retail Analyst",
    email_verified: true,
    created_at: "2026-12-08T10:00:00Z",
  },
  quota: {
    active_datasets: 1,
    max_datasets: 3,
    storage_used_bytes: 512000,
    max_storage_bytes: 52428800,
  },
};

const BUILTIN_DETAIL = {
  dataset_id: "ds-superstore-1",
  source_type: "builtin",
  display_name: "Sample - Superstore.csv",
  validation_status: "WARN",
  encoding_used: "cp1252",
  parse_time_ms: 145,
  peak_rss_mb: 205.2,
  row_count: 9994,
  compressed_size_bytes: 485000,
  error_report_id: null,
  created_at: "2026-12-08T10:01:00Z",
  expires_at: "2026-12-08T12:01:00Z",
  validation_summary: {
    postal_codes_needing_padding: 438,
    whitespace_cells_with_edge_spaces: 16,
    non_breaking_spaces_detected: 427,
    missing_text_cells_total: 0,
    missing_text_by_column: {},
    missing_ship_date_rows: 0,
    row_id_warnings: 0,
    exact_business_duplicate_pairs: 1,
    exact_business_duplicate_extra_rows: 1,
    split_order_product_pairs: 7,
    product_id_multi_name_count: 32,
    product_name_multi_id_count: 16,
    customer_id_multi_name_count: 0,
    postal_codes_shared_across_cities: 0,
    non_positive_sales_rows: 0,
    non_positive_qty_rows: 0,
    non_positive_sales_or_qty_rows: 0,
    ship_before_order_rows: 0,
  },
  cleaning_summary: {
    postal_codes_padded: 438,
    whitespace_cells_normalized: 16,
    non_breaking_spaces_replaced: 427,
    missing_text_defaulted_unknown: 0,
    missing_ship_date_rows: 0,
    row_id_warnings: 0,
    exact_business_duplicate_pairs: 1,
    exact_business_duplicate_rows_flagged: 1,
    split_order_product_pairs: 7,
    product_id_multi_name_count: 32,
    product_name_multi_id_count: 16,
    non_positive_sales_or_qty_rows: 0,
    ship_before_order_rows: 0,
    before_after: {
      rows_before: 9994,
      rows_after: 9994,
      rows_deleted: 0,
      short_us_postal_codes_before: 438,
      short_us_postal_codes_after: 0,
    },
  },
  warnings: [
    {
      code: "ENCODING_FALLBACK_CP1252",
      severity: "WARN",
      message: "Decoded using cp1252 fallback and normalized to UTF-8.",
    },
  ],
  filter_bounds: {
    date_min: "2014-01-03",
    date_max: "2017-12-30",
    discount_min: 0.0,
    discount_max: 0.8,
    regions: ["Central", "East", "South", "West"],
    states: ["California"],
    categories: ["Furniture", "Office Supplies", "Technology"],
    sub_categories: ["Chairs"],
    segments: ["Consumer"],
    ship_modes: ["Standard Class"],
  },
};

describe("Dataset hub, validation error reporting, cleaning summary & downloads", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("loads built-in dataset, displays WARN & cleaning summary, toggles duplicate mode, and downloads cleaned CSV", async () => {
    const createObjUrl = vi.fn(() => "blob:cleaned");
    const revokeObjUrl = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: createObjUrl, revokeObjectURL: revokeObjUrl });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") return jsonResponse({ datasets: [], quota: VERIFIED_ME.quota });
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/builtin") return jsonResponse(BUILTIN_DETAIL, 201);
      if (url === "/api/datasets/ds-superstore-1/export/cleaned-csv") {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ "Content-Disposition": 'attachment; filename="profitlens_cleaned.csv"' }),
          blob: () => Promise.resolve(new Blob(["Row ID,Order ID\n1,CA-1"], { type: "text/csv" })),
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const loadBtn = await screen.findByRole("button", { name: /Load Built-In Superstore Dataset/i });
    fireEvent.click(loadBtn);

    expect(await screen.findByText(/WARN — Loaded with non-critical notices/i)).toBeInTheDocument();
    expect(screen.getByText(/ENCODING_FALLBACK_CP1252/i)).toBeInTheDocument();
    expect(screen.getByText(/Source Preservation Guarantee:/i)).toBeInTheDocument();
    expect(screen.getByText(/1 pair\(s\) \/ 1 flagged row\(s\)/i)).toBeInTheDocument();

    // Toggle duplicate mode to Exclude and check header badge updates cleanly
    const excludeRadio = screen.getByLabelText(/Exclude Flagged Exact Duplicates/i);
    fireEvent.click(excludeRadio);
    expect(screen.getByText("Dup: Excluded")).toBeInTheDocument();

    // Trigger cleaned CSV export download
    fireEvent.click(screen.getByRole("button", { name: /Download Full Cleaned CSV/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/datasets/ds-superstore-1/export/cleaned-csv",
        expect.objectContaining({ method: "GET", credentials: "include" })
      );
    });
  });

  it("handles FAIL rejected CSV upload, incomplete scan banner, pagination, filtering & report CSV download", async () => {
    const createObjUrl = vi.fn(() => "blob:report");
    const revokeObjUrl = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: createObjUrl, revokeObjectURL: revokeObjUrl });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const page1Report = {
      report_id: "rep-999",
      dataset_id: null,
      source_type: "upload",
      display_name: "broken_sales.csv",
      validation_status: "FAIL",
      validation_incomplete: true,
      incomplete_reason: "CSV parsing stopped cleanly at row 120 due to malformed quoting.",
      total_errors: 55,
      affected_rows: 52,
      errors_by_column: { Sales: 35, "Order Date": 20 },
      errors_by_type: { invalid_number: 35, invalid_date: 20 },
      compressed_size_bytes: 2048,
      page: 1,
      page_size: 50,
      filtered_total_errors: 55,
      total_pages: 2,
      created_at: "2026-12-08T10:05:00Z",
      expires_at: "2026-12-08T11:05:00Z",
      items: [
        {
          error_index: 1,
          csv_row_number: 12,
          excel_row_number: 10,
          column_name: "Sales",
          invalid_value: "bad_num",
          error_code: "INVALID_NUMERIC",
          error_type: "invalid_number",
          description: "Sales must be a finite numeric value.",
          suggested_correction: "Provide a valid decimal number without currency symbols.",
        },
      ],
    };

    const page2Report = {
      ...page1Report,
      page: 2,
      items: [
        {
          error_index: 51,
          csv_row_number: 88,
          excel_row_number: null,
          column_name: "Order Date",
          invalid_value: "[REDACTED]",
          error_code: "INVALID_DATE",
          error_type: "invalid_date",
          description: "Unrecognized Order Date format.",
          suggested_correction: "Use YYYY-MM-DD or M/D/YYYY.",
        },
      ],
    };

    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") return jsonResponse({ datasets: [], quota: VERIFIED_ME.quota });
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({
          reports: [
            {
              report_id: "rep-999",
              dataset_id: null,
              source_type: "upload",
              display_name: "broken_sales.csv",
              validation_status: "FAIL",
              validation_incomplete: true,
              incomplete_reason: page1Report.incomplete_reason,
              total_errors: 55,
              affected_rows: 52,
              compressed_size_bytes: 2048,
              created_at: "2026-12-08T10:05:00Z",
              expires_at: "2026-12-08T11:05:00Z",
            },
          ],
          quota: { active_reports: 1, max_reports: 10, storage_used_bytes: 2048 },
        });
      }
      if (url === "/api/datasets/upload") {
        return jsonResponse(
          {
            code: "VALIDATION_FAILED",
            message: "CSV upload rejected with 55 validation error(s) across 52 row(s).",
            details: page1Report.items,
            error_report: { report_id: "rep-999", total_errors: 55 },
          },
          422
        );
      }
      if (url.startsWith("/api/datasets/error-reports/rep-999?")) {
        if (url.includes("column=Sales")) {
          return jsonResponse({ ...page1Report, filtered_total_errors: 35, total_pages: 1 });
        }
        if (url.includes("page=2")) {
          return jsonResponse(page2Report);
        }
        return jsonResponse(page1Report);
      }
      if (url === "/api/datasets/error-reports/rep-999/download") {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ "Content-Disposition": 'attachment; filename="validation_error_report_rep-999.csv"' }),
          blob: () => Promise.resolve(new Blob(["csv_row_number,column_name\n12,Sales"], { type: "text/csv" })),
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const uploadBtn = await screen.findByRole("button", { name: /Upload & Validate CSV/i });
    const fileInput = container.querySelector('input[type="file"]');
    expect(fileInput).not.toBeNull();
    const csvFile = new File(["Order ID,Sales\n1,bad"], "broken_sales.csv", { type: "text/csv" });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    fireEvent.click(uploadBtn);

    expect(await screen.findByText(/Incomplete Validation Scan/i)).toBeInTheDocument();
    expect(screen.getByText(/bad_num/i)).toBeInTheDocument();

    // Paginate to Page 2 (shows missing Excel Row # as N/A + redacted value)
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText(/\[REDACTED\]/i)).toBeInTheDocument();
    expect(screen.getByText("N/A")).toBeInTheDocument();

    // Filter by Column "Sales"
    fireEvent.click(screen.getByRole("button", { name: /Sales.*\(35\)/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("column=Sales"),
        expect.anything()
      );
    });

    // Download CSV Error Report even for rejected upload
    fireEvent.click(screen.getByRole("button", { name: /Download Complete CSV Error Report/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/datasets/error-reports/rep-999/download",
        expect.anything()
      );
    });
  });

  it("blocks unverified users from loading/uploading and guards stale dataset responses", async () => {
    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") {
        return jsonResponse({
          user: { ...VERIFIED_ME.user, email_verified: false },
          quota: VERIFIED_ME.quota,
        });
      }
      if (url === "/api/datasets") {
        return jsonResponse({
          datasets: [
            {
              dataset_id: "ds-old",
              source_type: "upload",
              display_name: "old.csv",
              encoding_used: "utf-8",
              row_count: 10,
              compressed_size_bytes: 500,
              created_at: "2026-12-08T10:00:00Z",
              last_accessed_at: "2026-12-08T10:00:00Z",
              expires_at: "2026-12-08T12:00:00Z",
            },
          ],
          quota: VERIFIED_ME.quota,
        });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/ds-old") {
        return jsonResponse({ code: "SESSION_NOT_FOUND", message: "Expired" }, 404);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(
      await screen.findByText(/Email verification required to load or upload datasets/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Load Built-In Superstore Dataset/i })).toBeDisabled();

    // Selecting an expired dataset shows 404 recovery banner cleanly
    fireEvent.click(await screen.findByRole("button", { name: "Open" }));
    expect(await screen.findByText(/Dataset Session Expired or Unavailable/i)).toBeInTheDocument();
  });
});
