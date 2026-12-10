import { formatDateTime, formatNumber } from "../../utils/formatters.js";

export default function PrintReportHeader({
  title = "ProfitLens Analytics Report",
  dataset,
  activeFilterCount = 0,
  duplicateMode = "include",
  rowCount = null,
}) {
  return (
    <div className="print-only pl-print-header" aria-hidden="true">
      <div className="pl-row-between">
        <div>
          <strong style={{ fontSize: 18 }}>{title}</strong>
          <div className="pl-small">
            Dataset: {dataset?.display_name || "Active Dataset"} • Duplicate Mode:{" "}
            {duplicateMode === "exclude" ? "Excluded" : "Included"} • Active Filters:{" "}
            {activeFilterCount}
            {rowCount !== null ? ` • Filtered Rows: ${formatNumber(rowCount)}` : ""}
          </div>
        </div>
        <div className="pl-small">Generated: {formatDateTime(new Date().toISOString())}</div>
      </div>
      {dataset?.data_health && (
        <div className="pl-small" style={{ marginTop: 4 }}>
          Data Health Score: {dataset.data_health.overall_score}/100 Original →{" "}
          {dataset.data_health.cleaned_score}/100 Cleaned ({dataset.data_health.cleaned_grade})
        </div>
      )}
    </div>
  );
}
