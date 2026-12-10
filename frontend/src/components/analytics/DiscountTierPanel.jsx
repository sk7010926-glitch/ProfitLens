import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Alert, Card, DataTable } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

function DiscountTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="pl-chart-tooltip">
      <div className="pl-chart-tooltip-title">Discount Tier: {row.tier_label}</div>
      <div>Sales: {formatCurrency(row.sales)}</div>
      <div>Profit: {formatCurrency(row.profit)}</div>
      <div>Margin: {formatPercent(row.profit_margin_pct)}</div>
      <div>
        Loss Lines: {formatNumber(row.loss_line_count)} / {formatNumber(row.line_count)} (
        {formatPercent(row.loss_line_rate_pct)})
      </div>
    </div>
  );
}

const COLUMNS = [
  { key: "tier_label", label: "Discount Tier" },
  {
    key: "line_count",
    label: "Lines",
    className: "tabular-nums",
    render: (r) => formatNumber(r.line_count),
  },
  {
    key: "loss_line_count",
    label: "Loss Lines",
    className: "tabular-nums",
    render: (r) => formatNumber(r.loss_line_count),
  },
  {
    key: "loss_line_rate_pct",
    label: "Loss Rate",
    className: "tabular-nums",
    render: (r) => formatPercent(r.loss_line_rate_pct),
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
];

export default function DiscountTierPanel({ byDiscountTier = [], disclaimer }) {
  return (
    <Card
      title="Discount & Profitability Association"
      subtitle="Observed order-line profitability grouped by discount rate tier."
    >
      <div className="pl-stack-md">
        {disclaimer && (
          <Alert tone="warn" title="Observational Scope Notice">
            {disclaimer}
          </Alert>
        )}

        {byDiscountTier.length === 0 ? (
          <div className="pl-empty-box">No discount tier records match the current filters.</div>
        ) : (
          <div className="pl-grid-2">
            <div className="pl-chart-container" aria-label="Discount tier profit chart">
              <ResponsiveContainer width="100%" height={280}>
                <BarChart
                  data={byDiscountTier}
                  margin={{ top: 10, right: 16, left: 8, bottom: 8 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="tier_label" tick={{ fontSize: 11, fill: "#475569" }} />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#475569" }}
                    tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                  />
                  <Tooltip content={<DiscountTooltip />} />
                  <ReferenceLine y={0} stroke="#64748b" />
                  <Bar dataKey="profit" name="Order-Line Profit ($)" radius={[3, 3, 0, 0]}>
                    {byDiscountTier.map((entry) => (
                      <Cell
                        key={entry.tier_label}
                        fill={entry.profit >= 0 ? "#0f766e" : "#b91c1c"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <DataTable
              columns={COLUMNS}
              rows={byDiscountTier}
              rowKey={(r) => r.tier_label}
              emptyMessage="No discount tiers."
            />
          </div>
        )}
      </div>
    </Card>
  );
}
