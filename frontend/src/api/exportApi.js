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
