export default function Badge({ tone = "neutral", children, className = "" }) {
  return <span className={`pl-badge pl-badge-${tone} ${className}`.trim()}>{children}</span>;
}
