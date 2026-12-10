import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as analyticsApi from "../api/analyticsApi.js";
import ExportActionBar from "../components/analytics/ExportActionBar.jsx";
import GlobalFilterBar from "../components/analytics/GlobalFilterBar.jsx";
import PrintReportHeader from "../components/analytics/PrintReportHeader.jsx";
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  LoadingSkeleton,
  PaginationControls,
} from "../components/ui/index.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useFilters } from "../context/FilterContext.jsx";
import { formatCurrency, formatNumber, formatPercent } from "../utils/formatters.js";

const TABS = [
  { key: "loss_lines", label: "Loss-Making Order Lines", defaultSort: "profit" },
  { key: "net_loss_orders", label: "Net Loss-Making Orders", defaultSort: "total_profit" },
  { key: "product_groups", label: "Product Profitability Groups", defaultSort: "total_profit" },
];

function profitText(val) {
  return (
    <span className={val < 0 ? "pl-value-negative" : val > 0 ? "pl-value-positive" : ""}>
      {formatCurrency(val)}
    </span>
  );
}

const LOSS_LINE_COLUMNS = [
  {
    key: "order_id",
    label: "Order ID",
    sortable: true,
    render: (r) => (
      <div className="pl-stack-sm" style={{ gap: 4 }}>
        <span className="mono">{r.order_id}</span>
        <div className="pl-row-wrap">
          {r.is_exact_business_duplicate && <Badge tone="warn">Duplicate</Badge>}
          {r.is_split_order_line && <Badge tone="info">Split Line</Badge>}
        </div>
      </div>
    ),
  },
  { key: "order_date", label: "Order Date", sortable: true, className: "tabular-nums" },
  {
    key: "product_name",
    label: "Product (ID / Name)",
    sortable: true,
    render: (r) => (
      <div>
        <div style={{ fontWeight: 500 }}>{r.product_name}</div>
        <div className="pl-small mono pl-muted">
          {r.product_id} • {r.category} / {r.sub_category}
        </div>
      </div>
    ),
  },
  {
    key: "state",
    label: "Location",
    sortable: true,
    render: (r) => (
      <span>
        {r.state} <span className="pl-small pl-muted">({r.region})</span>
      </span>
    ),
  },
  {
    key: "quantity",
    label: "Qty",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatNumber(r.quantity),
  },
  {
    key: "discount",
    label: "Discount",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatPercent(r.discount_pct),
  },
  {
    key: "sales",
    label: "Sales",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatCurrency(r.sales),
  },
  {
    key: "profit",
    label: "Profit",
    sortable: true,
    className: "tabular-nums",
    render: (r) => profitText(r.profit),
  },
];

const NET_LOSS_ORDER_COLUMNS = [
  {
    key: "order_id",
    label: "Order ID",
    sortable: true,
    render: (r) => <span className="mono">{r.order_id}</span>,
  },
  { key: "order_date", label: "Order Date", sortable: true, className: "tabular-nums" },
  {
    key: "region",
    label: "Region / State / Segment",
    render: (r) => (
      <span>
        {r.region} • {r.state} <span className="pl-small pl-muted">({r.segment})</span>
      </span>
    ),
  },
  {
    key: "line_count",
    label: "Lines (Loss / Total)",
    sortable: true,
    className: "tabular-nums",
    render: (r) => `${formatNumber(r.loss_line_count)} / ${formatNumber(r.line_count)}`,
  },
  {
    key: "avg_discount_pct",
    label: "Avg Discount",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatPercent(r.avg_discount_pct),
  },
  {
    key: "total_sales",
    label: "Order Sales",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatCurrency(r.total_sales),
  },
  {
    key: "total_profit",
    label: "Order Profit",
    sortable: true,
    className: "tabular-nums",
    render: (r) => profitText(r.total_profit),
  },
  {
    key: "profit_margin_pct",
    label: "Margin",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatPercent(r.profit_margin_pct),
  },
];

const PRODUCT_GROUP_COLUMNS = [
  {
    key: "product_name",
    label: "Product Group (Composite Key)",
    sortable: true,
    render: (r) => (
      <div>
        <div style={{ fontWeight: 500 }}>{r.product_name}</div>
        <div className="pl-row-wrap" style={{ marginTop: 2 }}>
          <span className="pl-small mono pl-muted">
            {r.product_id} • {r.category} / {r.sub_category}
          </span>
          {r.has_id_collision && <Badge tone="warn">ID Collision</Badge>}
          {r.has_name_collision && <Badge tone="info">Name Collision</Badge>}
        </div>
      </div>
    ),
  },
  {
    key: "line_count",
    label: "Lines (Loss)",
    sortable: true,
    className: "tabular-nums",
    render: (r) => `${formatNumber(r.line_count)} (${formatNumber(r.loss_line_count)} loss)`,
  },
  {
    key: "units_sold",
    label: "Units",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatNumber(r.units_sold),
  },
  {
    key: "avg_discount_pct",
    label: "Avg Discount",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatPercent(r.avg_discount_pct),
  },
  {
    key: "total_sales",
    label: "Total Sales",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatCurrency(r.total_sales),
  },
  {
    key: "total_profit",
    label: "Total Profit",
    sortable: true,
    className: "tabular-nums",
    render: (r) => profitText(r.total_profit),
  },
  {
    key: "profit_margin_pct",
    label: "Margin",
    sortable: true,
    className: "tabular-nums",
    render: (r) => formatPercent(r.profit_margin_pct),
  },
];

export default function InspectorPage() {
  const { activeDataset, datasets, loadingDetail, selectDataset, refreshLists } = useDataset();
  const { filters, activeFilterCount, duplicateMode } = useFilters();
  const searchId = useId();

  const [view, setView] = useState("loss_lines");
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sortBy, setSortBy] = useState("profit");
  const [sortDir, setSortDir] = useState("asc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  const abortRef = useRef(null);
  const seqRef = useRef(0);

  const datasetId = activeDataset?.dataset_id || null;

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(1);
    }, 220);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    setPage(1);
  }, [filters, datasetId]);

  useEffect(() => {
    if (!datasetId) {
      setResult(null);
      return undefined;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++seqRef.current;

    setLoading(true);
    setError(null);

    analyticsApi
      .fetchInspector(datasetId, {
        view,
        search: debouncedSearch,
        sortBy,
        sortDir,
        page,
        pageSize,
        filters,
        signal: controller.signal,
      })
      .then((res) => {
        if (seq !== seqRef.current) return;
        setResult(res);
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
  }, [datasetId, view, debouncedSearch, sortBy, sortDir, page, pageSize, filters, reloadTick, refreshLists]);

  function handleTabChange(nextView) {
    if (nextView === view) return;
    const meta = TABS.find((t) => t.key === nextView);
    setView(nextView);
    setSortBy(meta?.defaultSort || "profit");
    setSortDir("asc");
    setPage(1);
  }

  function handleSort(colKey) {
    if (sortBy === colKey) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(colKey);
      setSortDir("asc");
    }
    setPage(1);
  }

  const columns = useMemo(() => {
    if (view === "net_loss_orders") return NET_LOSS_ORDER_COLUMNS;
    if (view === "product_groups") return PRODUCT_GROUP_COLUMNS;
    return LOSS_LINE_COLUMNS;
  }, [view]);

  if (!activeDataset) {
    return (
      <div className="pl-stack-lg">
        <div className="pl-page-header">
          <div>
            <h1 className="pl-page-title">Product &amp; Loss Inspector</h1>
            <p className="pl-page-subtitle">
              Server-paginated drilldown into loss-making order lines, net loss orders, and product
              groups.
            </p>
          </div>
        </div>

        <Card title="No Active Dataset Selected">
          <div className="pl-stack-md">
            <p className="pl-muted" style={{ margin: 0 }}>
              Load or upload a verified CSV dataset in the Dataset Hub before inspecting products
              and loss-making orders.
            </p>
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
              <Link to="/dataset">
                <Button>Go to Dataset Hub</Button>
              </Link>
            </div>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="pl-stack-lg">
      <PrintReportHeader
        title="ProfitLens — Product & Loss Inspector"
        dataset={activeDataset}
        activeFilterCount={activeFilterCount}
        duplicateMode={duplicateMode}
      />

      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">Product &amp; Loss Inspector</h1>
          <p className="pl-page-subtitle">
            Composite <span className="mono">(Product ID, Product Name)</span> grouping • Active
            Dataset: <strong>{activeDataset.display_name}</strong>
          </p>
        </div>

        <div className="pl-row-wrap no-print">
          <Link to="/dashboard">
            <Button variant="secondary" size="sm">
              Back to Dashboard
            </Button>
          </Link>
          <ExportActionBar
            datasetId={datasetId}
            filters={filters}
            disabled={loading && !result}
          />
        </div>
      </div>

      <GlobalFilterBar
        filterBounds={activeDataset.filter_bounds}
        defaultExpanded={false}
      />

      <Card
        title="Server-Paginated Inspection Tables"
        subtitle="Sorting, filtering, and pagination execute directly in the backend against the unified FilterState snapshot."
        headerRight={
          result && (
            <Badge tone="info">{formatNumber(result.total_items)} Matching Records</Badge>
          )
        }
      >
        <div className="pl-stack-md">
          <div className="pl-row-between no-print">
            <div className="pl-tab-strip" role="tablist" aria-label="Inspector views">
              {TABS.map((tab) => {
                const active = view === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    className={`pl-tab-btn ${active ? "active" : ""}`}
                    onClick={() => handleTabChange(tab.key)}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            <div className="pl-row-wrap" style={{ minWidth: 260 }}>
              <label className="skip-link" htmlFor={searchId}>
                Search inspector records
              </label>
              <input
                id={searchId}
                type="search"
                className="pl-input"
                placeholder="Search ID, product, order, state..."
                aria-label="Search inspector records"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
              {searchInput && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setSearchInput("");
                    setDebouncedSearch("");
                    setPage(1);
                  }}
                >
                  Clear
                </Button>
              )}
            </div>
          </div>

          {view === "product_groups" && (
            <Alert tone="info">
              Products are strictly grouped by the composite key{" "}
              <span className="mono">(Product ID, Product Name)</span> so records sharing an ID or
              name are never silently merged.
            </Alert>
          )}

          {error && (
            <Alert
              tone="error"
              title="Inspector Request Failed"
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
              {error.message}
            </Alert>
          )}

          {loading && !result ? (
            <LoadingSkeleton rows={6} />
          ) : (
            <>
              <DataTable
                columns={columns}
                rows={result?.items || []}
                sortBy={sortBy}
                sortDir={sortDir}
                onSort={handleSort}
                rowKey={(r, idx) =>
                  r.row_seq !== undefined
                    ? `line-${r.row_seq}`
                    : r.order_id
                      ? `ord-${r.order_id}`
                      : `prod-${r.product_id}-${r.product_name}-${idx}`
                }
                emptyMessage="No records match the current filters and search term."
              />

              <PaginationControls
                page={result?.page || page}
                totalPages={result?.total_pages || 0}
                totalItems={result?.total_items || 0}
                pageSize={pageSize}
                pageSizeOptions={[25, 50, 100]}
                disabled={loading}
                onPageChange={(next) => setPage(next)}
                onPageSizeChange={(nextSize) => {
                  setPageSize(nextSize);
                  setPage(1);
                }}
              />
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
