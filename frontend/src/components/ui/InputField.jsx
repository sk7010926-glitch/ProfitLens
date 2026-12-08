import { useId } from "react";

export default function InputField({
  label,
  id,
  error,
  hint,
  className = "",
  type = "text",
  ...rest
}) {
  const autoId = useId();
  const fieldId = id || autoId;
  const hintId = hint ? `${fieldId}-hint` : undefined;
  const errorId = error ? `${fieldId}-err` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={`pl-field ${className}`.trim()}>
      {label && (
        <label className="pl-label" htmlFor={fieldId}>
          {label}
        </label>
      )}
      <input
        id={fieldId}
        type={type}
        className="pl-input"
        aria-invalid={error ? "true" : undefined}
        aria-describedby={describedBy}
        {...rest}
      />
      {hint && (
        <p id={hintId} className="pl-field-hint">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="pl-field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
