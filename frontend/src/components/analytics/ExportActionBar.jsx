import { useRef, useState } from "react";
import * as exportApi from "../../api/exportApi.js";
import { Alert, Button } from "../ui/index.js";

export default function ExportActionBar({
  datasetId,
  filters,
  trendGranularity = "monthly",
  rowCount = null,
  disabled = false,
}) {
  const [downloadingType, setDownloadingType] = useState(null);
  const [exportErr, setExportErr] = useState("");
  const abortRef = useRef(null);

  async function handleExport(kind) {
    if (!datasetId || downloadingType || disabled) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setDownloadingType(kind);
    setExportErr("");
    try {
      if (kind === "csv") {
        await exportApi.downloadFilteredCsv(datasetId, filters, controller.signal);
      } else {
        await exportApi.downloadFilteredJson(
          datasetId,
          filters,
          trendGranularity,
          controller.signal
        );
      }
    } catch (err) {
      if (err?.name !== "AbortError") {
        setExportErr(err?.message || "Failed to export filtered data.");
      }
    } finally {
      setDownloadingType(null);
    }
  }

  return (
    <div className="pl-stack-sm no-print">
      <div className="pl-row-wrap">
        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || !datasetId || Boolean(downloadingType)}
          loading={downloadingType === "csv"}
          onClick={() => handleExport("csv")}
        >
          Export Filtered CSV
        </Button>

        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || !datasetId || Boolean(downloadingType)}
          loading={downloadingType === "json"}
          onClick={() => handleExport("json")}
        >
          Export Filtered JSON
        </Button>

        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || !datasetId}
          onClick={() => window.print()}
        >
          Print / Save PDF
        </Button>
      </div>

      {rowCount === 0 && (
        <span className="pl-small pl-muted">
          Current filters match 0 rows — filtered exports will include schema headers and zero data
          rows.
        </span>
      )}

      {exportErr && <Alert tone="error">{exportErr}</Alert>}
    </div>
  );
}
