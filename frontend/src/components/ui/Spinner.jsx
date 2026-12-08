export function Spinner({ label = "Loading..." }) {
  return (
    <span className="pl-row-wrap" role="status" aria-live="polite" style={{ gap: 8 }}>
      <span className="pl-spinner" aria-hidden="true" />
      <span className="pl-muted">{label}</span>
    </span>
  );
}

export function LoadingSkeleton({ rows = 3 }) {
  return (
    <div className="pl-stack-sm" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="pl-skeleton"
          style={{ width: idx === rows - 1 ? "72%" : "100%" }}
        />
      ))}
    </div>
  );
}
