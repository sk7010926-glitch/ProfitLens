import Button from "./Button.jsx";

export default function PaginationControls({
  page,
  totalPages,
  totalItems,
  pageSize,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [25, 50, 100],
  disabled = false,
}) {
  const safeTotalPages = Math.max(totalPages || 0, 1);
  const start = totalItems === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = totalItems === 0 ? 0 : Math.min(page * pageSize, totalItems);

  return (
    <div className="pl-pagination" aria-label="Pagination controls">
      <span className="tabular-nums">
        Showing <strong>{start}</strong>–<strong>{end}</strong> of{" "}
        <strong>{totalItems.toLocaleString()}</strong>
      </span>

      <div className="pl-row-wrap">
        {onPageSizeChange && (
          <label className="pl-row-wrap" style={{ gap: 6 }}>
            <span>Per page:</span>
            <select
              className="pl-select"
              style={{ width: "auto", padding: "5px 8px", fontSize: 12 }}
              value={pageSize}
              disabled={disabled}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              aria-label="Rows per page"
            >
              {pageSizeOptions.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </label>
        )}

        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </Button>

        <span className="tabular-nums">
          Page <strong>{totalItems === 0 ? 0 : page}</strong> of{" "}
          <strong>{totalItems === 0 ? 0 : safeTotalPages}</strong>
        </span>

        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || totalItems === 0 || page >= safeTotalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </Button>
      </div>
    </div>
  );
}
