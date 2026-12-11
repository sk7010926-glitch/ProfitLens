import { apiRequest } from "./client.js";

export function fetchDashboard(
  datasetId,
  { filters, trendGranularity = "monthly", signal } = {}
) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}/dashboard`, {
    method: "POST",
    body: {
      filters,
      trend_granularity: trendGranularity,
    },
    signal,
  });
}

export function fetchInspector(
  datasetId,
  {
    view = "loss_lines",
    search = "",
    sortBy = null,
    sortDir = "asc",
    page = 1,
    pageSize = 50,
    filters,
    signal,
  } = {}
) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}/inspector`, {
    method: "POST",
    body: {
      view,
      search,
      sort_by: sortBy,
      sort_dir: sortDir,
      page,
      page_size: pageSize,
      filters,
    },
    signal,
  });
}

export function fetchMatrix(
  datasetId,
  {
    filters,
    salesThreshold = null,
    marginThresholdPct = 0.0,
    limit = 250,
    signal,
  } = {}
) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}/matrix`, {
    method: "POST",
    body: {
      filters,
      sales_threshold: salesThreshold,
      margin_threshold_pct: marginThresholdPct,
      limit,
    },
    signal,
  });
}

export function fetchInsights(datasetId, { filters, signal } = {}) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}/insights`, {
    method: "POST",
    body: {
      filters,
    },
    signal,
  });
}
