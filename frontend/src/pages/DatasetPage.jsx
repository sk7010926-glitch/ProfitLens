import * as errorReportApi from "../api/errorReportApi.js";
import ColumnMappingModal from "../components/datasets/ColumnMappingModal.jsx";
import DataCleaningSummaryPanel from "../components/datasets/DataCleaningSummaryPanel.jsx";
import DataLineagePanel from "../components/datasets/DataLineagePanel.jsx";
import DatasetListPanel from "../components/datasets/DatasetListPanel.jsx";
import DatasetLoaderPanel from "../components/datasets/DatasetLoaderPanel.jsx";
import QuotaBanner from "../components/datasets/QuotaBanner.jsx";
import ValidationErrorReportPanel from "../components/datasets/ValidationErrorReportPanel.jsx";
import ValidationSummaryCard from "../components/datasets/ValidationSummaryCard.jsx";
import { Alert, Button, LoadingSkeleton } from "../components/ui/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useDataset } from "../context/DatasetContext.jsx";

export default function DatasetPage() {
  const { user, maxUploadSizeMb } = useAuth();
  const {
    datasets,
    activeDataset,
    errorReports,
    errorReportQuota,
    activeErrorReport,
    reportQuery,
    loadingWorkspace,
    ingesting,
    probingSheet,
    pendingMappingProbe,
    loadingDetail,
    loadingReport,
    workspaceError,
    datasetRecoveryNotice,
    reportError,
    setWorkspaceError,
    refreshLists,
    selectDataset,
    loadBuiltin,
    uploadCsv,
    cancelPendingMapping,
    switchMappingSheet,
    confirmMappedUpload,
    removeDataset,
    fetchErrorReportPage,
    removeErrorReport,
  } = useDataset();

  async function handleInspectReport(reportId) {
    await fetchErrorReportPage(reportId, {
      page: 1,
      pageSize: 50,
      column: "",
      errorType: "",
    });
  }

  async function handleDownloadReport(reportId) {
    setWorkspaceError(null);
    try {
      await errorReportApi.downloadErrorReportCsv(reportId);
    } catch (err) {
      setWorkspaceError(err);
    }
  }

  function handleReportQueryChange(nextQuery) {
    if (!activeErrorReport?.report_id) return;
    fetchErrorReportPage(activeErrorReport.report_id, nextQuery);
  }

  return (
    <div className="pl-stack-lg">
      <div className="pl-page-header">
        <div>
          <h1 className="pl-page-title">Dataset &amp; Quality Hub</h1>
          <p className="pl-page-subtitle">
            Load the built-in Superstore dataset or upload a retail order-line CSV for validation,
            non-destructive cleaning, and quality inspection.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={refreshLists} loading={loadingWorkspace}>
          Refresh Workspace
        </Button>
      </div>

      <QuotaBanner errorReportQuota={errorReportQuota} />

      {datasetRecoveryNotice && (
        <Alert
          tone="warn"
          title="Dataset Session Expired or Unavailable"
          action={
            <Button
              size="sm"
              onClick={loadBuiltin}
              disabled={!user?.email_verified || ingesting}
            >
              Reload Sample Superstore
            </Button>
          }
        >
          {datasetRecoveryNotice}
        </Alert>
      )}

      {workspaceError && (
        <Alert
          tone={workspaceError.status === 422 ? "error" : "warn"}
          title={
            workspaceError.status === 413
              ? "File Too Large"
              : workspaceError.status === 409
                ? "Quota or Conflict Limit Reached"
                : workspaceError.status === 403
                  ? "Access Denied"
                  : workspaceError.status === 429
                    ? "Rate Limit Exceeded"
                    : workspaceError.status === 503
                      ? "Service Temporarily Busy"
                      : "Dataset Request Failed"
          }
          action={
            workspaceError.status === 503 ? (
              <Button size="sm" variant="secondary" onClick={refreshLists}>
                Retry
              </Button>
            ) : null
          }
        >
          <p style={{ margin: 0 }}>{workspaceError.message}</p>
          {workspaceError.retryAfterSeconds && (
            <p className="pl-small" style={{ margin: "4px 0 0" }}>
              Suggested retry delay: {workspaceError.retryAfterSeconds}s.
            </p>
          )}
        </Alert>
      )}

      <DatasetLoaderPanel
        emailVerified={Boolean(user?.email_verified)}
        ingesting={ingesting}
        maxUploadSizeMb={maxUploadSizeMb}
        onLoadBuiltin={loadBuiltin}
        onUploadFile={uploadCsv}
      />

      {loadingDetail && (
        <div className="pl-card">
          <LoadingSkeleton rows={4} />
        </div>
      )}

      {activeDataset && !loadingDetail && (
        <>
          <ValidationSummaryCard dataset={activeDataset} />
          <DataCleaningSummaryPanel dataset={activeDataset} />
          <DataLineagePanel dataset={activeDataset} />
        </>
      )}

      {(activeErrorReport || loadingReport || reportError) && (
        <ValidationErrorReportPanel
          report={activeErrorReport}
          query={reportQuery}
          loading={loadingReport}
          error={reportError}
          onQueryChange={handleReportQueryChange}
        />
      )}

      <DatasetListPanel
        datasets={datasets}
        activeDatasetId={activeDataset?.dataset_id}
        loadingWorkspace={loadingWorkspace}
        onSelectDataset={selectDataset}
        onDeleteDataset={removeDataset}
        errorReports={errorReports}
        activeReportId={activeErrorReport?.report_id}
        onInspectReport={handleInspectReport}
        onDownloadReport={handleDownloadReport}
        onDeleteReport={removeErrorReport}
      />

      <ColumnMappingModal
        pending={pendingMappingProbe}
        ingesting={ingesting}
        probingSheet={probingSheet}
        onSwitchSheet={switchMappingSheet}
        onConfirm={confirmMappedUpload}
        onCancel={cancelPendingMapping}
      />
    </div>
  );
}
