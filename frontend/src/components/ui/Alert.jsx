export default function Alert({
  tone = "info",
  title,
  children,
  action,
  role,
  className = "",
}) {
  const effectiveRole = role || (tone === "error" ? "alert" : "status");

  return (
    <div className={`pl-alert pl-alert-${tone} ${className}`.trim()} role={effectiveRole}>
      <div className="pl-row-between">
        <div className="pl-stack-sm">
          {title && <p className="pl-alert-title">{title}</p>}
          {children && <div>{children}</div>}
        </div>
        {action && <div>{action}</div>}
      </div>
    </div>
  );
}
