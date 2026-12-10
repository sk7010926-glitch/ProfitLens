import { useState } from "react";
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
import { Badge, Button, Card, DataTable } from "../ui/index.js";
import { formatCurrency, formatNumber, formatPercent } from "../../utils/formatters.js";

function RegionTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="pl-chart-tooltip">
      <div className="pl-chart-tooltip-title">{row.region} Region</div>
      <div>Sales: {formatCurrency(row.sales)}</div>
      <div>Profit: {formatCurrency(row.profit)}</div>
      <div>Margin: {formatPercent(row.profit_margin_pct)}</div>
      <div>Loss Amount: {formatCurrency(row.loss_amount)}</div>
    </div>
  );
}

const SEGMENT_COLS = [
  { key: "segment", label: "Segment" },
  {
    key: "unique_orders",
    label: "Orders",
    className: "tabular-nums",
    render: (r) => formatNumber(r.unique_orders),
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

const SHIP_COLS = [
  { key: "ship_mode", label: "Ship Mode" },
  {
    key: "line_count",
    label: "Lines",
    className: "tabular-nums",
    render: (r) => formatNumber(r.line_count),
  },
  {
    key: "avg_lead_time_days",
    label: "Avg Lead Time",
    className: "tabular-nums",
    render: (r) => (r.avg_lead_time_days === null ? "N/A" : `${r.avg_lead_time_days} d`),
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
];

const STATE_COLS = [
  { key: "state", label: "State" },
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

export default function RegionSegmentShipPanel({
  byRegion = [],
  byState = [],
  bySegment = [],
  byShipMode = [],
}) {
  const [stateOrder, setStateOrder] = useState("worst");
  const [showAllStates, setShowAllStates] = useState(false);

  const sortedStates = [...byState].sort((a, b) =>
    stateOrder === "worst" ? a.profit - b.profit : b.profit - a.profit
  );
  const displayedStates = showAllStates ? sortedStates : sortedStates.slice(0, 12);

  return (
    <div className="pl-stack-lg">
      <div className="pl-grid-2">
        <Card
          title="Regional Sales & Profit"
          subtitle="Geographic comparison across US sales regions."
        >
          {byRegion.length === 0 ? (
            <div className="pl-empty-box">No regional data for the current filters.</div>
          ) : (
            <div className="pl-chart-container" aria-label="Regional sales and profit chart">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={byRegion} margin={{ top: 10, right: 16, left: 8, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="region" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#475569" }}
                    tickFormatter={(v) => `$${Math.round(v / 1000)}k`}
                  />
                  <Tooltip content={<RegionTooltip />} />
                  <Legend />
                  <ReferenceLine y={0} stroke="#64748b" />
                  <Bar dataKey="sales" name="Sales ($)" fill="#1d4ed8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="profit" name="Order-Line Profit ($)" radius={[3, 3, 0, 0]}>
                    {byRegion.map((entry) => (
                      <Cell
                        key={entry.region}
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
          title="State Profitability Ranking"
          subtitle="Toggle between lowest-profit states and top performers."
          headerRight={
            <div className="pl-row-wrap no-print">
              <Badge tone="neutral">{formatNumber(byState.length)} States</Badge>
              <Button
                size="sm"
                variant={stateOrder === "worst" ? "primary" : "secondary"}
                onClick={() => setStateOrder("worst")}
              >
                Lowest Profit
              </Button>
              <Button
                size="sm"
                variant={stateOrder === "best" ? "primary" : "secondary"}
                onClick={() => setStateOrder("best")}
              >
                Top Profit
              </Button>
            </div>
          }
        >
          <DataTable
            columns={STATE_COLS}
            rows={displayedStates}
            rowKey={(r) => r.state}
            emptyMessage="No state data for current filters."
          />
          {byState.length > 12 && (
            <div className="pl-row-between no-print" style={{ marginTop: 10 }}>
              <span className="pl-small pl-muted">
                Showing {displayedStates.length} of {byState.length} states
              </span>
              <Button size="sm" variant="ghost" onClick={() => setShowAllStates((p) => !p)}>
                {showAllStates ? "Show Top 12" : "Show All States"}
              </Button>
            </div>
          )}
        </Card>
      </div>

      <div className="pl-grid-2">
        <Card
          title="Customer Segment Performance"
          subtitle="Sales, profit, margin, and unique orders by segment."
        >
          <DataTable
            columns={SEGMENT_COLS}
            rows={bySegment}
            rowKey={(r) => r.segment}
            emptyMessage="No segment records for current filters."
          />
        </Card>

        <Card
          title="Shipping Mode Performance"
          subtitle="Order-line delivery performance with verified Ship Date lead times."
        >
          <DataTable
            columns={SHIP_COLS}
            rows={byShipMode}
            rowKey={(r) => r.ship_mode}
            emptyMessage="No shipping mode records for current filters."
          />
        </Card>
      </div>
    </div>
  );
}
