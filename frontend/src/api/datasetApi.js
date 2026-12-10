import { apiRequest } from "./client.js";

export function listDatasets(signal) {
  return apiRequest("/datasets", { method: "GET", signal });
}

export function loadBuiltinDataset(signal) {
  return apiRequest("/datasets/builtin", { method: "POST", signal });
}

export function inspectDatasetColumns(file, { sheetName = null, signal } = {}) {
  const formData = new FormData();
  formData.append("file", file);
  if (sheetName) {
    formData.append("sheet_name", sheetName);
  }
  return apiRequest("/datasets/inspect-columns", {
    method: "POST",
    body: formData,
    signal,
  });
}

export function uploadDatasetFile(file, optionsOrSignal) {
  const isSignal =
    optionsOrSignal &&
    typeof optionsOrSignal === "object" &&
    "aborted" in optionsOrSignal;
  const {
    sheetName = null,
    columnMapping = null,
    mappingConfirmed = true,
    signal = undefined,
  } = isSignal ? { signal: optionsOrSignal } : optionsOrSignal || {};

  const formData = new FormData();
  formData.append("file", file);
  if (sheetName) {
    formData.append("sheet_name", sheetName);
  }
  if (columnMapping) {
    formData.append("column_mapping", JSON.stringify(columnMapping));
    formData.append("mapping_confirmed", mappingConfirmed ? "true" : "false");
  }
  return apiRequest("/datasets/upload", {
    method: "POST",
    body: formData,
    signal,
  });
}

export function getDatasetDetail(datasetId, signal) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}`, {
    method: "GET",
    signal,
  });
}

export function deleteDataset(datasetId, signal) {
  return apiRequest(`/datasets/${encodeURIComponent(datasetId)}`, {
    method: "DELETE",
    signal,
  });
}
