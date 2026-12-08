export function sanitizeReturnTo(rawPath, fallback = "/dataset") {
  if (!rawPath || typeof rawPath !== "string") {
    return fallback;
  }
  const trimmed = rawPath.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
    return fallback;
  }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) {
    return fallback;
  }
  // Never redirect straight back to auth routes after login
  const authPaths = new Set([
    "/login",
    "/register",
    "/verify-email",
    "/forgot-password",
    "/reset-password",
  ]);
  const basePath = trimmed.split("?")[0].split("#")[0];
  if (authPaths.has(basePath)) {
    return fallback;
  }
  return trimmed;
}
