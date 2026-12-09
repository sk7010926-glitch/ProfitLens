import { useState } from "react";
import { Link } from "react-router-dom";
import * as exportApi from "../../api/exportApi.js";
import { Alert, Badge, Button, Card } from "../ui/index.js";
import { useFilters } from "../../context/FilterContext.jsx";
import { formatNumber } from "../../utils/formatters.js";

export default function DataCleaningSummaryPanel({ dataset }) {
  const { duplicateMode, setDuplicateMode } = useFilters();
  const [downloading, setDownloading] = useState(false);
  const [downloadErr, setDownloadErr] = useState("");

  if (!dataset || !dataset.cleaning_summary) return null;

  const cs = dataset.cleaning_summary;
  const ba = cs.before_after || {};

  async function handleDownloadCleaned() {
    if (downloading) return;
    setDownloading(true);
    setDownloadErr("");
    try {
      await exportApi.downloadCleanedDatasetCsv(dataset.dataset_id);
    } catch (err) {
      setDownloadErr(err?.message || "Failed to download cleaned CSV.");
    } finally {
      setDownloading(false);
    }
  }

  const deletedRows = ba.rows_deleted ?? 0;

  return (
    <Card
      title="Data Cleaning Summary (Non-Destructive)"
      subtitle="Original uploaded and built-in dataset files remain completely unchanged."
      headerRight={
        <Badge tone={deletedRows === 0 ? "pass" : "warn"}>
          {formatNumber(deletedRows)} Rows Deleted
        </Badge>
      }
    >
      <div className="pl-stack-md">
        <Alert tone="info">
          <strong>Source Preservation Guarantee:</strong> Cleaning produces a separate normalized
          session copy (<span className="mono">cleaned.csv.gz</span>). Neither{" "}
          <span className="mono">Sample - Superstore.csv</span> nor your original uploaded CSV is
          ever overwritten, and missing financial values are never invented or imputed.
        </Alert>

        <div className="pl-grid-4">
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Original Row Count</div>
            <div className="pl-stat-value">{formatNumber(ba.rows_before ?? dataset.row_count)}</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Cleaned Row Count</div>
            <div className="pl-stat-value">{formatNumber(ba.rows_after ?? dataset.row_count)}</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Deleted Rows</div>
            <div className="pl-stat-value">{formatNumber(ba.rows_deleted ?? 0)}</div>
            <div className="pl-stat-note">Financial rows preserved</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">US Postal Codes Padded</div>
            <div className="pl-stat-value">{formatNumber(cs.postal_codes_padded)}</div>
            <div className="pl-stat-note">
              Before: {formatNumber(ba.short_us_postal_codes_before ?? cs.postal_codes_padded)} →
              After: {formatNumber(ba.short_us_postal_codes_after ?? 0)}
            </div>
          </div>
        </div>

        <div className="pl-grid-4">
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Whitespace &amp; NBSP Normalized</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(cs.whitespace_cells_normalized)} cells /{" "}
              {formatNumber(cs.non_breaking_spaces_replaced)} NBSP
            </div>
            <div className="pl-stat-note">After normalization: 0 edge spaces</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Missing Text &amp; Ship Date</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(cs.missing_text_defaulted_unknown)} &quot;Unknown&quot; /{" "}
              {formatNumber(cs.missing_ship_date_rows)} Ship Date N/A
            </div>
            <div className="pl-stat-note">Missing Ship Dates kept unavailable</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Exact Business Duplicates</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(cs.exact_business_duplicate_pairs)} pair(s) /{" "}
              {formatNumber(cs.exact_business_duplicate_rows_flagged)} flagged row(s)
            </div>
            <div className="pl-stat-note">Row ID warnings: {formatNumber(cs.row_id_warnings)}</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Split Lines &amp; Product ID Collisions</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(cs.split_order_product_pairs)} split /{" "}
              {formatNumber(cs.product_id_multi_name_count)} IDs /{" "}
              {formatNumber(cs.product_name_multi_id_count)} Names
            </div>
            <div className="pl-stat-note">
              Non-pos rows: {formatNumber(cs.non_positive_sales_or_qty_rows)} | Ship &lt; Order:{" "}
              {formatNumber(cs.ship_before_order_rows)}
            </div>
          </div>
        </div>

        <div className="pl-row-between" style={{ paddingTop: 8, borderTop: "1px solid var(--border-subtle)" }}>
          <div className="pl-stack-sm">
            <span className="pl-label" id="dup-mode-label">
              Duplicate Handling Mode (Unified FilterState)
            </span>
            <div className="pl-segmented" role="radiogroup" aria-labelledby="dup-mode-label">
              <label className={`pl-segmented-option ${duplicateMode === "include" ? "active" : ""}`}>
                <input
                  type="radio"
                  name="duplicateMode"
                  value="include"
                  checked={duplicateMode === "include"}
                  onChange={() => setDuplicateMode("include")}
                />
                <span>Include Flagged Exact Duplicates</span>
              </label>
              <label className={`pl-segmented-option ${duplicateMode === "exclude" ? "active" : ""}`}>
                <input
                  type="radio"
                  name="duplicateMode"
                  value="exclude"
                  checked={duplicateMode === "exclude"}
                  onChange={() => setDuplicateMode("exclude")}
                />
                <span>Exclude Flagged Exact Duplicates</span>
              </label>
            </div>
          </div>

          <div className="pl-row-wrap">
            <Button variant="secondary" onClick={handleDownloadCleaned} loading={downloading}>
              Download Full Cleaned CSV (Unfiltered)
            </Button>
            <Link to="/dashboard">
              <Button>Open Analytics Dashboard (Phase 8)</Button>
            </Link>
          </div>
        </div>

        {downloadErr && <Alert tone="error">{downloadErr}</Alert>}
      </div>
    </Card>
  );
}
