export default function DataTable({
  columns,
  rows,
  rowKey,
  emptyMessage = "No matching records.",
  caption,
  sortBy = null,
  sortDir = "asc",
  onSort = null,
}) {
  return (
    <div className="pl-table-wrap" tabIndex={0}>
      <table className="pl-table">
        {caption && <caption className="pl-small pl-muted" style={{ padding: "8px 12px", textAlign: "left" }}>{caption}</caption>}
        <thead>
          <tr>
            {columns.map((col) => {
              const isSortable = Boolean(col.sortable && onSort);
              const isActive = isSortable && sortBy === col.key;
              const ariaSort = isSortable
                ? isActive
                  ? sortDir === "desc"
                    ? "descending"
                    : "ascending"
                  : "none"
                : undefined;

              return (
                <th
                  key={col.key}
                  scope="col"
                  className={col.className || undefined}
                  aria-sort={ariaSort}
                >
                  {isSortable ? (
                    <button
                      type="button"
                      className={`pl-sort-btn ${isActive ? "active" : ""}`}
                      onClick={() => onSort(col.key)}
                    >
                      <span>{col.label}</span>
                      <span aria-hidden="true" className="pl-sort-icon">
                        {isActive ? (sortDir === "desc" ? "↓" : "↑") : "↕"}
                      </span>
                    </button>
                  ) : (
                    col.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="pl-muted" style={{ textAlign: "center", padding: 20 }}>
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row, index) => (
              <tr key={rowKey ? rowKey(row, index) : index}>
                {columns.map((col) => (
                  <td key={col.key} className={col.className || undefined}>
                    {col.render ? col.render(row) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
