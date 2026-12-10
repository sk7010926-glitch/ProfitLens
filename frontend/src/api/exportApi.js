import { downloadApiFile } from "./client.js";

export function downloadCleanedDatasetCsv(datasetId, signal) {
  return downloadApiFile(
    `/datasets/${encodeURIComponent(datasetId)}/export/cleaned-csv`,
    {
      method: "GET",
      defaultFilename: `profitlens_cleaned_${datasetId}.csv`,
      signal,
    }
  );
}

export function downloadFilteredCsv(datasetId, filters, signal) {
  return downloadApiFile(
    `/datasets/${encodeURIComponent(datasetId)}/export/csv`,
    {
      method: "POST",
      body: { filters },
      defaultFilename: `profitlens_filtered_${datasetId}.csv`,
      signal,
    }
  );
}

export function downloadFilteredJson(
  datasetId,
  filters,
  trendGranularity = "monthly",
  signal
) {
  return downloadApiFile(
    `/datasets/${encodeURIComponent(datasetId)}/export/json`,
    {
      method: "POST",
      body: {
        filters,
        trend_granularity: trendGranularity,
      },
      defaultFilename: `profitlens_summary_${datasetId}.json`,
      signal,
    }
  );
}
