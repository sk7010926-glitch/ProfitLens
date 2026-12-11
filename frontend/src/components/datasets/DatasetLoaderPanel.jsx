import { useId, useRef, useState } from "react";
import { Alert, Badge, Button, Card } from "../ui/index.js";

export default function DatasetLoaderPanel({
  emailVerified,
  ingesting,
  maxUploadSizeMb = null,
  onLoadBuiltin,
  onUploadFile,
}) {
  const fileInputId = useId();
  const fileInputRef = useRef(null);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [clientGateError, setClientGateError] = useState("");

  function validateAndStageFile(file) {
    setClientGateError("");
    if (!file) {
      setSelectedFile(null);
      return false;
    }
    const lowerName = (file.name || "").toLowerCase();
    if (!/\.(csv|xlsx|xlsm|xls)$/i.test(lowerName)) {
      setClientGateError("Only .csv, .xlsx, .xlsm, and .xls files are supported.");
      setSelectedFile(null);
      return false;
    }
    if (file.size === 0) {
      setClientGateError("Selected file is empty.");
      setSelectedFile(null);
      return false;
    }
    if (maxUploadSizeMb != null && maxUploadSizeMb > 0) {
      const maxBytes = maxUploadSizeMb * 1024 * 1024;
      if (file.size > maxBytes) {
        setClientGateError(
          `File exceeds the maximum upload size of ${maxUploadSizeMb} MB.`
        );
        setSelectedFile(null);
        return false;
      }
    }
    setSelectedFile(file);
    return true;
  }

  async function handleFileSelect(e) {
    const file = e.target.files?.[0];
    validateAndStageFile(file);
  }

  async function handleDrop(e) {
    e.preventDefault();
    setDragOver(false);
    if (!emailVerified || ingesting) return;
    const file = e.dataTransfer?.files?.[0];
    if (validateAndStageFile(file)) {
      await onUploadFile(file);
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleUploadClick() {
    if (!selectedFile || ingesting || !emailVerified) return;
    await onUploadFile(selectedFile);
    setSelectedFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  return (
    <div className="pl-grid-2">
      <Card
        title="Built-In Reference Dataset"
        subtitle="Sample - Superstore.csv (Read-only shared source)"
        headerRight={<Badge tone="info">9,994 rows</Badge>}
      >
        <div className="pl-stack-md">
          <p className="pl-muted" style={{ margin: 0 }}>
            Loads an isolated, non-destructive user-owned session of the Superstore retail
            dataset. The original source CSV remains strictly untouched.
          </p>
          <div className="pl-row-wrap">
            <Button
              onClick={onLoadBuiltin}
              loading={ingesting}
              disabled={!emailVerified || ingesting}
            >
              Load Built-In Superstore Dataset
            </Button>
          </div>
        </div>
      </Card>

      <Card
        title="Upload Custom Retail CSV / Excel"
        subtitle={
          maxUploadSizeMb != null
            ? `Max size: ${maxUploadSizeMb} MB | .csv, .xlsx, .xlsm, or .xls`
            : "Server-enforced size limit | .csv, .xlsx, .xlsm, or .xls"
        }
        headerRight={<Badge tone="neutral">21 Required Columns</Badge>}
      >
        <div className="pl-stack-md">
          <div
            className={`pl-dropzone ${dragOver ? "drag-over" : ""}`}
            role="region"
            aria-label="CSV or Excel file upload dropzone"
            onDragOver={(e) => {
              e.preventDefault();
              if (emailVerified && !ingesting) setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
          >
            <input
              id={fileInputId}
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx,.xlsm,.xls,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel.sheet.macroEnabled.12,application/vnd.ms-excel"
              aria-label="Choose CSV or Excel file to upload"
              onChange={handleFileSelect}
              disabled={!emailVerified || ingesting}
              style={{ display: "none" }}
            />

            <div className="pl-stack-sm" style={{ alignItems: "center" }}>
              <p style={{ margin: 0, fontWeight: 500 }}>
                Drag &amp; drop a <span className="mono">.csv</span>,{" "}
                <span className="mono">.xlsx</span>, <span className="mono">.xlsm</span>, or{" "}
                <span className="mono">.xls</span> file here, or choose from your computer
              </p>
              <Button
                variant="secondary"
                size="sm"
                disabled={!emailVerified || ingesting}
                onClick={() => fileInputRef.current?.click()}
              >
                Browse CSV / Excel File
              </Button>

              {selectedFile && (
                <p className="pl-small" style={{ margin: "4px 0 0" }}>
                  Selected: <strong>{selectedFile.name}</strong> (
                  {(selectedFile.size / 1024).toFixed(1)} KB)
                </p>
              )}
            </div>
          </div>

          {clientGateError && <Alert tone="error">{clientGateError}</Alert>}

          <div className="pl-row-between">
            <span className="pl-field-hint">
              Backend validates schema, encodings, dates, numeric types, and business rules.
            </span>
            <Button
              onClick={handleUploadClick}
              loading={ingesting}
              disabled={!emailVerified || !selectedFile || ingesting}
            >
              Upload &amp; Validate File
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
