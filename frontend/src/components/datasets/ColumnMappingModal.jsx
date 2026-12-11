import { useEffect, useId, useMemo, useState } from "react";
import { Alert, Badge, Button, Modal } from "../ui/index.js";

const FORMAT_BADGE_LABELS = {
  xlsx: "Excel (.xlsx)",
  xlsm: "Excel Macro (.xlsm)",
  xls: "Excel 97-2003 (.xls)",
  csv: "CSV",
};

function confidenceBadge(score, isAmbiguous, mappedValue) {
  if (!mappedValue) return <Badge tone="fail">Unmapped</Badge>;
  if (mappedValue === "__AUTO__") return <Badge tone="info">Auto 1..N</Badge>;
  if (isAmbiguous || score < 0.7) {
    return <Badge tone="warn">Ambiguous ({Math.round((score || 0) * 100)}%)</Badge>;
  }
  if (score >= 0.99) return <Badge tone="pass">Exact (100%)</Badge>;
  return <Badge tone="info">Alias ({Math.round((score || 0) * 100)}%)</Badge>;
}

export default function ColumnMappingModal({
  pending,
  ingesting,
  probingSheet,
  onSwitchSheet,
  onConfirm,
  onCancel,
}) {
  const sheetSelectId = useId();
  const [mapping, setMapping] = useState({});

  const probe = pending?.probe || null;
  const file = pending?.file || null;

  useEffect(() => {
    if (!probe) {
      setMapping({});
      return;
    }
    const next = {};
    for (const col of probe.required_columns || []) {
      const sug = probe.suggested_mapping?.[col] ?? null;
      if (col === "Row ID" && !sug) {
        next[col] = "__AUTO__";
      } else {
        next[col] = sug || "";
      }
    }
    setMapping(next);
  }, [probe]);

  const { duplicateSources, unmappedRequired } = useMemo(() => {
    if (!probe) return { duplicateSources: new Set(), unmappedRequired: [] };
    const counts = new Map();
    const missing = [];
    for (const col of probe.required_columns || []) {
      const val = mapping[col] || "";
      if (col === "Row ID" && val === "__AUTO__") continue;
      if (!val) {
        missing.push(col);
      } else {
        counts.set(val, (counts.get(val) || 0) + 1);
      }
    }
    const dups = new Set(
      [...counts.entries()].filter(([, cnt]) => cnt > 1).map(([src]) => src)
    );
    return { duplicateSources: dups, unmappedRequired: missing };
  }, [mapping, probe]);

  if (!pending || !probe || !file) return null;

  const ambiguousSet = new Set(probe.ambiguous_fields || []);
  const formulaErrors = probe.formula_errors_detected || [];
  const canSubmit =
    !ingesting &&
    !probingSheet &&
    duplicateSources.size === 0 &&
    unmappedRequired.length === 0;

  return (
    <Modal
      open={Boolean(pending)}
      wide
      title={`Confirm Spreadsheet Mapping — ${file.name}`}
      onClose={() => {
        if (!ingesting) onCancel();
      }}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={ingesting}>
            Cancel
          </Button>
          <Button
            onClick={() => onConfirm(mapping, probe.selected_sheet || null)}
            loading={ingesting}
            disabled={!canSubmit}
          >
            Confirm Mapping &amp; Upload
          </Button>
        </>
      }
    >
      <div className="pl-stack-md pl-mapping-modal-body">
        <div className="pl-row-between">
          <div className="pl-row-wrap">
            <Badge tone="info">{FORMAT_BADGE_LABELS[probe.file_format] || "CSV"}</Badge>
            <Badge tone="neutral">Encoding: {probe.encoding_used}</Badge>
            <Badge tone="neutral">{probe.source_columns?.length || 0} Source Columns</Badge>
          </div>
          {ambiguousSet.size > 0 && (
            <Badge tone="warn">{ambiguousSet.size} Ambiguous Field(s)</Badge>
          )}
        </div>

        {probe.file_format === "xlsm" && (
          <Alert tone="info" title="Safe Read-Only Mode (.xlsm)">
            Workbook macros (VBA) and embedded external links are stripped and never executed. Only
            cached worksheet values are imported.
          </Alert>
        )}

        {probe.sheets && probe.sheets.length > 0 && (
          <div className="pl-field">
            <label className="pl-label" htmlFor={sheetSelectId}>
              Excel Worksheet
            </label>
            <select
              id={sheetSelectId}
              className="pl-select"
              value={probe.selected_sheet || probe.sheets[0]}
              disabled={probingSheet || ingesting}
              onChange={(e) => onSwitchSheet(e.target.value)}
            >
              {probe.sheets.map((sheet) => (
                <option key={sheet} value={sheet}>
                  {sheet}
                </option>
              ))}
            </select>
          </div>
        )}

        {formulaErrors.length > 0 && (
          <Alert tone="error" title="Excel Formula Errors Detected in Sample">
            Found {formulaErrors.length} formula error cell(s) (for example{" "}
            <span className="mono">{formulaErrors[0].value}</span> at row{" "}
            {formulaErrors[0].excel_row_number}, column {formulaErrors[0].column}). Financial
            formula errors will be rejected on upload.
          </Alert>
        )}

        {(ambiguousSet.size > 0 || unmappedRequired.length > 0) && (
          <Alert tone="warn" title="Explicit User Confirmation Required">
            Verify the suggested mappings below before importing. Financial values are never
            invented for unmapped columns.
          </Alert>
        )}

        {duplicateSources.size > 0 && (
          <Alert tone="error" title="Duplicate Source Column Mapping">
            Source column(s) {[...duplicateSources].join(", ")} are assigned more than once. Each
            required field must map to a unique source column.
          </Alert>
        )}

        <div className="pl-table-wrap pl-mapping-table-wrap">
          <table className="pl-table">
            <thead>
              <tr>
                <th scope="col">Required Schema Field</th>
                <th scope="col">Confidence</th>
                <th scope="col">Source Column</th>
              </tr>
            </thead>
            <tbody>
              {(probe.required_columns || []).map((canonCol) => {
                const val = mapping[canonCol] || "";
                const isDup = val && val !== "__AUTO__" && duplicateSources.has(val);
                const isMissing = !(canonCol === "Row ID" && val === "__AUTO__") && !val;
                return (
                  <tr key={canonCol}>
                    <td>
                      <strong>{canonCol}</strong>
                    </td>
                    <td>
                      {confidenceBadge(
                        probe.confidence?.[canonCol] ?? 0,
                        ambiguousSet.has(canonCol),
                        val
                      )}
                    </td>
                    <td>
                      <select
                        className="pl-select"
                        aria-label={`Source column for ${canonCol}`}
                        value={val}
                        disabled={ingesting || probingSheet}
                        style={
                          isDup || isMissing
                            ? { borderColor: "var(--loss-negative)" }
                            : undefined
                        }
                        onChange={(e) =>
                          setMapping((prev) => ({ ...prev, [canonCol]: e.target.value }))
                        }
                      >
                        {canonCol === "Row ID" ? (
                          <option value="__AUTO__">(Auto-generate 1..N)</option>
                        ) : (
                          <option value="">-- Select source column --</option>
                        )}
                        {(probe.source_columns || []).map((src) => (
                          <option key={src} value={src}>
                            {src}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {probe.sample_rows && probe.sample_rows.length > 0 && (
          <div>
            <div className="pl-label" style={{ marginBottom: 6 }}>
              PII-Redacted Sample Preview (First {Math.min(5, probe.sample_rows.length)} Rows)
            </div>
            <div className="pl-table-wrap" style={{ maxHeight: 170 }}>
              <table className="pl-table">
                <thead>
                  <tr>
                    {(probe.source_columns || []).map((src) => (
                      <th key={src} scope="col">
                        {src}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {probe.sample_rows.slice(0, 5).map((row, idx) => (
                    <tr key={idx}>
                      {(probe.source_columns || []).map((src) => (
                        <td key={src} className="pl-small">
                          {row[src] ?? ""}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
