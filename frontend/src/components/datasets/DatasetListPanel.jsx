import { useState } from "react";
import { Badge, Button, Card, DataTable, Modal } from "../ui/index.js";
import { formatBytes, formatDateTime, formatNumber } from "../../utils/formatters.js";

export default function DatasetListPanel({
  datasets,
  activeDatasetId,
  loadingWorkspace,
  onSelectDataset,
  onDeleteDataset,
  errorReports,
  activeReportId,
  onInspectReport,
  onDownloadReport,
  onDeleteReport,
}) {
  const [confirmTarget, setConfirmTarget] = useState(null); // { kind: 'dataset'|'report', id, name }
  const [deleting, setDeleting] = useState(false);

  async function handleConfirmDelete() {
    if (!confirmTarget || deleting) return;
    setDeleting(true);
    try {
      if (confirmTarget.kind === "dataset") {
        await onDeleteDataset(confirmTarget.id);
      } else {
        await onDeleteReport(confirmTarget.id);
      }
      setConfirmTarget(null);
    } finally {
      setDeleting(false);
    }
  }

  const datasetColumns = [
    {
      key: "display_name",
      label: "Dataset",
      render: (row) => (
        <div className="pl-row-wrap" style={{ gap: 6 }}>
          <Badge tone={row.source_type === "builtin" ? "info" : "neutral"}>
            {row.source_type === "builtin" ? "Built-In" : "Upload"}
          </Badge>
          <strong>{row.display_name}</strong>
          {row.dataset_id === activeDatasetId && <Badge tone="pass">Active</Badge>}
        </div>
      ),
    },
    {
      key: "row_count",
      label: "Rows",
      className: "tabular-nums",
      render: (row) => formatNumber(row.row_count),
    },
    {
      key: "encoding_used",
      label: "Encoding",
      render: (row) => <span className="mono">{row.encoding_used}</span>,
    },
    {
      key: "compressed_size_bytes",
      label: "Stored Size",
      className: "tabular-nums",
      render: (row) => formatBytes(row.compressed_size_bytes),
    },
    {
      key: "expires_at",
      label: "Expires",
      render: (row) => formatDateTime(row.expires_at),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row) => (
        <div className="pl-row-wrap">
          <Button
            size="sm"
            variant={row.dataset_id === activeDatasetId ? "primary" : "secondary"}
            onClick={() => onSelectDataset(row.dataset_id)}
          >
            {row.dataset_id === activeDatasetId ? "Reload Details" : "Open"}
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={() =>
              setConfirmTarget({
                kind: "dataset",
                id: row.dataset_id,
                name: row.display_name,
              })
            }
          >
            Delete
          </Button>
        </div>
      ),
    },
  ];

  const reportColumns = [
    {
      key: "display_name",
      label: "File / Report",
      render: (row) => (
        <div className="pl-row-wrap" style={{ gap: 6 }}>
          <Badge tone={row.validation_status === "FAIL" ? "fail" : "warn"}>
            {row.validation_status}
          </Badge>
          <strong>{row.display_name}</strong>
          {row.report_id === activeReportId && <Badge tone="info">Viewing</Badge>}
        </div>
      ),
    },
    {
      key: "total_errors",
      label: "Errors",
      className: "tabular-nums",
      render: (row) =>
        `${formatNumber(row.total_errors)} (${formatNumber(row.affected_rows)} rows)`,
    },
    {
      key: "validation_incomplete",
      label: "Scan Coverage",
      render: (row) =>
        row.validation_incomplete ? (
          <Badge tone="warn">Incomplete scan</Badge>
        ) : (
          <Badge tone="neutral">Complete</Badge>
        ),
    },
    {
      key: "expires_at",
      label: "Expires",
      render: (row) => formatDateTime(row.expires_at),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row) => (
        <div className="pl-row-wrap">
          <Button size="sm" variant="secondary" onClick={() => onInspectReport(row.report_id)}>
            Inspect
          </Button>
          <Button size="sm" variant="secondary" onClick={() => onDownloadReport(row.report_id)}>
            Download CSV
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={() =>
              setConfirmTarget({
                kind: "report",
                id: row.report_id,
                name: row.display_name,
              })
            }
          >
            Delete
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="pl-stack-md">
      <Card
        title="Your Active Dataset Sessions"
        subtitle="Datasets belong strictly to your user account and expire cleanly per TTL policy."
        headerRight={loadingWorkspace ? <Badge tone="info">Syncing...</Badge> : null}
      >
        <DataTable
          columns={datasetColumns}
          rows={datasets}
          rowKey={(row) => row.dataset_id}
          emptyMessage="No datasets loaded yet. Load the built-in Superstore dataset or upload a CSV above."
        />
      </Card>

      {errorReports.length > 0 && (
        <Card
          title="Saved Validation Error Reports"
          subtitle="Includes rejected (FAIL) uploads so you can inspect errors and download complete CSV error reports."
        >
          <DataTable
            columns={reportColumns}
            rows={errorReports}
            rowKey={(row) => row.report_id}
            emptyMessage="No validation error reports."
          />
        </Card>
      )}

      <Modal
        open={Boolean(confirmTarget)}
        title={
          confirmTarget?.kind === "dataset"
            ? "Delete Dataset Session"
            : "Delete Validation Error Report"
        }
        onClose={() => !deleting && setConfirmTarget(null)}
        footer={
          <>
            <Button
              variant="secondary"
              disabled={deleting}
              onClick={() => setConfirmTarget(null)}
            >
              Cancel
            </Button>
            <Button variant="danger" loading={deleting} onClick={handleConfirmDelete}>
              Confirm Delete
            </Button>
          </>
        }
      >
        <p style={{ margin: 0 }}>
          Are you sure you want to permanently delete{" "}
          <strong>{confirmTarget?.name}</strong>? This frees your quota immediately and cannot be
          undone.
        </p>
      </Modal>
    </div>
  );
}
