import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import * as datasetApi from "../api/datasetApi.js";
import * as errorReportApi from "../api/errorReportApi.js";
import { useAuth } from "./AuthContext.jsx";
import { useFilters } from "./FilterContext.jsx";

const DatasetContext = createContext(null);

export function DatasetProvider({ children }) {
  const { isAuthenticated, user, updateQuota } = useAuth();
  const { resetFilters } = useFilters();

  const [datasets, setDatasets] = useState([]);
  const [activeDataset, setActiveDataset] = useState(null);
  const [errorReports, setErrorReports] = useState([]);
  const [errorReportQuota, setErrorReportQuota] = useState(null);
  const [activeErrorReport, setActiveErrorReport] = useState(null);

  const [reportQuery, setReportQuery] = useState({
    page: 1,
    pageSize: 50,
    column: "",
    errorType: "",
  });

  const [loadingWorkspace, setLoadingWorkspace] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [probingSheet, setProbingSheet] = useState(false);
  const [pendingMappingProbe, setPendingMappingProbe] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [loadingReport, setLoadingReport] = useState(false);

  const [workspaceError, setWorkspaceError] = useState(null);
  const [datasetRecoveryNotice, setDatasetRecoveryNotice] = useState("");
  const [reportError, setReportError] = useState(null);

  const listSeqRef = useRef(0);
  const detailSeqRef = useRef(0);
  const reportSeqRef = useRef(0);
  const listAbortRef = useRef(null);
  const detailAbortRef = useRef(null);
  const reportAbortRef = useRef(null);
  const ingestAbortRef = useRef(null);

  const clearDatasetState = useCallback(() => {
    listSeqRef.current += 1;
    detailSeqRef.current += 1;
    reportSeqRef.current += 1;
    listAbortRef.current?.abort();
    detailAbortRef.current?.abort();
    reportAbortRef.current?.abort();
    ingestAbortRef.current?.abort();

    setDatasets([]);
    setActiveDataset(null);
    setErrorReports([]);
    setErrorReportQuota(null);
    setActiveErrorReport(null);
    setReportQuery({ page: 1, pageSize: 50, column: "", errorType: "" });
    setWorkspaceError(null);
    setDatasetRecoveryNotice("");
    setReportError(null);
    setLoadingWorkspace(false);
    setIngesting(false);
    setProbingSheet(false);
    setPendingMappingProbe(null);
    setLoadingDetail(false);
    setLoadingReport(false);
  }, []);

  const refreshLists = useCallback(async () => {
    if (!isAuthenticated) return;
    listAbortRef.current?.abort();
    const controller = new AbortController();
    listAbortRef.current = controller;
    const seq = ++listSeqRef.current;
    setLoadingWorkspace(true);
    try {
      const [dsData, repData] = await Promise.all([
        datasetApi.listDatasets(controller.signal),
        errorReportApi.listErrorReports(controller.signal),
      ]);
      if (seq !== listSeqRef.current) return;
      setDatasets(dsData?.datasets || []);
      if (dsData?.quota) updateQuota(dsData.quota);
      setErrorReports(repData?.reports || []);
      setErrorReportQuota(repData?.quota || null);
    } catch (err) {
      if (err?.name === "AbortError" || seq !== listSeqRef.current) return;
      setWorkspaceError(err);
    } finally {
      if (seq === listSeqRef.current) {
        setLoadingWorkspace(false);
      }
    }
  }, [isAuthenticated, updateQuota]);

  useEffect(() => {
    if (!isAuthenticated || !user?.id) {
      clearDatasetState();
      return;
    }
    refreshLists();
    return () => {
      listAbortRef.current?.abort();
      detailAbortRef.current?.abort();
      reportAbortRef.current?.abort();
    };
  }, [isAuthenticated, user?.id, clearDatasetState, refreshLists]);

  const fetchErrorReportPage = useCallback(
    async (reportId, queryOverride = {}) => {
      if (!reportId) return null;
      reportAbortRef.current?.abort();
      const controller = new AbortController();
      reportAbortRef.current = controller;
      const seq = ++reportSeqRef.current;

      const nextQuery = {
        page: queryOverride.page ?? reportQuery.page,
        pageSize: queryOverride.pageSize ?? reportQuery.pageSize,
        column: queryOverride.column ?? reportQuery.column,
        errorType: queryOverride.errorType ?? reportQuery.errorType,
      };
      setReportQuery(nextQuery);
      setLoadingReport(true);
      setReportError(null);

      try {
        const payload = await errorReportApi.getErrorReport(
          reportId,
          nextQuery,
          controller.signal
        );
        if (seq !== reportSeqRef.current) return null;
        setActiveErrorReport(payload);
        return payload;
      } catch (err) {
        if (err?.name === "AbortError" || seq !== reportSeqRef.current) return null;
        if (err?.status === 403 || err?.status === 404) {
          setActiveErrorReport(null);
        }
        setReportError(err);
        return null;
      } finally {
        if (seq === reportSeqRef.current) {
          setLoadingReport(false);
        }
      }
    },
    [reportQuery]
  );

  const selectDataset = useCallback(
    async (datasetId) => {
      if (!datasetId) return null;
      detailAbortRef.current?.abort();
      const controller = new AbortController();
      detailAbortRef.current = controller;
      const seq = ++detailSeqRef.current;

      setLoadingDetail(true);
      setWorkspaceError(null);
      setDatasetRecoveryNotice("");

      try {
        const detail = await datasetApi.getDatasetDetail(datasetId, controller.signal);
        if (seq !== detailSeqRef.current) return null;
        setActiveDataset(detail);
        resetFilters();
        if (detail.error_report_id) {
          fetchErrorReportPage(detail.error_report_id, {
            page: 1,
            pageSize: 50,
            column: "",
            errorType: "",
          });
        } else {
          setActiveErrorReport(null);
          setReportError(null);
        }
        return detail;
      } catch (err) {
        if (err?.name === "AbortError" || seq !== detailSeqRef.current) return null;
        if (err?.status === 403) {
          setActiveDataset(null);
          setWorkspaceError(err);
        } else if (err?.status === 404) {
          setActiveDataset(null);
          setDatasetRecoveryNotice(
            "The selected dataset session has expired or is no longer available. Reload Sample Superstore or upload a CSV below."
          );
          refreshLists();
        } else {
          setWorkspaceError(err);
        }
        return null;
      } finally {
        if (seq === detailSeqRef.current) {
          setLoadingDetail(false);
        }
      }
    },
    [fetchErrorReportPage, refreshLists, resetFilters]
  );

  const loadBuiltin = useCallback(async () => {
    if (ingesting) return null;
    ingestAbortRef.current?.abort();
    detailAbortRef.current?.abort();
    reportAbortRef.current?.abort();
    const controller = new AbortController();
    ingestAbortRef.current = controller;
    const seq = ++detailSeqRef.current;
    const rSeq = ++reportSeqRef.current;

    setIngesting(true);
    setLoadingDetail(false);
    setLoadingReport(false);
    setWorkspaceError(null);
    setDatasetRecoveryNotice("");
    setReportError(null);

    try {
      const detail = await datasetApi.loadBuiltinDataset(controller.signal);
      if (seq !== detailSeqRef.current || rSeq !== reportSeqRef.current) return null;
      setActiveDataset(detail);
      setActiveErrorReport(null);
      resetFilters();
      await refreshLists();
      return detail;
    } catch (err) {
      if (err?.name !== "AbortError" && seq === detailSeqRef.current) {
        setWorkspaceError(err);
      }
      return null;
    } finally {
      if (seq === detailSeqRef.current) {
        setIngesting(false);
      }
    }
  }, [ingesting, refreshLists, resetFilters]);

  const uploadCsv = useCallback(
    async (file) => {
      if (ingesting || !file) return null;
      ingestAbortRef.current?.abort();
      detailAbortRef.current?.abort();
      reportAbortRef.current?.abort();
      const controller = new AbortController();
      ingestAbortRef.current = controller;
      const seq = ++detailSeqRef.current;
      const rSeq = ++reportSeqRef.current;

      setIngesting(true);
      setLoadingDetail(false);
      setLoadingReport(false);
      setWorkspaceError(null);
      setDatasetRecoveryNotice("");
      setReportError(null);

      try {
        const probe = await datasetApi.inspectDatasetColumns(file, {
          signal: controller.signal,
        });
        if (seq !== detailSeqRef.current || rSeq !== reportSeqRef.current) return null;

        const excelFormats = new Set(["xlsx", "xlsm", "xls"]);
        if (probe && (probe.requires_confirmation || excelFormats.has(probe.file_format))) {
          setPendingMappingProbe({ file, probe });
          return null;
        }

        const detail = await datasetApi.uploadDatasetFile(file, {
          signal: controller.signal,
        });
        if (seq !== detailSeqRef.current || rSeq !== reportSeqRef.current) return null;
        setActiveDataset(detail);
        setActiveErrorReport(null);
        resetFilters();
        await refreshLists();
        return detail;
      } catch (err) {
        if (err?.name === "AbortError" || seq !== detailSeqRef.current) return null;
        setWorkspaceError(err);
        if (err?.errorReport?.report_id) {
          await refreshLists();
          await fetchErrorReportPage(err.errorReport.report_id, {
            page: 1,
            pageSize: 50,
            column: "",
            errorType: "",
          });
        }
        return null;
      } finally {
        if (seq === detailSeqRef.current) {
          setIngesting(false);
        }
      }
    },
    [fetchErrorReportPage, ingesting, refreshLists, resetFilters]
  );

  const cancelPendingMapping = useCallback(() => {
    setPendingMappingProbe(null);
  }, []);

  const switchMappingSheet = useCallback(
    async (nextSheet) => {
      if (!pendingMappingProbe?.file || probingSheet) return;
      setProbingSheet(true);
      setWorkspaceError(null);
      try {
        const probe = await datasetApi.inspectDatasetColumns(pendingMappingProbe.file, {
          sheetName: nextSheet,
        });
        setPendingMappingProbe((prev) => (prev ? { ...prev, probe } : null));
      } catch (err) {
        setWorkspaceError(err);
      } finally {
        setProbingSheet(false);
      }
    },
    [pendingMappingProbe, probingSheet]
  );

  const confirmMappedUpload = useCallback(
    async (columnMapping, sheetName = null) => {
      if (!pendingMappingProbe?.file || ingesting) return null;
      ingestAbortRef.current?.abort();
      detailAbortRef.current?.abort();
      reportAbortRef.current?.abort();
      const controller = new AbortController();
      ingestAbortRef.current = controller;
      const seq = ++detailSeqRef.current;
      const rSeq = ++reportSeqRef.current;

      setIngesting(true);
      setWorkspaceError(null);
      setDatasetRecoveryNotice("");
      setReportError(null);

      try {
        const detail = await datasetApi.uploadDatasetFile(pendingMappingProbe.file, {
          sheetName,
          columnMapping,
          mappingConfirmed: true,
          signal: controller.signal,
        });
        if (seq !== detailSeqRef.current || rSeq !== reportSeqRef.current) return null;
        setPendingMappingProbe(null);
        setActiveDataset(detail);
        setActiveErrorReport(null);
        resetFilters();
        await refreshLists();
        return detail;
      } catch (err) {
        if (err?.name === "AbortError" || seq !== detailSeqRef.current) return null;
        setPendingMappingProbe(null);
        setWorkspaceError(err);
        if (err?.errorReport?.report_id) {
          await refreshLists();
          await fetchErrorReportPage(err.errorReport.report_id, {
            page: 1,
            pageSize: 50,
            column: "",
            errorType: "",
          });
        }
        return null;
      } finally {
        if (seq === detailSeqRef.current) {
          setIngesting(false);
        }
      }
    },
    [fetchErrorReportPage, ingesting, pendingMappingProbe, refreshLists, resetFilters]
  );

  const removeDataset = useCallback(
    async (datasetId) => {
      detailSeqRef.current += 1;
      detailAbortRef.current?.abort();
      setWorkspaceError(null);
      try {
        const res = await datasetApi.deleteDataset(datasetId);
        if (activeDataset?.dataset_id === datasetId) {
          setActiveDataset(null);
          resetFilters();
        }
        await refreshLists();
        return res;
      } catch (err) {
        setWorkspaceError(err);
        if (err?.status === 404) {
          await refreshLists();
        }
        return null;
      }
    },
    [activeDataset?.dataset_id, refreshLists, resetFilters]
  );

  const removeErrorReport = useCallback(
    async (reportId) => {
      setReportError(null);
      try {
        const res = await errorReportApi.deleteErrorReport(reportId);
        if (activeErrorReport?.report_id === reportId) {
          setActiveErrorReport(null);
        }
        await refreshLists();
        return res;
      } catch (err) {
        setWorkspaceError(err);
        if (err?.status === 404) {
          await refreshLists();
        }
        return null;
      }
    },
    [activeErrorReport?.report_id, refreshLists]
  );

  return (
    <DatasetContext.Provider
      value={{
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
        clearDatasetState,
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
      }}
    >
      {children}
    </DatasetContext.Provider>
  );
}

export function useDataset() {
  const ctx = useContext(DatasetContext);
  if (!ctx) {
    throw new Error("useDataset must be used inside DatasetProvider");
  }
  return ctx;
}
