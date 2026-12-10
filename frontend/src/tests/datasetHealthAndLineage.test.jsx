import { fireEvent, render, screen } from "@testing-library/react";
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

const SAMPLE_DETAIL = {
  dataset_id: "ds-health-1",
  source_type: "builtin",
  display_name: "Sample - Superstore.csv",
  validation_status: "WARN",
  encoding_used: "cp1252",
  parse_time_ms: 95,
  peak_rss_mb: 164.2,
  row_count: 9994,
  compressed_size_bytes: 310240,
  created_at: "2026-12-10T10:00:00Z",
  expires_at: "2026-12-10T14:00:00Z",
  warnings: [{ code: "EXACT_DUPLICATE", severity: "WARN", message: "1 exact duplicate flagged" }],
  validation_summary: {
    whitespace_cells_with_edge_spaces: 4,
    non_breaking_spaces_detected: 427,
    postal_codes_needing_padding: 438,
    postal_codes_shared_across_cities: 2,
    missing_text_cells_total: 0,
    missing_text_by_column: {},
    missing_ship_date_rows: 0,
  },
  cleaning_summary: {
    before_after: {
      rows_before: 9994,
      rows_after: 9994,
      rows_deleted: 0,
      short_us_postal_codes_before: 438,
      short_us_postal_codes_after: 0,
    },
    postal_codes_padded: 438,
    whitespace_cells_normalized: 4,
    non_breaking_spaces_replaced: 427,
    missing_text_defaulted_unknown: 0,
    missing_ship_date_rows: 0,
    exact_business_duplicate_pairs: 1,
    exact_business_duplicate_rows_flagged: 1,
    row_id_warnings: 0,
    split_order_product_pairs: 7,
    product_id_multi_name_count: 32,
    product_name_multi_id_count: 16,
    non_positive_sales_or_qty_rows: 0,
    ship_before_order_rows: 0,
  },
  filter_bounds: {
    date_min: "2014-01-03",
    date_max: "2017-12-30",
    discount_min: 0,
    discount_max: 0.8,
    regions: ["West", "East"],
    states: ["California", "New York"],
    categories: ["Furniture", "Technology"],
    sub_categories: ["Chairs", "Phones"],
    segments: ["Consumer"],
    ship_modes: ["Standard Class"],
  },
  data_health: {
    overall_score: 91.6,
    cleaned_score: 96.4,
    grade: "Excellent",
    cleaned_grade: "Excellent",
    formula_weights: {
      completeness: 0.25,
      encoding_hygiene: 0.25,
      key_integrity: 0.25,
      domain_validity: 0.25,
    },
    sub_scores: {
      completeness: 100.0,
      encoding_hygiene: 86.3,
      key_integrity: 80.1,
      domain_validity: 100.0,
    },
    cleaned_sub_scores: {
      completeness: 100.0,
      encoding_hygiene: 100.0,
      key_integrity: 80.1,
      domain_validity: 100.0,
    },
    deductions: {
      missing_text_cells_total: 0,
      missing_ship_date_rows: 0,
      cp1252_fallback: true,
      whitespace_cells_with_edge_spaces: 4,
      non_breaking_spaces_detected: 427,
      postal_codes_needing_padding: 438,
      exact_business_duplicate_extra_rows: 1,
      row_id_warnings: 0,
      identifier_collisions_total: 48,
      non_positive_sales_or_qty_rows: 0,
      ship_before_order_rows: 0,
    },
    note: "Measures structural data quality only, not financial profitability.",
  },
  lineage: [
    {
      stage: "original_dataset",
      label: "Original Dataset",
      timestamp: "2026-12-10T10:00:00Z",
      details: {
        source_type: "builtin",
        display_name: "Sample - Superstore.csv",
        source_sha256: "58FB59C63089E564D835E4AABE19D371757DE1137A5BF1888243AE386C4B7A97",
        encoding_detected: "cp1252",
        row_count: 9994,
        source_modified: false,
      },
    },
    {
      stage: "validation",
      label: "Schema & Business Validation",
      timestamp: "2026-12-10T10:00:00Z",
      details: { validation_status: "WARN", required_columns: 21, rows_validated: 9994, warning_count: 1 },
    },
    {
      stage: "cleaning",
      label: "Non-Destructive Cleaning & Flagging",
      timestamp: "2026-12-10T10:00:00Z",
      details: {
        rows_before: 9994,
        rows_after: 9994,
        rows_deleted: 0,
        whitespace_cells_normalized: 4,
        non_breaking_spaces_replaced: 427,
        postal_codes_padded: 438,
        exact_duplicates_flagged: 1,
      },
    },
    {
      stage: "analytics",
      label: "Analytics & Export Ready",
      timestamp: "2026-12-10T10:00:00Z",
      details: { dataset_id: "ds-health-1", artifact: "cleaned.csv.gz", active_rows: 9994 },
    },
  ],
};

describe("Phase 8 Dataset Hub — Data Health Score (FU-01) and Data Lineage (FU-02)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders explainable Data Health Score and 4-stage Data Lineage without rescanning CSV", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url) => {
        if (url === "/api/auth/me") {
          return jsonResponse({
            user: { id: "u1", email: "a@b.com", full_name: "Analyst", email_verified: true, created_at: "2026-12-10T09:00:00Z" },
            quota: { active_datasets: 0, max_datasets: 3, storage_used_bytes: 0, max_storage_bytes: 52428800 },
          });
        }
        if (url === "/api/datasets/builtin") {
          return jsonResponse(SAMPLE_DETAIL, 201);
        }
        if (url === "/api/datasets") {
          return jsonResponse({
            datasets: [SAMPLE_DETAIL],
            quota: { active_datasets: 1, max_datasets: 3, storage_used_bytes: 310240, max_storage_bytes: 52428800 },
          });
        }
        return jsonResponse({ reports: [], quota: { active_reports: 0, max_reports: 10, storage_used_bytes: 0 } });
      })
    );

    render(
      <MemoryRouter initialEntries={["/dataset"]}>
        <ProfitLensRoutes />
      </MemoryRouter>
    );

    const loadBtn = await screen.findByRole("button", { name: /Load Built-In Superstore/i });
    fireEvent.click(loadBtn);

    expect(
      await screen.findByText(/Data Health Score \(Explainable Quality Index\)/i)
    ).toBeInTheDocument();
    expect(screen.getByText("91.6 / 100")).toBeInTheDocument();
    expect(screen.getByText("96.4 / 100")).toBeInTheDocument();
    expect(screen.getByText(/Measures structural data quality only/i)).toBeInTheDocument();

    expect(screen.getByText(/Data Lineage & Processing Audit Trail/i)).toBeInTheDocument();
    expect(screen.getByText(/Unchanged \(Read-Only\)/i)).toBeInTheDocument();
    expect(screen.getByText(/58FB59C63089E564/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open Analytics Dashboard" })).toBeInTheDocument();
  });
});
