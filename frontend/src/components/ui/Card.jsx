export default function Card({ title, subtitle, headerRight, children, className = "" }) {
  return (
    <section className={`pl-card ${className}`.trim()}>
      {(title || subtitle || headerRight) && (
        <div className="pl-card-header">
          <div>
            {title && <h2 className="pl-card-title">{title}</h2>}
            {subtitle && <p className="pl-card-subtitle">{subtitle}</p>}
          </div>
          {headerRight && <div>{headerRight}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
