import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as analyticsApi from "../api/analyticsApi.js";
import CategoryBreakdownChart from "../components/analytics/CategoryBreakdownChart.jsx";
import DiscountTierPanel from "../components/analytics/DiscountTierPanel.jsx";
import ExportActionBar from "../components/analytics/ExportActionBar.jsx";
import GlobalFilterBar from "../components/analytics/GlobalFilterBar.jsx";
import KpiStrip from "../components/analytics/KpiStrip.jsx";
import MonthlyTrendChart from "../components/analytics/MonthlyTrendChart.jsx";
import PrintReportHeader from "../components/analytics/PrintReportHeader.jsx";
import ProfitabilityMatrixPanel from "../components/analytics/ProfitabilityMatrixPanel.jsx";
import RegionSegmentShipPanel from "../components/analytics/RegionSegmentShipPanel.jsx";
import { Alert, Button, Card, LoadingSkeleton } from "../components/ui/index.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useFilters } from "../context/FilterContext.jsx";

export default function DashboardPage() {
  const { activeDataset, datasets, loadingDetail, selectDataset, refreshLists } = useDataset();
  const { filters, activeFilterCount, duplicateMode, resetFilters } = useFilters();

  const [trendGranularity, setTrendGranularity] = useState("monthly");
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);

  const abortRef = useRef(null);
  const reqSeqRef = useRef(0);

  const datasetId = activeDataset?.dataset_id || null;

  useEffect(() => {
    setDashboard(null);
    setError(null);
  }, [datasetId]);

  useEffect(() => {
    if (!datasetId) return undefined;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++reqSeqRef.current;

    setLoading(true);
    setError(null);

    analyticsApi
      .fetchDashboard(datasetId, {
        filters,
        trendGranularity,
        signal: controller.signal,
      })
      .then((res) => {
        if (seq !== reqSeqRef.current) return;
        setDashboard(res);
      })
      .catch((err) => {
        if (err?.name === "AbortError" || seq !== reqSeqRef.current) return;
        setError(err);
        if (err?.status === 404) {
          refreshLists();
        }
      })
      .finally(() => {
        if (seq === reqSeqRef.current) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
    };
  }, [datasetId, filters, trendGranularity, reloadTick, refreshLists]);

  if (!activeDataset) {
    return (
      <div className="pl-stack-lg">
        <div className="pl-page-header">
          <div>
            <h1 className="pl-page-title">Analytics Dashboard</h1>
            <p className="pl-page-subtitle">
              Synchronized KPIs, profitability breakdowns, and quadrant matrix.
            </p>
          </div>
        </div>

        <Card title="No Active Dataset Selected">
          <div className="pl-stack-md">
            <p className="pl-muted" style={{ margin: 0 }}>
              Load the built-in Superstore dataset or upload a custom CSV in the Dataset Hub first
              to launch interactive P&amp;L visualizations.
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
              <Link to="/dataset" className="pl-btn pl-btn-primary">
                Go to Dataset Hub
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
        title="ProfitLens — Executive Profit & Loss Dashboard"
        dataset={activeDataset}
        activeFilterCount={activeFilterCount}
        duplicateMode={duplicateMode}
        rowCount={dashboard?.row_count ?? activeDataset.row_count}
      />

      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">Profit &amp; Loss Analytics Dashboard</h1>
          <p className="pl-page-subtitle">
            Active Dataset: <strong>{activeDataset.display_name}</strong> ({activeDataset.encoding_used})
          </p>
        </div>

        <div className="pl-stack-sm no-print" style={{ alignItems: "flex-end" }}>
          <div className="pl-row-wrap">
            <Link to="/inspector" className="pl-btn pl-btn-secondary pl-btn-sm">
              Open Product &amp; Loss Inspector
            </Link>
            <Link to="/insights" className="pl-btn pl-btn-secondary pl-btn-sm">
              Insights &amp; Profit Doctor
            </Link>
            <ExportActionBar
              datasetId={datasetId}
              filters={filters}
              trendGranularity={trendGranularity}
              rowCount={dashboard?.row_count ?? null}
              disabled={loading && !dashboard}
            />
          </div>
        </div>
      </div>

      <GlobalFilterBar
        filterBounds={activeDataset.filter_bounds}
        rowCount={dashboard?.row_count ?? null}
      />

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
                  : "Dashboard Load Failed"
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

      {loading && !dashboard && (
        <Card title="Loading Analytics Snapshot">
          <LoadingSkeleton rows={6} />
        </Card>
      )}

      {dashboard && dashboard.row_count === 0 && (
        <Alert
          tone="warn"
          title="No Matching Order Lines"
          action={
            <Button size="sm" variant="secondary" onClick={resetFilters}>
              Reset Filters
            </Button>
          }
        >
          No transactions match your current filter combination. Adjust or reset filters above to
          restore charts and KPIs.
        </Alert>
      )}

      {dashboard && (
        <>
          <span className="pl-sr-only" aria-live="polite" role="status">
            {`Dashboard updated: ${dashboard.row_count} matching order lines`}
          </span>

          <KpiStrip
            kpis={dashboard.kpis}
            containsNonPositiveRows={dashboard.contains_non_positive_rows}
            disclaimers={dashboard.disclaimers}
          />

          {dashboard.row_count > 0 && (
            <>
              <MonthlyTrendChart
                trends={dashboard.trends}
                granularity={trendGranularity}
                onGranularityChange={setTrendGranularity}
                disabled={loading}
              />

              <CategoryBreakdownChart
                byCategory={dashboard.by_category}
                bySubCategory={dashboard.by_sub_category}
              />

              <ProfitabilityMatrixPanel
                datasetId={datasetId}
                filters={filters}
                dashboardKpis={dashboard.kpis}
              />

              <DiscountTierPanel
                byDiscountTier={dashboard.by_discount_tier}
                disclaimer={dashboard.disclaimers?.discount_causality}
              />

              <RegionSegmentShipPanel
                byRegion={dashboard.by_region}
                byState={dashboard.by_state}
                bySegment={dashboard.by_segment}
                byShipMode={dashboard.by_ship_mode}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}
