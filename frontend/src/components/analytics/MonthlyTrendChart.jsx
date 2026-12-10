import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

function TrendTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="pl-chart-tooltip">
      <div className="pl-chart-tooltip-title">{label}</div>
      <div>Sales: {formatCurrency(row.sales)}</div>
      <div>Order-Line Profit: {formatCurrency(row.profit)}</div>
      <div>Margin: {formatPercent(row.profit_margin_pct)}</div>
      <div>
        Orders: {formatNumber(row.orders)} ({formatNumber(row.line_count)} lines)
      </div>
    </div>
  );
}

export default function MonthlyTrendChart({
  trends = [],
  granularity = "monthly",
  onGranularityChange,
  disabled = false,
}) {
  return (
    <Card
      title="Sales & Profit Performance Trend"
      subtitle="Synchronized monthly or yearly order-date trajectory across active filters."
      headerRight={
        <div className="pl-segmented no-print" role="radiogroup" aria-label="Trend granularity">
          <label className={`pl-segmented-option ${granularity === "monthly" ? "active" : ""}`}>
            <input
              type="radio"
              name="trendGranularity"
              value="monthly"
              checked={granularity === "monthly"}
              disabled={disabled}
              onChange={() => onGranularityChange("monthly")}
            />
            <span>Monthly</span>
          </label>
          <label className={`pl-segmented-option ${granularity === "yearly" ? "active" : ""}`}>
            <input
              type="radio"
              name="trendGranularity"
              value="yearly"
              checked={granularity === "yearly"}
              disabled={disabled}
              onChange={() => onGranularityChange("yearly")}
            />
            <span>Yearly</span>
          </label>
        </div>
      }
    >
      {trends.length === 0 ? (
        <div className="pl-empty-box">No trend periods available for the current filters.</div>
      ) : (
        <div className="pl-chart-container" aria-label="Sales and profit trend chart">
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={trends} margin={{ top: 10, right: 16, left: 8, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#475569" }} minTickGap={16} />
              <YAxis
                tick={{ fontSize: 11, fill: "#475569" }}
                tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
              />
              <Tooltip content={<TrendTooltip />} />
              <Legend />
              <ReferenceLine y={0} stroke="#64748b" />
              <Bar dataKey="sales" name="Sales ($)" fill="#1d4ed8" radius={[3, 3, 0, 0]} />
              <Line
                type="monotone"
                dataKey="profit"
                name="Order-Line Profit ($)"
                stroke="#0f766e"
                strokeWidth={2.5}
                dot={{ r: 2.5 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
