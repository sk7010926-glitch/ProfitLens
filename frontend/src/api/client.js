export const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
export const MAX_UPLOAD_SIZE_MB = Number(import.meta.env.VITE_MAX_UPLOAD_SIZE_MB || 25);

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const CLIENT_CSRF_HEADER = "X-ProfitLens-Client";
const SLOW_WAKE_THRESHOLD_MS = 3000;

let unauthorizedHandler = null;
let slowStateListener = null;
let activeSlowRequests = 0;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

export function setSlowRequestListener(fn) {
  slowStateListener = fn;
}

function notifySlow(delta) {
  activeSlowRequests = Math.max(0, activeSlowRequests + delta);
  if (slowStateListener) {
    slowStateListener(activeSlowRequests > 0);
  }
}

export class ApiError extends Error {
  constructor({
    status = 0,
    code = "NETWORK_ERROR",
    message = "Unable to connect to the server.",
    details = [],
    retryAfterSeconds = null,
    errorReport = null,
    requestId = null,
  }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfterSeconds = retryAfterSeconds;
    this.errorReport = errorReport;
    this.requestId = requestId;
  }
}

function friendlyMessageForStatus(status, fallback) {
  if (fallback && typeof fallback === "string") return fallback;
  switch (status) {
    case 401:
      return "Your session has expired. Please sign in again.";
    case 403:
      return "You do not have permission to perform this action.";
    case 404:
      return "The requested resource was not found or has expired.";
    case 409:
      return "This action conflicts with your current workspace or quota limits.";
    case 413:
      return `Uploaded file exceeds the ${MAX_UPLOAD_SIZE_MB} MB limit.`;
    case 422:
      return "Validation failed. Please review the highlighted errors.";
    case 429:
      return "Too many requests. Please wait briefly before trying again.";
    case 503:
      return "The service is temporarily busy. Please retry shortly.";
    default:
      return "An unexpected error occurred while contacting the server.";
  }
}

async function parseErrorResponse(res) {
  const retryHeader = res.headers?.get?.("Retry-After");
  const retryAfterSeconds = retryHeader ? Number.parseInt(retryHeader, 10) || null : null;

  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }

  return new ApiError({
    status: res.status,
    code: body?.code || `HTTP_${res.status}`,
    message: friendlyMessageForStatus(res.status, body?.message),
    details: Array.isArray(body?.details) ? body.details : [],
    retryAfterSeconds,
    errorReport: body?.error_report || null,
    requestId: body?.request_id || res.headers?.get?.("X-Request-ID") || null,
  });
}

export async function apiRequest(
  path,
  {
    method = "GET",
    body = undefined,
    headers = {},
    signal = undefined,
    suppressAuthRedirect = false,
  } = {}
) {
  const upperMethod = method.toUpperCase();
  const reqHeaders = { ...headers };
  if (MUTATING_METHODS.has(upperMethod)) {
    reqHeaders[CLIENT_CSRF_HEADER] = "1";
  }

  let fetchBody = body;
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isFormData && typeof body !== "string") {
    reqHeaders["Content-Type"] = "application/json";
    fetchBody = JSON.stringify(body);
  }

  let markedSlow = false;
  const slowTimer = setTimeout(() => {
    markedSlow = true;
    notifySlow(1);
  }, SLOW_WAKE_THRESHOLD_MS);

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method: upperMethod,
      credentials: "include",
      headers: reqHeaders,
      body: fetchBody,
      signal,
    });

    if (!res.ok) {
      const apiErr = await parseErrorResponse(res);
      if (apiErr.status === 401 && !suppressAuthRedirect && unauthorizedHandler) {
        unauthorizedHandler(apiErr);
      }
      throw apiErr;
    }

    if (res.status === 204) return null;
    const text = await res.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  } catch (err) {
    if (err?.name === "AbortError" || err instanceof ApiError) {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message: "Network request failed. Check that the backend server is running and try again.",
    });
  } finally {
    clearTimeout(slowTimer);
    if (markedSlow) {
      notifySlow(-1);
    }
  }
}

export async function downloadApiFile(
  path,
  {
    method = "GET",
    body = undefined,
    defaultFilename = "download.csv",
    signal = undefined,
    suppressAuthRedirect = false,
  } = {}
) {
  const upperMethod = method.toUpperCase();
  const reqHeaders = {};
  if (MUTATING_METHODS.has(upperMethod)) {
    reqHeaders[CLIENT_CSRF_HEADER] = "1";
  }

  let fetchBody = body;
  if (body !== undefined && typeof body !== "string") {
    reqHeaders["Content-Type"] = "application/json";
    fetchBody = JSON.stringify(body);
  }

  let markedSlow = false;
  const slowTimer = setTimeout(() => {
    markedSlow = true;
    notifySlow(1);
  }, SLOW_WAKE_THRESHOLD_MS);

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method: upperMethod,
      credentials: "include",
      headers: reqHeaders,
      body: fetchBody,
      signal,
    });

    if (!res.ok) {
      const apiErr = await parseErrorResponse(res);
      if (apiErr.status === 401 && !suppressAuthRedirect && unauthorizedHandler) {
        unauthorizedHandler(apiErr);
      }
      throw apiErr;
    }

    const blob = await res.blob();
    const disposition = res.headers?.get?.("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match?.[1] || defaultFilename;

    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    return filename;
  } catch (err) {
    if (err?.name === "AbortError" || err instanceof ApiError) {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message: "File download failed due to a network interruption. Please try again.",
    });
  } finally {
    clearTimeout(slowTimer);
    if (markedSlow) {
      notifySlow(-1);
    }
  }
}
