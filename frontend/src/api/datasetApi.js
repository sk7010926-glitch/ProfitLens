import { apiRequest } from "./client.js";

export function listDatasets(signal) {
  return apiRequest("/datasets", { method: "GET", signal });
}

export function loadBuiltinDataset(signal) {
  return apiRequest("/datasets/builtin", { method: "POST", signal });
}

export function uploadDatasetFile(file, signal) {
  const formData = new FormData();
  formData.append("file", file);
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
