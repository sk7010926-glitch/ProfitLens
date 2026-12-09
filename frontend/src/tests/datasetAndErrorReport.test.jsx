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

    // Filter by Column "Sales", Error Type chip, and switch Page Size (25)
    fireEvent.click(screen.getByRole("button", { name: /Sales.*\(35\)/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("column=Sales"),
        expect.anything()
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /invalid_date.*\(20\)/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("error_type=invalid_date"),
        expect.anything()
      );
    });

    const pageSizeSelect = screen.getByLabelText("Rows per page");
    fireEvent.change(pageSizeSelect, { target: { value: "25" } });
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("page_size=25"),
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

  it("prevents stale out-of-order selectDataset from overwriting newer loadBuiltin (DEF-02)", async () => {
    let resolveSlowDetail;
    const slowPromise = new Promise((resolve) => {
      resolveSlowDetail = resolve;
    });

    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/health") return jsonResponse({ status: "ok", max_upload_size_mb: 25 });
      if (url === "/api/datasets") {
        return jsonResponse({
          datasets: [
            {
              dataset_id: "ds-slow",
              source_type: "upload",
              display_name: "stale_slow.csv",
              encoding_used: "utf-8",
              row_count: 5,
              compressed_size_bytes: 200,
              created_at: "2026-12-08T09:00:00Z",
              last_accessed_at: "2026-12-08T09:00:00Z",
              expires_at: "2026-12-08T11:00:00Z",
            },
          ],
          quota: VERIFIED_ME.quota,
        });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/ds-slow") return slowPromise;
      if (url === "/api/datasets/builtin") return jsonResponse(BUILTIN_DETAIL, 201);
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    // Trigger slow selectDataset first, then immediately trigger loadBuiltin
    fireEvent.click(await screen.findByRole("button", { name: "Open" }));
    fireEvent.click(screen.getByRole("button", { name: /Load Built-In Superstore Dataset/i }));

    expect(await screen.findByText(/Sample - Superstore\.csv • Session expires/i)).toBeInTheDocument();

    // Now resolve the earlier slow selectDataset late — activeDataset must stay Superstore!
    resolveSlowDetail({
      ok: true,
      status: 200,
      headers: new Headers(),
      text: () =>
        Promise.resolve(
          JSON.stringify({ ...BUILTIN_DETAIL, dataset_id: "ds-slow", display_name: "stale_slow.csv", row_count: 5 })
        ),
    });

    await waitFor(() => {
      expect(screen.queryByText(/stale_slow\.csv • Session expires/i)).not.toBeInTheDocument();
    });
    expect(screen.getByText(/Sample - Superstore\.csv • Session expires/i)).toBeInTheDocument();
  });

  it("enforces runtime /api/health upload limit, semantic browse button, drag/drop, delete modal & HTTP 409/413/429/503/403 states (DEF-04..DEF-06)", async () => {
    let deleteCalled = 0;
    let uploadBehavior = "409";
    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/health") {
        return jsonResponse({ status: "ok", max_upload_size_mb: 5 });
      }
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") {
        return jsonResponse({
          datasets: [
            {
              dataset_id: "ds-1",
              source_type: "upload",
              display_name: "custom.csv",
              encoding_used: "utf-8",
              row_count: 100,
              compressed_size_bytes: 1000,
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
      if (url === "/api/datasets/ds-1" && init?.method === "DELETE") {
        deleteCalled += 1;
        return jsonResponse({ dataset_id: "ds-1", status: "deleted", message: "Dataset deleted successfully." });
      }
      if (url === "/api/datasets/ds-1") {
        return jsonResponse({ code: "DATASET_ACCESS_DENIED", message: "You do not have permission." }, 403);
      }
      if (url === "/api/datasets/builtin") {
        return jsonResponse({
          ...BUILTIN_DETAIL,
          cleaning_summary: {
            ...BUILTIN_DETAIL.cleaning_summary,
            before_after: { ...BUILTIN_DETAIL.cleaning_summary.before_after, rows_deleted: 2 },
          },
        });
      }
      if (url === "/api/datasets/upload") {
        if (uploadBehavior === "409") return jsonResponse({ code: "QUOTA_EXCEEDED", message: "Dataset limit reached." }, 409);
        if (uploadBehavior === "413") return jsonResponse({ code: "PAYLOAD_TOO_LARGE", message: "Exceeds 5 MB." }, 413);
        if (uploadBehavior === "429") return jsonResponse({ code: "RATE_LIMIT_EXCEEDED", message: "Upload rate limit hit." }, 429, { "Retry-After": "30" });
        if (uploadBehavior === "503") return jsonResponse({ code: "SERVICE_BUSY", message: "Server busy." }, 503);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    // Verify dynamic 5 MB limit from /api/health & semantic Browse button (outside <label>)
    expect(await screen.findByText(/Max size: 5 MB/i)).toBeInTheDocument();
    const browseBtn = screen.getByRole("button", { name: "Browse CSV File" });
    expect(browseBtn.closest("label")).toBeNull();
    expect(browseBtn).not.toBeDisabled();

    // Client-side checks: non-.csv, empty file, and >5 MB oversized file
    const fileInput = container.querySelector('input[type="file"]');
    fireEvent.change(fileInput, { target: { files: [new File(["hello"], "bad.txt", { type: "text/plain" })] } });
    expect(await screen.findByText(/Only \.csv files are supported\./i)).toBeInTheDocument();

    fireEvent.change(fileInput, { target: { files: [new File([""], "empty.csv", { type: "text/csv" })] } });
    expect(await screen.findByText(/Selected CSV file is empty\./i)).toBeInTheDocument();

    const sixMbFile = new File(["a"], "too_big.csv", { type: "text/csv" });
    Object.defineProperty(sixMbFile, "size", { value: 6 * 1024 * 1024 });
    fireEvent.change(fileInput, { target: { files: [sixMbFile] } });
    expect(await screen.findByText(/File exceeds the maximum upload size of 5 MB\./i)).toBeInTheDocument();

    // Drag-and-drop CSV upload across 409 -> 413 -> 429 -> 503 error alerts
    const dropzone = screen.getByRole("region", { name: /CSV file upload dropzone/i });
    const smallCsv = new File(["Order ID,Sales\n1,10"], "drop.csv", { type: "text/csv" });

    for (const [behavior, titleRe] of [
      ["409", /Quota or Conflict Limit Reached/i],
      ["413", /File Too Large/i],
      ["429", /Rate Limit Exceeded/i],
      ["503", /Service Temporarily Busy/i],
    ]) {
      uploadBehavior = behavior;
      fireEvent.drop(dropzone, { dataTransfer: { files: [smallCsv] } });
      expect(await screen.findByText(titleRe)).toBeInTheDocument();
    }

    // 403 Access Denied when opening unauthorized dataset
    fireEvent.click(screen.getByRole("button", { name: "Open" }));
    expect(await screen.findByText(/Access Denied/i)).toBeInTheDocument();

    // Delete modal cancel vs confirm
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(deleteCalled).toBe(0);

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(await screen.findByRole("button", { name: /Confirm Delete/i }));
    await waitFor(() => expect(deleteCalled).toBe(1));

    // Verify dynamic rows_deleted badge (DEF-06)
    fireEvent.click(screen.getByRole("button", { name: /Load Built-In Superstore Dataset/i }));
    expect(await screen.findByText("2 Rows Deleted")).toBeInTheDocument();
  }, 15000);

  it("handles unavailable /api/health upload configuration without hardcoded 25 MB limit", async () => {
    const fetchMock = vi.fn((url) => {
      if (url === "/api/health") return Promise.reject(new Error("Health unavailable"));
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") return jsonResponse({ datasets: [], quota: VERIFIED_ME.quota });
      if (url === "/api/datasets/error-reports") return jsonResponse({ reports: [] });
      if (url === "/api/datasets/upload") {
        return jsonResponse({ code: "PAYLOAD_TOO_LARGE", message: "Exceeds server limit." }, 413);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText(/Server-enforced size limit/i)).toBeInTheDocument();
    expect(screen.queryByText(/25 MB/i)).not.toBeInTheDocument();

    const fileInput = container.querySelector('input[type="file"]');
    const largeCsv = new File(["Order ID,Sales\n1,10"], "large.csv", { type: "text/csv" });
    Object.defineProperty(largeCsv, "size", { value: 30 * 1024 * 1024 });
    fireEvent.change(fileInput, { target: { files: [largeCsv] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Validate CSV/i }));
    expect(await screen.findByText(/File Too Large/i)).toBeInTheDocument();
  }, 15000);
});
