import { useEffect, useId, useRef, useState } from "react";
import {
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import * as analyticsApi from "../../api/analyticsApi.js";
import { Alert, Badge, Button, Card, DataTable, LoadingSkeleton } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

const QUADRANT_META = [
  {
    key: "stars",
    label: "Stars",
    desc: "High Sales • Margin ≥ Threshold",
    color: "#0f766e",
    tone: "pass",
  },
  {
    key: "bleeders",
    label: "Bleeders",
    desc: "High Sales • Margin < Threshold",
    color: "#b91c1c",
    tone: "fail",
  },
  {
    key: "niche",
    label: "Niche",
    desc: "Low Sales • Margin ≥ Threshold",
    color: "#1d4ed8",
    tone: "info",
  },
  {
    key: "drag",
    label: "Drag",
    desc: "Low Sales • Margin < Threshold",
    color: "#b45309",
    tone: "warn",
  },
];

const COLOR_MAP = Object.fromEntries(QUADRANT_META.map((q) => [q.key, q.color]));

function MatrixTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;
  return (
    <div className="pl-chart-tooltip">
      <div className="pl-chart-tooltip-title">{pt.product_name}</div>
      <div className="pl-small mono">{pt.product_id}</div>
      <div>
        {pt.category} → {pt.sub_category} ({pt.quadrant.toUpperCase()})
      </div>
      <div>Sales: {formatCurrency(pt.total_sales)}</div>
      <div>Profit: {formatCurrency(pt.total_profit)}</div>
      <div>Margin: {formatPercent(pt.profit_margin_pct)}</div>
      <div>Avg Discount: {formatPercent(pt.avg_discount_pct)}</div>
      {(pt.has_id_collision || pt.has_name_collision) && (
        <div style={{ color: "#b45309", marginTop: 4 }}>
          Composite key preserved (shared Product ID or Name detected)
        </div>
      )}
    </div>
  );
}

const MATRIX_2D_COLS = [
  { key: "category", label: "Category" },
  { key: "region", label: "Region" },
  {
    key: "line_count",
    label: "Lines",
    className: "tabular-nums",
    render: (r) => formatNumber(r.line_count),
  },
  {
    key: "sales",
    label: "Sales",
    className: "tabular-nums",
    render: (r) => formatCurrency(r.sales),
  },
  {
    key: "profit",
    label: "Profit",
    className: "tabular-nums",
    render: (r) => (
      <span className={r.profit < 0 ? "pl-value-negative" : "pl-value-positive"}>
        {formatCurrency(r.profit)}
      </span>
    ),
  },
  {
    key: "profit_margin_pct",
    label: "Margin",
    className: "tabular-nums",
    render: (r) => formatPercent(r.profit_margin_pct),
  },
  {
    key: "loss_amount",
    label: "Loss Amount",
    className: "tabular-nums",
    render: (r) => formatCurrency(r.loss_amount),
  },
];

export default function ProfitabilityMatrixPanel({
  datasetId,
  filters,
  dashboardKpis = null,
}) {
  const formId = useId();
  const [salesMode, setSalesMode] = useState("median");
  const [customSalesInput, setCustomSalesInput] = useState("1000");
  const [marginInput, setMarginInput] = useState("0");
  const [appliedConfig, setAppliedConfig] = useState({
    salesThreshold: null,
    marginThresholdPct: 0.0,
  });

  const [matrix, setMatrix] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const abortRef = useRef(null);
  const seqRef = useRef(0);

  useEffect(() => {
    if (!datasetId) return undefined;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++seqRef.current;

    setLoading(true);
    setError(null);

    analyticsApi
      .fetchMatrix(datasetId, {
        filters,
        salesThreshold: appliedConfig.salesThreshold,
        marginThresholdPct: appliedConfig.marginThresholdPct,
        limit: 250,
        signal: controller.signal,
      })
      .then((res) => {
        if (seq !== seqRef.current) return;
        setMatrix(res);
      })
      .catch((err) => {
        if (err?.name === "AbortError" || seq !== seqRef.current) return;
        setError(err);
      })
      .finally(() => {
        if (seq === seqRef.current) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [datasetId, filters, appliedConfig]);

  function handleApplyThresholds(e) {
    e.preventDefault();
    const parsedMargin = Number(marginInput);
    const clampedMargin = Number.isFinite(parsedMargin)
      ? Math.min(1000, Math.max(-1000, parsedMargin))
      : 0;
    const parsedSales =
      salesMode === "custom" ? Math.max(0, Number(customSalesInput) || 0) : null;
    setAppliedConfig({
      salesThreshold: parsedSales,
      marginThresholdPct: clampedMargin,
    });
  }

  const quadrantTotals = matrix?.quadrant_totals || {};
  const reconciledSales =
    matrix?.total_sales ??
    Object.values(quadrantTotals).reduce(
      (sum, item) => sum + (item?.total_sales || 0),
      0
    );
  const reconciledProfit =
    matrix?.total_profit ??
    Object.values(quadrantTotals).reduce(
      (sum, item) => sum + (item?.total_profit || 0),
      0
    );

  return (
    <Card
      title="Profitability Matrix (Sales × Margin Quadrants)"
      subtitle="Composite (Product ID, Product Name) quadrant analysis and 2D Category × Region matrix."
      headerRight={
        matrix && (
          <Badge tone="info">
            Showing {formatNumber(matrix.returned_points)} of{" "}
            {formatNumber(matrix.total_product_groups)} Product Groups
          </Badge>
        )
      }
    >
      <div className="pl-stack-md">
        <form onSubmit={handleApplyThresholds} className="pl-matrix-controls no-print">
          <div className="pl-field">
            <label className="pl-label" htmlFor={`${formId}-sales-mode`}>
              Sales Split Threshold
            </label>
            <select
              id={`${formId}-sales-mode`}
              className="pl-select"
              value={salesMode}
              onChange={(e) => setSalesMode(e.target.value)}
            >
              <option value="median">Auto Median Sales (Default)</option>
              <option value="custom">Custom Sales Threshold ($)</option>
            </select>
          </div>

          {salesMode === "custom" && (
            <div className="pl-field">
              <label className="pl-label" htmlFor={`${formId}-sales-val`}>
                Custom Sales ($)
              </label>
              <input
                id={`${formId}-sales-val`}
                type="number"
                className="pl-input tabular-nums"
                min={0}
                step={50}
                value={customSalesInput}
                onChange={(e) => setCustomSalesInput(e.target.value)}
              />
            </div>
          )}

          <div className="pl-field">
            <label className="pl-label" htmlFor={`${formId}-margin-val`}>
              Margin Threshold (%)
            </label>
            <input
              id={`${formId}-margin-val`}
              type="number"
              className="pl-input tabular-nums"
              min={-1000}
              max={1000}
              step={1}
              value={marginInput}
              onChange={(e) => setMarginInput(e.target.value)}
            />
          </div>

          <div style={{ alignSelf: "end" }}>
            <Button type="submit" size="sm" loading={loading}>
              Apply Thresholds
            </Button>
          </div>
        </form>

        {error && (
          <Alert tone="error" title="Profitability Matrix Failed">
            {error.message || "Unable to compute profitability matrix."}
          </Alert>
        )}

        {loading && !matrix ? (
          <LoadingSkeleton rows={4} />
        ) : matrix ? (
          <>
            <div className="pl-grid-4">
              {QUADRANT_META.map((q) => {
                const stats = quadrantTotals[q.key] || {
                  product_count: 0,
                  total_sales: 0,
                  total_profit: 0,
                };
                return (
                  <div key={q.key} className="pl-stat-tile">
                    <div className="pl-row-between">
                      <span className="pl-stat-label">{q.label}</span>
                      <Badge tone={q.tone}>{formatNumber(stats.product_count)} SKUs</Badge>
                    </div>
                    <div className="pl-stat-value tabular-nums" style={{ fontSize: 16 }}>
                      {formatCurrency(stats.total_profit)}
                    </div>
                    <div className="pl-stat-note tabular-nums">
                      Sales: {formatCurrency(stats.total_sales)} • {q.desc}
                    </div>
                  </div>
                );
              })}
            </div>

            {matrix.total_product_groups === 0 ? (
              <div className="pl-empty-box">
                No product groups match the current filters for the Profitability Matrix.
              </div>
            ) : (
              <>
                <div className="pl-small pl-muted tabular-nums">
                  Active Boundaries: Sales ≥{" "}
                  <strong>{formatCurrency(matrix.thresholds?.sales)}</strong> (
                  {matrix.thresholds?.sales_mode}) • Margin ≥{" "}
                  <strong>{formatPercent(matrix.thresholds?.margin_pct)}</strong> • Quadrant Totals
                  Reconciled: <strong>{formatCurrency(reconciledSales)}</strong> Sales /{" "}
                  <strong>{formatCurrency(reconciledProfit)}</strong> Profit
                  {dashboardKpis
                    ? ` (Dashboard: ${formatCurrency(dashboardKpis.total_sales)} / ${formatCurrency(
                        dashboardKpis.total_order_line_profit
                      )})`
                    : ""}
                </div>

                <div
                  className="pl-chart-container"
                  aria-label="Product profitability scatter matrix chart"
                >
                  <ResponsiveContainer width="100%" height={320}>
                    <ScatterChart margin={{ top: 12, right: 20, bottom: 12, left: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis
                        type="number"
                        dataKey="total_sales"
                        name="Sales"
                        tick={{ fontSize: 11, fill: "#475569" }}
                        tickFormatter={(v) => `$${Math.round(v).toLocaleString()}`}
                      />
                      <YAxis
                        type="number"
                        dataKey="profit_margin_pct"
                        name="Margin %"
                        tick={{ fontSize: 11, fill: "#475569" }}
                        tickFormatter={(v) => `${v}%`}
                      />
                      <ZAxis type="number" dataKey="units_sold" range={[40, 260]} name="Units" />
                      <Tooltip cursor={{ strokeDasharray: "3 3" }} content={<MatrixTooltip />} />
                      <ReferenceLine
                        x={matrix.thresholds?.sales ?? 0}
                        stroke="#475569"
                        strokeDasharray="4 4"
                      />
                      <ReferenceLine
                        y={matrix.thresholds?.margin_pct ?? 0}
                        stroke="#475569"
                        strokeDasharray="4 4"
                      />
                      <Scatter
                        name="Product Groups"
                        data={matrix.points.filter((p) => p.profit_margin_pct !== null)}
                      >
                        {matrix.points
                          .filter((p) => p.profit_margin_pct !== null)
                          .map((pt) => (
                            <Cell
                              key={`${pt.product_id}-${pt.product_name}`}
                              fill={COLOR_MAP[pt.quadrant] || "#475569"}
                            />
                          ))}
                      </Scatter>
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>

                <div>
                  <h4 style={{ margin: "4px 0 8px", fontSize: 14, fontWeight: 600 }}>
                    Category × Region Matrix Breakdown
                  </h4>
                  <DataTable
                    columns={MATRIX_2D_COLS}
                    rows={matrix.matrix_2d || []}
                    rowKey={(r) => `${r.category}-${r.region}`}
                    emptyMessage="No 2D matrix combinations."
                  />
                </div>
              </>
            )}
          </>
        ) : null}
      </div>
    </Card>
  );
}
