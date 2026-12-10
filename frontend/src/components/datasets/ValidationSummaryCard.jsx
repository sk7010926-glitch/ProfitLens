import { Alert, Badge, Card } from "../ui/index.js";
import DataHealthScoreCard from "./DataHealthScoreCard.jsx";
import { formatBytes, formatDateTime, formatNumber } from "../../utils/formatters.js";

function statusTone(status) {
  if (status === "PASS") return "pass";
  if (status === "WARN") return "warn";
  return "fail";
}

function statusLabel(status) {
  if (status === "PASS") return "PASS — Validated cleanly";
  if (status === "WARN") return "WARN — Loaded with non-critical notices";
  return "FAIL — Validation errors detected";
}

export default function ValidationSummaryCard({ dataset }) {
  if (!dataset) return null;

  const summary = dataset.validation_summary || {};
  const missingByCol = summary.missing_text_by_column || {};
  const warnings = dataset.warnings || [];

  return (
    <Card
      title="Validation Summary"
      subtitle={`${dataset.display_name} • Session expires ${formatDateTime(dataset.expires_at)}`}
      headerRight={
        <Badge tone={statusTone(dataset.validation_status)}>
          {statusLabel(dataset.validation_status)}
        </Badge>
      }
    >
      <div className="pl-stack-md">
        <div className="pl-grid-4">
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Validated Rows</div>
            <div className="pl-stat-value">{formatNumber(dataset.row_count)}</div>
            <div className="pl-stat-note">21 required columns</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Encoding Detected</div>
            <div className="pl-stat-value mono">{dataset.encoding_used}</div>
            <div className="pl-stat-note">Normalized to UTF-8</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Parse Duration</div>
            <div className="pl-stat-value">{formatNumber(dataset.parse_time_ms)} ms</div>
            <div className="pl-stat-note">Peak RSS: {dataset.peak_rss_mb} MB</div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Compressed Artifact</div>
            <div className="pl-stat-value">{formatBytes(dataset.compressed_size_bytes)}</div>
            <div className="pl-stat-note">Created {formatDateTime(dataset.created_at)}</div>
          </div>
        </div>

        <div className="pl-grid-3">
          <div className="pl-stat-tile">
            <div className="pl-stat-label">Whitespace &amp; Non-Breaking Spaces</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(summary.whitespace_cells_with_edge_spaces)} edge /{" "}
              {formatNumber(summary.non_breaking_spaces_detected)} NBSP
            </div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">US Postal Codes Needing 5-Digit Pad</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(summary.postal_codes_needing_padding)}
            </div>
            <div className="pl-stat-note">
              Shared across cities: {formatNumber(summary.postal_codes_shared_across_cities)}
            </div>
          </div>

          <div className="pl-stat-tile">
            <div className="pl-stat-label">Missing Text &amp; Ship Date</div>
            <div className="pl-stat-value" style={{ fontSize: 16 }}>
              {formatNumber(summary.missing_text_cells_total)} text /{" "}
              {formatNumber(summary.missing_ship_date_rows)} Ship Date
            </div>
            {Object.keys(missingByCol).length > 0 && (
              <div className="pl-stat-note">
                {Object.entries(missingByCol)
                  .map(([col, cnt]) => `${col}: ${cnt}`)
                  .join(", ")}
              </div>
            )}
          </div>
        </div>

        {warnings.length > 0 && (
          <Alert tone="warn" title={`Non-Critical Validation Warnings (${warnings.length})`}>
            <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
              {warnings.map((w, idx) => (
                <li key={`${w.code}-${idx}`} className="pl-small">
                  <span className="mono">{w.code}</span>: {w.message}
                </li>
              ))}
            </ul>
          </Alert>
        )}

        <DataHealthScoreCard dataHealth={dataset.data_health} />
      </div>
    </Card>
  );
}
