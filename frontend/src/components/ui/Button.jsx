export default function Button({
  children,
  variant = "primary",
  size = "md",
  loading = false,
  disabled = false,
  type = "button",
  className = "",
  ...rest
}) {
  const variantClass = `pl-btn-${variant}`;
  const sizeClass = size === "sm" ? "pl-btn-sm" : "";
  const classes = ["pl-btn", variantClass, sizeClass, className].filter(Boolean).join(" ");

  return (
    <button
      type={type}
      className={classes}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <span className="pl-spinner" aria-hidden="true" />}
      <span>{children}</span>
    </button>
  );
}
