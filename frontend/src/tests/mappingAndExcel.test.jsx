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

const VERIFIED_ME = {
  user: {
    id: "u1",
    email: "p8b@example.com",
    full_name: "Mapping Analyst",
    email_verified: true,
    created_at: "2026-12-10T10:00:00Z",
  },
  quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
};

const REQUIRED_COLS = [
  "Row ID",
  "Order ID",
  "Order Date",
  "Ship Date",
  "Ship Mode",
  "Customer ID",
  "Customer Name",
  "Segment",
  "Country",
  "City",
  "State",
  "Postal Code",
  "Region",
  "Product ID",
  "Category",
  "Sub-Category",
  "Product Name",
  "Sales",
  "Quantity",
  "Discount",
  "Profit",
];

function makeMappedDetail() {
  return {
    dataset_id: "ds-xlsx-1",
    source_type: "upload",
    display_name: "sales_workbook.xlsx",
    validation_status: "PASS",
    encoding_used: "utf-8",
    parse_time_ms: 42,
    peak_rss_mb: 165.0,
    row_count: 10,
    compressed_size_bytes: 2048,
    created_at: "2026-12-10T12:00:00Z",
    expires_at: "2026-12-10T16:00:00Z",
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
    cleaning_summary: {
      before_after: { rows_before: 10, rows_after: 10, rows_deleted: 0 },
      postal_codes_padded: 0,
      whitespace_cells_normalized: 0,
      non_breaking_spaces_replaced: 0,
      missing_text_defaulted_unknown: 0,
      missing_ship_date_rows: 0,
      exact_business_duplicate_pairs: 0,
      exact_business_duplicate_rows_flagged: 0,
      row_id_warnings: 0,
      split_order_product_pairs: 0,
      product_id_multi_name_count: 0,
      product_name_multi_id_count: 0,
      non_positive_sales_or_qty_rows: 0,
      ship_before_order_rows: 0,
    },
    filter_bounds: {
      date_min: "2026-01-01",
      date_max: "2026-01-10",
      discount_min: 0,
      discount_max: 0.2,
      regions: ["West"],
      states: ["California"],
      categories: ["Technology"],
      sub_categories: ["Phones"],
      segments: ["Consumer"],
      ship_modes: ["Standard Class"],
    },
    lineage: [
      {
        stage: "original_dataset",
        label: "Original Dataset",
        timestamp: "2026-12-10T12:00:00Z",
        details: {
          source_type: "upload",
          display_name: "sales_workbook.xlsx",
          file_format: "xlsx",
          sheet_name: "Orders",
          column_mapping_applied: true,
          source_sha256: "ABC123DEF456",
          encoding_detected: "utf-8",
          row_count: 10,
          source_modified: false,
        },
      },
    ],
  };
}

describe("Phase 8B Smart Column Mapping (NF-01) & Excel Worksheet Modal (NF-02 / UX-AC-14)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens ColumnMappingModal for .xlsx, switches worksheets, blocks duplicate mapping, and confirms upload", async () => {
    const inspectedSheets = [];
    let uploadConfirmed = false;

    const fetchMock = vi.fn((url, init) => {
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") {
        return jsonResponse({ datasets: [], quota: VERIFIED_ME.quota });
      }
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/inspect-columns") {
        const sheet = init?.body?.get?.("sheet_name") || "Summary";
        inspectedSheets.push(sheet);
        const suggested = Object.fromEntries(REQUIRED_COLS.map((c) => [c, c === "Sales" ? "Revenue" : c]));
        const srcCols = REQUIRED_COLS.map((c) => (c === "Sales" ? "Revenue" : c));
        return jsonResponse({
          file_format: "xlsx",
          encoding_used: "utf-8",
          sheets: ["Summary", "Orders"],
          selected_sheet: sheet,
          source_columns: srcCols,
          required_columns: REQUIRED_COLS,
          suggested_mapping: suggested,
          confidence: Object.fromEntries(REQUIRED_COLS.map((c) => [c, c === "Sales" ? 0.65 : 1.0])),
          ambiguous_fields: ["Sales"],
          missing_required_columns: [],
          formula_errors_detected: sheet === "Summary" ? [{ excel_row_number: 2, column: "Revenue", value: "#REF!" }] : [],
          requires_confirmation: true,
          sample_rows: [{ "Order ID": "CA-1", Revenue: "120.00", "Customer Name": "[REDACTED]" }],
        });
      }
      if (url === "/api/datasets/upload") {
        expect(init.body.get("sheet_name")).toBe("Orders");
        expect(init.body.get("mapping_confirmed")).toBe("true");
        const parsedMap = JSON.parse(init.body.get("column_mapping"));
        expect(parsedMap.Sales).toBe("Revenue");
        uploadConfirmed = true;
        return jsonResponse(makeMappedDetail(), 201);
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);

    const { container } = render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    await screen.findByText(/Upload Custom Retail CSV \/ Excel/i);
    const fileInput = container.querySelector('input[type="file"]');

    // Reject unsupported spreadsheet format (.ods) safely
    const odsFile = new File(["ods"], "legacy.ods", { type: "application/vnd.oasis.opendocument.spreadsheet" });
    fireEvent.change(fileInput, { target: { files: [odsFile] } });
    expect(
      await screen.findByText(/Only \.csv, \.xlsx, \.xlsm, and \.xls files are supported\./i)
    ).toBeInTheDocument();

    // Select valid .xlsx -> opens ColumnMappingModal cleanly (never auto-uploads!)
    const xlsxFile = new File(["pkzip"], "sales_workbook.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.change(fileInput, { target: { files: [xlsxFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Validate File/i }));

    expect(
      await screen.findByText(/Confirm Spreadsheet Mapping — sales_workbook\.xlsx/i)
    ).toBeInTheDocument();
    expect(uploadConfirmed).toBe(false);
    expect(screen.getByText(/Excel Formula Errors Detected in Sample/i)).toBeInTheDocument();
    expect(screen.getByText("[REDACTED]")).toBeInTheDocument();

    // Switch worksheet to Orders and wait for async probe state update to complete
    const sheetSelect = screen.getByLabelText("Excel Worksheet");
    fireEvent.change(sheetSelect, { target: { value: "Orders" } });
    await waitFor(() => {
      expect(inspectedSheets).toContain("Orders");
      expect(sheetSelect).toHaveValue("Orders");
      expect(sheetSelect).not.toBeDisabled();
    });

    // Duplicate mapping check disables confirm button
    const profitSelect = screen.getByLabelText("Source column for Profit");
    fireEvent.change(profitSelect, { target: { value: "Revenue" } });
    expect(await screen.findByText(/Duplicate Source Column Mapping/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Confirm Mapping & Upload/i })).toBeDisabled();

    // Restore Profit -> Profit and confirm upload
    fireEvent.change(profitSelect, { target: { value: "Profit" } });
    fireEvent.click(screen.getByRole("button", { name: /Confirm Mapping & Upload/i }));

    await waitFor(() => expect(uploadConfirmed).toBe(true));
    expect(await screen.findByText(/User Confirmed/i)).toBeInTheDocument();
    expect(screen.getByText("XLSX")).toBeInTheDocument();
  }, 15000);

  it("opens ColumnMappingModal for .xlsm with read-only macro guard notice and .xls format badge", async () => {
    const fetchMock = vi.fn((url) => {
      if (url === "/api/auth/me") return jsonResponse(VERIFIED_ME);
      if (url === "/api/datasets") return jsonResponse({ datasets: [], quota: VERIFIED_ME.quota });
      if (url === "/api/datasets/error-reports") {
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      }
      if (url === "/api/datasets/inspect-columns") {
        const isXlsm = fetchMock.mock.calls.filter(([u]) => u === "/api/datasets/inspect-columns").length === 1;
        return jsonResponse({
          file_format: isXlsm ? "xlsm" : "xls",
          encoding_used: "utf-8",
          sheets: ["Orders"],
          selected_sheet: "Orders",
          source_columns: REQUIRED_COLS,
          required_columns: REQUIRED_COLS,
          suggested_mapping: Object.fromEntries(REQUIRED_COLS.map((c) => [c, c])),
          confidence: Object.fromEntries(REQUIRED_COLS.map((c) => [c, 1.0])),
          ambiguous_fields: [],
          missing_required_columns: [],
          formula_errors_detected: [],
          requires_confirmation: true,
          sample_rows: [{ "Order ID": "CA-1", "Customer Name": "[REDACTED]" }],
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

    await screen.findByText(/Upload Custom Retail CSV \/ Excel/i);
    const fileInput = container.querySelector('input[type="file"]');

    // Test .xlsm macro guard banner
    const xlsmFile = new File(["pk"], "macro_orders.xlsm", {
      type: "application/vnd.ms-excel.sheet.macroEnabled.12",
    });
    fireEvent.change(fileInput, { target: { files: [xlsmFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Validate File/i }));

    expect(await screen.findByText("Excel Macro (.xlsm)")).toBeInTheDocument();
    expect(screen.getByText(/Safe Read-Only Mode \(\.xlsm\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    // Test .xls format badge
    const xlsFile = new File(["ole2"], "legacy_orders.xls", { type: "application/vnd.ms-excel" });
    fireEvent.change(fileInput, { target: { files: [xlsFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Validate File/i }));
    expect(await screen.findByText("Excel 97-2003 (.xls)")).toBeInTheDocument();
  }, 15000);
});
