import { Alert, Badge } from "../ui/index.js";
import { formatNumber } from "../../utils/formatters.js";

function gradeTone(grade) {
  if (grade === "Excellent" || grade === "Good") return "pass";
  if (grade === "Fair") return "warn";
  return "fail";
}

const DIMENSIONS = [
  {
    key: "completeness",
    label: "Completeness",
    detailKey: (d) =>
      `${formatNumber(d.missing_text_cells_total)} missing text cells, ${formatNumber(d.missing_ship_date_rows)} missing Ship Dates`,
  },
  {
    key: "encoding_hygiene",
    label: "Encoding & Hygiene",
    detailKey: (d) =>
      `${formatNumber(d.whitespace_cells_with_edge_spaces)} edge spaces, ${formatNumber(d.non_breaking_spaces_detected)} NBSP, ${formatNumber(d.postal_codes_needing_padding)} ZIPs to pad${d.cp1252_fallback ? ", cp1252 fallback" : ""}`,
  },
  {
    key: "key_integrity",
    label: "Key & Identity Integrity",
    detailKey: (d) =>
      `${formatNumber(d.exact_business_duplicate_extra_rows)} duplicate row(s), ${formatNumber(d.row_id_warnings)} Row ID warnings, ${formatNumber(d.identifier_collisions_total)} collisions`,
  },
  {
    key: "domain_validity",
    label: "Domain Validity",
    detailKey: (d) =>
      `${formatNumber(d.non_positive_sales_or_qty_rows)} non-positive rows, ${formatNumber(d.ship_before_order_rows)} Ship < Order`,
  },
];

export default function DataHealthScoreCard({ dataHealth }) {
  if (!dataHealth) return null;

  const sub = dataHealth.sub_scores || {};
  const cleanedSub = dataHealth.cleaned_sub_scores || {};
  const weights = dataHealth.formula_weights || {};
  const deductions = dataHealth.deductions || {};

  return (
    <section
      className="pl-health-panel"
      aria-label="Explainable Data Health Score"
    >
      <div className="pl-row-between" style={{ marginBottom: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>
            Data Health Score (Explainable Quality Index)
          </h3>
          <p className="pl-small pl-muted" style={{ margin: "2px 0 0" }}>
            Equal 25% weighting across 4 structural quality pillars — calculated from verified
            validation &amp; cleaning counters.
          </p>
        </div>

        <div className="pl-row-wrap">
          <div className="pl-health-score-pill">
            <span className="pl-small pl-muted">Original</span>
            <strong className="tabular-nums">{dataHealth.overall_score} / 100</strong>
            <Badge tone={gradeTone(dataHealth.grade)}>{dataHealth.grade}</Badge>
          </div>
          <div className="pl-health-score-pill">
            <span className="pl-small pl-muted">Cleaned Session</span>
            <strong className="tabular-nums">{dataHealth.cleaned_score} / 100</strong>
            <Badge tone={gradeTone(dataHealth.cleaned_grade)}>{dataHealth.cleaned_grade}</Badge>
          </div>
        </div>
      </div>

      <div className="pl-grid-4">
        {DIMENSIONS.map((dim) => {
          const origVal = sub[dim.key] ?? 0;
          const cleanVal = cleanedSub[dim.key] ?? origVal;
          const weightPct = Math.round((weights[dim.key] ?? 0.25) * 100);
          return (
            <div key={dim.key} className="pl-stat-tile">
              <div className="pl-row-between">
                <span className="pl-stat-label">{dim.label}</span>
                <span className="pl-small pl-muted">{weightPct}% wt</span>
              </div>
              <div className="pl-stat-value tabular-nums" style={{ fontSize: 17 }}>
                {origVal} → {cleanVal}
              </div>
              <div className="pl-health-bar" aria-hidden="true">
                <div
                  className="pl-health-bar-fill"
                  style={{ width: `${Math.min(100, Math.max(0, cleanVal))}%` }}
                />
              </div>
              <div className="pl-stat-note">{dim.detailKey(deductions)}</div>
            </div>
          );
        })}
      </div>

      {dataHealth.note && (
        <div style={{ marginTop: 12 }}>
          <Alert tone="info">{dataHealth.note}</Alert>
        </div>
      )}
    </section>
  );
}
