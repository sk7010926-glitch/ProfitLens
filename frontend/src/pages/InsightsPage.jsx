import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as analyticsApi from "../api/analyticsApi.js";
import GlobalFilterBar from "../components/analytics/GlobalFilterBar.jsx";
import PrintReportHeader from "../components/analytics/PrintReportHeader.jsx";
import { Alert, Badge, Button, Card, LoadingSkeleton } from "../components/ui/index.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useFilters } from "../context/FilterContext.jsx";
import { formatCurrency, formatNumber } from "../utils/formatters.js";

const FINDING_TABS = [
  { key: "all", label: "All Findings" },
  { key: "loss_diagnosis", label: "Profit Doctor" },
  { key: "driver_insight", label: "Business Insights" },
  { key: "anomaly", label: "Anomalies" },
];

const SEVERITY_TONE = {
  critical: "fail",
  warning: "warn",
  info: "info",
};

const KIND_LABEL = {
  loss_diagnosis: "Profit Doctor",
  driver_insight: "Business Insight",
  anomaly: "Statistical Anomaly",
};

const METHOD_LABEL = {
  modified_z_score: "Modified Z-Score (MAD)",
  iqr_fallback: "IQR Fence Fallback (MAD=0)",
  iqr_zero_variance: "Uniform (IQR=0)",
  none: "Sample < 12",
};

function formatDetectorValue(val, unit) {
  if (val === null || val === undefined) return "N/A";
  if (unit === "$") return formatCurrency(val);
  return `${val}${unit || ""}`;
}

export default function InsightsPage() {
  const { activeDataset, datasets, selectDataset, loadingDetail, refreshLists } = useDataset();
  const { filters, activeFilterCount, duplicateMode, resetFilters } = useFilters();

  const [tab, setTab] = useState("all");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  const abortRef = useRef(null);
  const seqRef = useRef(0);
  const datasetId = activeDataset?.dataset_id || null;

  useEffect(() => {
    if (!datasetId) {
      setData(null);
      setError(null);
      return undefined;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++seqRef.current;

    setLoading(true);
    setError(null);

    analyticsApi
      .fetchInsights(datasetId, { filters, signal: controller.signal })
      .then((res) => {
        if (seq !== seqRef.current) return;
        setData(res);
      })
      .catch((err) => {
        if (err?.name === "AbortError" || seq !== seqRef.current) return;
        setError(err);
        if (err?.status === 404) {
          refreshLists();
        }
      })
      .finally(() => {
        if (seq === seqRef.current) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [datasetId, filters, reloadTick, refreshLists]);

  if (!activeDataset) {
    return (
      <Card
        title="Insights & Profit Doctor"
        subtitle="Load or upload a dataset first to inspect automated business diagnostics and statistical anomalies."
      >
        <div className="pl-stack-md">
          <Alert tone="info" title="No Active Dataset Selected">
            Select or upload a retail order-line dataset in the Dataset &amp; Quality Hub before
            running Profit Doctor diagnostics or anomaly detection.
          </Alert>
          {datasets.length > 0 && (
            <div className="pl-row-wrap">
              {datasets.map((ds) => (
                <Button
                  key={ds.dataset_id}
                  variant="secondary"
                  size="sm"
                  loading={loadingDetail}
                  onClick={() => selectDataset(ds.dataset_id)}
                >
                  Activate: {ds.display_name}
                </Button>
              ))}
            </div>
          )}
          <div>
            <Link to="/dataset" className="pl-btn pl-btn-primary">
              Go to Dataset &amp; Quality Hub
            </Link>
          </div>
        </div>
      </Card>
    );
  }

  const counts = data?.summary_counts || {};
  const visibleFindings = (data?.findings || []).filter((f) => tab === "all" || f.kind === tab);

  return (
    <div className="pl-stack-lg">
      <PrintReportHeader
        title="ProfitLens — Insights, Profit Doctor & Anomaly Detection"
        dataset={activeDataset}
        activeFilterCount={activeFilterCount}
        duplicateMode={duplicateMode}
        rowCount={data?.row_count ?? activeDataset.row_count}
      />

      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">Insights, Profit Doctor &amp; Anomaly Detection</h1>
          <p className="pl-page-subtitle">
            Active Dataset: <strong>{activeDataset.display_name}</strong> ({activeDataset.encoding_used})
          </p>
        </div>

        <div className="pl-row-wrap no-print">
          <Link to="/dashboard" className="pl-btn pl-btn-secondary pl-btn-sm">
            Back to Dashboard
          </Link>
          <Link to="/inspector" className="pl-btn pl-btn-secondary pl-btn-sm">
            Open Product &amp; Loss Inspector
          </Link>
        </div>
      </div>

      <GlobalFilterBar
        filterBounds={activeDataset.filter_bounds}
        rowCount={data?.row_count ?? null}
      />

      <Alert tone="info" title="Observational Analytics & Read-Only Policy">
        {data?.disclaimers?.diagnostic_scope ||
          "Findings summarize observed historical patterns and statistical outliers under active filters only. Statistical association does not establish causation, and no recovery outcome is guaranteed."}
      </Alert>

      {error && (
        <Alert
          tone="error"
          title={
            error.status === 404
              ? "Dataset Session Expired or Not Found"
              : error.status === 429
                ? "Rate Limit Exceeded"
                : error.status === 503
                  ? "Analytics Service Busy"
                  : "Insights Load Failed"
          }
          action={
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setReloadTick((prev) => prev + 1)}
            >
              Retry
            </Button>
          }
        >
          <p style={{ margin: 0 }}>{error.message}</p>
        </Alert>
      )}

      {loading && !data && (
        <Card title="Running DiagnosticInsightEngine">
          <LoadingSkeleton rows={6} />
        </Card>
      )}

      {data && data.row_count === 0 && (
        <Alert
          tone="warn"
          title="No Matching Order Lines"
          action={
            <Button size="sm" variant="secondary" onClick={resetFilters}>
              Reset Filters
            </Button>
          }
        >
          No transactions match your current filter combination. Reset filters above to generate
          diagnostics, business insights, and anomaly checks.
        </Alert>
      )}

      {data && data.row_count > 0 && (
        <>
          <div className="pl-row-between">
            <div className="pl-tabs no-print" role="tablist" aria-label="Diagnostic finding categories">
              {FINDING_TABS.map((t) => {
                const countVal =
                  t.key === "all" ? counts.total_findings ?? 0 : counts[t.key] ?? 0;
                return (
                  <button
                    key={t.key}
                    type="button"
                    role="tab"
                    aria-selected={tab === t.key}
                    className={`pl-tab ${tab === t.key ? "active" : ""}`}
                    onClick={() => setTab(t.key)}
                  >
                    {t.label} ({countVal})
                  </button>
                );
              })}
            </div>
            <div className="pl-row-wrap">
              <Badge tone={counts.critical > 0 ? "fail" : "neutral"}>
                {counts.critical || 0} Critical
              </Badge>
              <Badge tone={counts.warning > 0 ? "warn" : "neutral"}>
                {counts.warning || 0} Warning
              </Badge>
              <Badge tone="neutral">{formatNumber(data.row_count)} Filtered Lines</Badge>
            </div>
          </div>

          <div className="pl-grid-2" style={{ opacity: loading ? 0.72 : 1 }}>
            {visibleFindings.map((finding) => (
              <Card
                key={finding.id}
                title={finding.title}
                headerRight={
                  <div className="pl-row-wrap">
                    <Badge tone="neutral">{KIND_LABEL[finding.kind] || finding.kind}</Badge>
                    <Badge tone={SEVERITY_TONE[finding.severity] || "info"}>
                      {finding.severity.toUpperCase()}
                    </Badge>
                  </div>
                }
              >
                <div className="pl-stack-sm">
                  <p style={{ margin: 0 }}>{finding.observation}</p>
                  <p className="pl-small pl-muted" style={{ margin: 0 }}>
                    <strong>Threshold:</strong> {finding.threshold_applied}
                  </p>
                  <p className="pl-small pl-muted" style={{ margin: 0 }}>
                    <strong>Limitation:</strong> {finding.limitation}
                  </p>
                </div>
              </Card>
            ))}
          </div>

          <Card
            title="Statistical Anomaly Detection (Read-Only)"
            subtitle={data.disclaimers?.anomaly_policy}
          >
            <div className="pl-stack-md">
              {(data.anomaly_detectors || []).map((det) => (
                <div
                  key={det.detector_id}
                  className="pl-card"
                  style={{ padding: "12px 14px", background: "var(--bg-canvas)" }}
                >
                  <div className="pl-row-between">
                    <div className="pl-row-wrap">
                      <strong>{det.label}</strong>
                      <Badge tone="neutral">
                        {METHOD_LABEL[det.method] || det.method}
                      </Badge>
                    </div>
                    <div className="pl-row-wrap">
                      <Badge tone={det.flagged_count > 0 ? "warn" : "pass"}>
                        {formatNumber(det.flagged_count)} flagged ({det.flagged_rate_pct}%)
                      </Badge>
                      <span className="pl-small pl-muted tabular-nums">
                        n = {formatNumber(det.sample_count)}
                      </span>
                    </div>
                  </div>
                  <p className="pl-small pl-muted" style={{ margin: "6px 0 0" }}>
                    {det.threshold_description}
                  </p>

                  {det.examples && det.examples.length > 0 && (
                    <div className="pl-table-wrap" style={{ marginTop: 10 }}>
                      <table className="pl-table">
                        <thead>
                          <tr>
                            <th scope="col">{det.examples[0].period ? "Period" : "Order ID"}</th>
                            {!det.examples[0].period && <th scope="col">Order Date</th>}
                            {!det.examples[0].period && <th scope="col">Product (ID / Name)</th>}
                            <th scope="col">Observed</th>
                            <th scope="col">Score</th>
                            <th scope="col">Direction</th>
                          </tr>
                        </thead>
                        <tbody>
                          {det.examples.slice(0, 5).map((ex, idx) => (
                            <tr key={`${det.detector_id}-${idx}`}>
                              <td className="mono pl-small">{ex.period || ex.order_id}</td>
                              {!ex.period && <td className="tabular-nums pl-small">{ex.order_date}</td>}
                              {!ex.period && (
                                <td className="pl-small">
                                  {ex.product_name}{" "}
                                  <span className="mono pl-muted">({ex.product_id})</span>
                                </td>
                              )}
                              <td className="tabular-nums pl-small">
                                {formatDetectorValue(ex.observed_value, det.unit)}
                              </td>
                              <td className="tabular-nums pl-small">{ex.score}</td>
                              <td>
                                <Badge tone={ex.direction === "low" ? "fail" : "warn"}>
                                  {ex.direction}
                                </Badge>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
