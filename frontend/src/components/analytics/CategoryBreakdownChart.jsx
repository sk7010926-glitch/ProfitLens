import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

function BreakdownTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  const heading = row.sub_category ? `${row.category} → ${row.sub_category}` : row.category;
  return (
    <div className="pl-chart-tooltip">
      <div className="pl-chart-tooltip-title">{heading}</div>
      <div>Sales: {formatCurrency(row.sales)}</div>
      <div>Profit: {formatCurrency(row.profit)}</div>
      <div>Margin: {formatPercent(row.profit_margin_pct)}</div>
      <div>Loss Amount: {formatCurrency(row.loss_amount)}</div>
      <div>
        Avg Discount: {formatPercent(row.avg_discount_pct)} ({formatNumber(row.line_count)} lines)
      </div>
    </div>
  );
}

export default function CategoryBreakdownChart({
  byCategory = [],
  bySubCategory = [],
}) {
  return (
    <div className="pl-grid-2">
      <Card
        title="Category Sales & Profit"
        subtitle="Comparison of revenue vs order-line profit across product categories."
      >
        {byCategory.length === 0 ? (
          <div className="pl-empty-box">No category data for the current filters.</div>
        ) : (
          <div className="pl-chart-container" aria-label="Category sales and profit bar chart">
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={byCategory} margin={{ top: 10, right: 16, left: 8, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="category" tick={{ fontSize: 12, fill: "#475569" }} />
                <YAxis
                  tick={{ fontSize: 11, fill: "#475569" }}
                  tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                />
                <Tooltip content={<BreakdownTooltip />} />
                <Legend />
                <ReferenceLine y={0} stroke="#64748b" />
                <Bar dataKey="sales" name="Sales ($)" fill="#1d4ed8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="profit" name="Order-Line Profit ($)" fill="#0f766e" radius={[3, 3, 0, 0]}>
                  {byCategory.map((entry) => (
                    <Cell
                      key={entry.category}
                      fill={entry.profit >= 0 ? "#0f766e" : "#b91c1c"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card
        title="Sub-Category Profit & Loss Drivers"
        subtitle="Sorted by net profit — highlights high-profit and loss-bleeding sub-categories."
      >
        {bySubCategory.length === 0 ? (
          <div className="pl-empty-box">No sub-category data for the current filters.</div>
        ) : (
          <div className="pl-chart-container" aria-label="Sub-category diverging profit chart">
            <ResponsiveContainer width="100%" height={280}>
              <BarChart
                data={bySubCategory}
                layout="vertical"
                margin={{ top: 6, right: 20, left: 20, bottom: 6 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  type="number"
                  tick={{ fontSize: 11, fill: "#475569" }}
                  tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                />
                <YAxis
                  type="category"
                  dataKey="sub_category"
                  width={95}
                  tick={{ fontSize: 11, fill: "#475569" }}
                />
                <Tooltip content={<BreakdownTooltip />} />
                <ReferenceLine x={0} stroke="#64748b" />
                <Bar dataKey="profit" name="Order-Line Profit ($)">
                  {bySubCategory.map((entry) => (
                    <Cell
                      key={`${entry.category}-${entry.sub_category}`}
                      fill={entry.profit >= 0 ? "#0f766e" : "#b91c1c"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
    </div>
  );
}
