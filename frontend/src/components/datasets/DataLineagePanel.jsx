import { Badge, Card } from "../ui/index.js";
import { formatDateTime, formatNumber } from "../../utils/formatters.js";

function renderStageDetails(stage) {
  const d = stage.details || {};
  switch (stage.stage) {
    case "original_dataset":
      return (
        <ul className="pl-lineage-details">
          <li>
            <strong>Source:</strong> {d.display_name} ({d.source_type}
            {d.file_format ? ` • ${d.file_format.toUpperCase()}` : ""})
          </li>
          {d.sheet_name && (
            <li>
              <strong>Worksheet:</strong> <span className="mono">{d.sheet_name}</span>
            </li>
          )}
          {d.column_mapping_applied && (
            <li>
              <strong>Column Mapping:</strong> <Badge tone="info">User Confirmed</Badge>
            </li>
          )}
          <li>
            <strong>Original SHA-256:</strong>{" "}
            <span className="mono pl-small" title={d.source_sha256 || "Unavailable"}>
              {d.source_sha256 ? `${d.source_sha256.slice(0, 16)}…${d.source_sha256.slice(-8)}` : "N/A"}
            </span>
          </li>
          <li>
            <strong>Encoding &amp; Rows:</strong> <span className="mono">{d.encoding_detected}</span> •{" "}
            {formatNumber(d.row_count)} rows
          </li>
          <li>
            <strong>Source Modified:</strong>{" "}
            <Badge tone={d.source_modified ? "fail" : "pass"}>
              {d.source_modified ? "Modified" : "Unchanged (Read-Only)"}
            </Badge>
          </li>
        </ul>
      );
    case "validation":
      return (
        <ul className="pl-lineage-details">
          <li>
            <strong>Status:</strong>{" "}
            <Badge tone={d.validation_status === "PASS" ? "pass" : d.validation_status === "WARN" ? "warn" : "fail"}>
              {d.validation_status}
            </Badge>
          </li>
          <li>
            <strong>Schema:</strong> {d.required_columns} required columns
          </li>
          <li>
            <strong>Validated Rows:</strong> {formatNumber(d.rows_validated)}
          </li>
          <li>
            <strong>Non-Critical Warnings:</strong> {formatNumber(d.warning_count)}
          </li>
        </ul>
      );
    case "cleaning":
      return (
        <ul className="pl-lineage-details">
          <li>
            <strong>Rows Preserved:</strong> {formatNumber(d.rows_before)} → {formatNumber(d.rows_after)} (
            {formatNumber(d.rows_deleted)} deleted)
          </li>
          <li>
            <strong>Whitespace / NBSP Fixed:</strong>{" "}
            {formatNumber(d.whitespace_cells_normalized)} / {formatNumber(d.non_breaking_spaces_replaced)}
          </li>
          <li>
            <strong>US Postal Codes Padded:</strong> {formatNumber(d.postal_codes_padded)}
          </li>
          <li>
            <strong>Exact Duplicates Flagged:</strong> {formatNumber(d.exact_duplicates_flagged)}
          </li>
        </ul>
      );
    case "analytics":
      return (
        <ul className="pl-lineage-details">
          <li>
            <strong>Session Artifact:</strong> <span className="mono">{d.artifact || "cleaned.csv.gz"}</span>
          </li>
          <li>
            <strong>Active Analytics Rows:</strong> {formatNumber(d.active_rows)}
          </li>
          <li>
            <strong>Privacy Guard:</strong> Customer names &amp; PII excluded from lineage logs
          </li>
        </ul>
      );
    default:
      return null;
  }
}

export default function DataLineagePanel({ dataset }) {
  const lineage = dataset?.lineage;
  if (!dataset || !Array.isArray(lineage) || lineage.length === 0) return null;

  return (
    <Card
      title="Data Lineage & Processing Audit Trail"
      subtitle="Transparent four-stage lifecycle from immutable source file to active analytics snapshot."
      headerRight={<Badge tone="info">{lineage.length} Stages</Badge>}
    >
      <ol className="pl-lineage-grid" aria-label="Dataset processing lineage stages">
        {lineage.map((stage, idx) => (
          <li key={stage.stage} className="pl-lineage-step">
            <div className="pl-lineage-step-head">
              <span className="pl-lineage-step-num" aria-hidden="true">
                {idx + 1}
              </span>
              <div>
                <div style={{ fontWeight: 600 }}>{stage.label}</div>
                <div className="pl-small pl-muted">{formatDateTime(stage.timestamp)}</div>
              </div>
            </div>
            {renderStageDetails(stage)}
          </li>
        ))}
      </ol>
    </Card>
  );
}
