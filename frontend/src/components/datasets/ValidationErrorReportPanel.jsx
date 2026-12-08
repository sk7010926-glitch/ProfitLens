import { useState } from "react";
import * as errorReportApi from "../../api/errorReportApi.js";
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  LoadingSkeleton,
  PaginationControls,
} from "../ui/index.js";
import { formatDateTime, formatNumber } from "../../utils/formatters.js";

export default function ValidationErrorReportPanel({
  report,
  query,
  loading,
  error,
  onQueryChange,
}) {
  const [downloading, setDownloading] = useState(false);
  const [downloadErr, setDownloadErr] = useState("");

  if (error) {
    return (
      <Card title="Validation Error Report">
        <Alert tone="error" title="Unable to load validation error report">
          <p style={{ margin: 0 }}>
            {error.status === 404
              ? "This validation error report has expired or been removed."
              : error.message}
          </p>
        </Alert>
      </Card>
    );
  }

  if (loading && !report) {
    return (
      <Card title="Validation Error Report">
        <LoadingSkeleton rows={5} />
      </Card>
    );
  }

  if (!report) return null;

  const byColEntries = Object.entries(report.errors_by_column || {});
  const byTypeEntries = Object.entries(report.errors_by_type || {});

  async function handleDownloadCsv() {
    if (downloading) return;
    setDownloading(true);
    setDownloadErr("");
    try {
      await errorReportApi.downloadErrorReportCsv(report.report_id);
    } catch (err) {
      setDownloadErr(err?.message || "Unable to download validation error report CSV.");
    } finally {
      setDownloading(false);
    }
  }

  const columns = [
    {
      key: "csv_row_number",
      label: "CSV Row #",
      className: "tabular-nums",
      render: (row) => formatNumber(row.csv_row_number),
    },
    {
      key: "excel_row_number",
      label: "Excel Row #",
      className: "tabular-nums",
      render: (row) => (row.excel_row_number != null ? formatNumber(row.excel_row_number) : "N/A"),
    },
    {
      key: "column_name",
      label: "Column",
      render: (row) => <strong>{row.column_name}</strong>,
    },
    {
      key: "invalid_value",
      label: "Invalid Value (Privacy Protected)",
      render: (row) => <span className="mono">{row.invalid_value || "(empty)"}</span>,
    },
    {
      key: "error_code",
      label: "Error Code / Type",
      render: (row) => (
        <div className="pl-stack-sm" style={{ gap: 4 }}>
          <Badge tone="fail">{row.error_code}</Badge>
          <span className="pl-small pl-muted">{row.error_type}</span>
        </div>
      ),
    },
    {
      key: "description",
      label: "Description",
      render: (row) => row.description,
    },
    {
      key: "suggested_correction",
      label: "Suggested Correction",
      render: (row) => row.suggested_correction,
    },
  ];

  return (
    <Card
      title={`Validation Error Report — ${report.display_name}`}
      subtitle={`Report ID: ${report.report_id} • Expires ${formatDateTime(report.expires_at)}`}
      headerRight={
        <div className="pl-row-wrap">
          <Badge tone={report.validation_status === "FAIL" ? "fail" : "warn"}>
            {report.validation_status}
          </Badge>
          <Button variant="secondary" size="sm" onClick={handleDownloadCsv} loading={downloading}>
            Download Complete CSV Error Report
          </Button>
        </div>
      }
    >
      <div className="pl-stack-md">
        {report.validation_incomplete && (
          <Alert tone="warn" title="Incomplete Validation Scan">
            <p style={{ margin: 0 }}>
              {report.incomplete_reason ||
                "Malformed CSV structure prevented a complete scan of all rows. Fix structural issues and re-upload to inspect any remaining rows."}
            </p>
          </Alert>
        )}

        {downloadErr && <Alert tone="error">{downloadErr}</Alert>}

        <div className="pl-grid-4">
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Total Discoverable Errors</div>
            <div className="pl-stat-value">{formatNumber(report.total_errors)}</div>
          </div>
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Total Affected Rows</div>
            <div className="pl-stat-value">{formatNumber(report.affected_rows)}</div>
          </div>
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Matching Current Filter</div>
            <div className="pl-stat-value">{formatNumber(report.filtered_total_errors)}</div>
          </div>
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Report Pages (Default 50/page)</div>
            <div className="pl-stat-value">{formatNumber(report.total_pages)}</div>
          </div>
        </div>

        {(byColEntries.length > 0 || byTypeEntries.length > 0) && (
          <div className="pl-grid-2">
            <div className="pl-stack-sm">
              <span className="pl-label">Filter by Column</span>
              <div className="pl-chip-list">
                <button
                  type="button"
                  className={`pl-chip-btn ${!query.column ? "active" : ""}`}
                  onClick={() => onQueryChange({ ...query, page: 1, column: "" })}
                >
                  All Columns
                </button>
                {byColEntries.map(([col, count]) => (
                  <button
                    key={col}
                    type="button"
                    className={`pl-chip-btn ${query.column === col ? "active" : ""}`}
                    onClick={() =>
                      onQueryChange({
                        ...query,
                        page: 1,
                        column: query.column === col ? "" : col,
                      })
                    }
                  >
                    <span>{col}</span>
                    <span className="tabular-nums">({formatNumber(count)})</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="pl-stack-sm">
              <span className="pl-label">Filter by Error Type</span>
              <div className="pl-chip-list">
                <button
                  type="button"
                  className={`pl-chip-btn ${!query.errorType ? "active" : ""}`}
                  onClick={() => onQueryChange({ ...query, page: 1, errorType: "" })}
                >
                  All Types
                </button>
                {byTypeEntries.map(([etype, count]) => (
                  <button
                    key={etype}
                    type="button"
                    className={`pl-chip-btn ${query.errorType === etype ? "active" : ""}`}
                    onClick={() =>
                      onQueryChange({
                        ...query,
                        page: 1,
                        errorType: query.errorType === etype ? "" : etype,
                      })
                    }
                  >
                    <span>{etype}</span>
                    <span className="tabular-nums">({formatNumber(count)})</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        <DataTable
          columns={columns}
          rows={report.items || []}
          rowKey={(row) => `${row.error_index}-${row.csv_row_number}-${row.column_name}`}
          emptyMessage="No validation errors match the selected column/type filters."
        />

        <PaginationControls
          page={report.page}
          totalPages={report.total_pages}
          totalItems={report.filtered_total_errors}
          pageSize={report.page_size}
          disabled={loading}
          onPageChange={(nextPage) => onQueryChange({ ...query, page: nextPage })}
          onPageSizeChange={(nextSize) =>
            onQueryChange({ ...query, page: 1, pageSize: nextSize })
          }
        />
      </div>
    </Card>
  );
}
