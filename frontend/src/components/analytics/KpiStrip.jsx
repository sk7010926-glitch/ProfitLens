import { Alert, Badge } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

function profitClass(value) {
  if (value > 0) return "pl-value-positive";
  if (value < 0) return "pl-value-negative";
  return "";
}

export default function KpiStrip({
  kpis,
  containsNonPositiveRows = false,
  disclaimers = {},
}) {
  if (!kpis) return null;

  return (
    <section className="pl-stack-md" aria-label="Key Performance Indicators">
      {disclaimers?.profit_scope && (
        <Alert tone="info" title="Order-Line Profit Scope">
          {disclaimers.profit_scope}
        </Alert>
      )}

      {containsNonPositiveRows && (
        <Alert tone="warn" title="Non-Positive Sales or Quantity Rows Included">
          This filtered snapshot includes zero or negative Sales/Quantity order lines. Margin
          calculations automatically return <span className="mono">N/A</span> whenever Sales ≤ 0.
        </Alert>
      )}

      <div className="pl-grid-4">
        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Total Sales</div>
          <div className="pl-stat-value tabular-nums">{formatCurrency(kpis.total_sales)}</div>
          <div className="pl-stat-note">Gross order-line sales across active filters</div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-row-between">
            <span className="pl-stat-label">Total Reported Profit</span>
            <Badge tone="neutral">Order-Line</Badge>
          </div>
          <div
            className={`pl-stat-value tabular-nums ${profitClass(kpis.total_order_line_profit)}`}
          >
            {formatCurrency(kpis.total_order_line_profit)}
          </div>
          <div className="pl-stat-note">Transaction-level profit (not accounting Net P&amp;L)</div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Profit Margin</div>
          <div className={`pl-stat-value tabular-nums ${profitClass(kpis.profit_margin_pct ?? 0)}`}>
            {kpis.profit_margin_pct === null ? "N/A" : formatPercent(kpis.profit_margin_pct)}
          </div>
          <div className="pl-stat-note">
            {kpis.profit_margin_pct === null
              ? "Undefined when Total Sales ≤ 0"
              : "Total Order-Line Profit ÷ Total Sales"}
          </div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Total Loss Amount</div>
          <div
            className={`pl-stat-value tabular-nums ${
              kpis.total_loss_amount > 0 ? "pl-value-negative" : ""
            }`}
          >
            {formatCurrency(kpis.total_loss_amount)}
          </div>
          <div className="pl-stat-note tabular-nums">
            {formatNumber(kpis.loss_making_lines)} loss lines (
            {formatPercent(kpis.loss_making_line_rate_pct)}) • {formatNumber(kpis.break_even_lines)}{" "}
            break-even
          </div>
        </div>
      </div>

      <div className="pl-grid-4">
        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Unique Orders</div>
          <div className="pl-stat-value tabular-nums">{formatNumber(kpis.unique_orders)}</div>
          <div className="pl-stat-note tabular-nums">
            AOV: {kpis.aov === null ? "N/A" : formatCurrency(kpis.aov)}
          </div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Units Sold</div>
          <div className="pl-stat-value tabular-nums">{formatNumber(kpis.units_sold)}</div>
          <div className="pl-stat-note tabular-nums">
            Mean Line Discount: {formatPercent(kpis.simple_mean_discount_pct)}
          </div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Orders w/ Any Loss Line</div>
          <div className="pl-stat-value tabular-nums">
            {formatNumber(kpis.orders_with_any_loss_line)}
          </div>
          <div className="pl-stat-note tabular-nums">
            Rate: {formatPercent(kpis.orders_with_any_loss_rate_pct)} of unique orders
          </div>
        </div>

        <div className="pl-stat-tile pl-kpi-card">
          <div className="pl-stat-label">Net Loss-Making Orders</div>
          <div
            className={`pl-stat-value tabular-nums ${
              kpis.net_loss_making_orders > 0 ? "pl-value-negative" : ""
            }`}
          >
            {formatNumber(kpis.net_loss_making_orders)}
          </div>
          <div className="pl-stat-note tabular-nums">
            Rate: {formatPercent(kpis.net_loss_making_order_rate_pct)} (Order Profit &lt; $0)
          </div>
        </div>
      </div>
    </section>
  );
}
