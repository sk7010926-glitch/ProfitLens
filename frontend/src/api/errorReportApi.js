import { apiRequest, downloadApiFile } from "./client.js";

export function listErrorReports(signal) {
  return apiRequest("/datasets/error-reports", { method: "GET", signal });
}

export function getErrorReport(
  reportId,
  { page = 1, pageSize = 50, column = "", errorType = "" } = {},
  signal
) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (column) params.set("column", column);
  if (errorType) params.set("error_type", errorType);

  return apiRequest(
    `/datasets/error-reports/${encodeURIComponent(reportId)}?${params.toString()}`,
    { method: "GET", signal }
  );
}

export function downloadErrorReportCsv(reportId, signal) {
  return downloadApiFile(
    `/datasets/error-reports/${encodeURIComponent(reportId)}/download`,
    {
      method: "GET",
      defaultFilename: `validation_error_report_${reportId}.csv`,
      signal,
    }
  );
}

export function deleteErrorReport(reportId, signal) {
  return apiRequest(`/datasets/error-reports/${encodeURIComponent(reportId)}`, {
    method: "DELETE",
    signal,
  });
}
