import { apiRequest } from "./client.js";

export function fetchHealth(signal) {
  return apiRequest("/health", { method: "GET", signal, suppressAuthRedirect: true });
}

export function fetchMe(signal) {
  return apiRequest("/auth/me", { method: "GET", signal, suppressAuthRedirect: true });
}

export function registerUser({ email, fullName, password }, signal) {
  return apiRequest("/auth/register", {
    method: "POST",
    body: { email, full_name: fullName, password },
    signal,
    suppressAuthRedirect: true,
  });
}

export function loginUser({ email, password }, signal) {
  return apiRequest("/auth/login", {
    method: "POST",
    body: { email, password },
    signal,
    suppressAuthRedirect: true,
  });
}

export function verifyEmail(token, signal) {
  return apiRequest("/auth/verify-email", {
    method: "POST",
    body: { token },
    signal,
    suppressAuthRedirect: true,
  });
}

export function resendVerification(email = null, signal) {
  return apiRequest("/auth/resend-verification", {
    method: "POST",
    body: email ? { email } : {},
    signal,
    suppressAuthRedirect: true,
  });
}

export function forgotPassword(email, signal) {
  return apiRequest("/auth/forgot-password", {
    method: "POST",
    body: { email },
    signal,
    suppressAuthRedirect: true,
  });
}

export function resetPassword({ token, newPassword }, signal) {
  return apiRequest("/auth/reset-password", {
    method: "POST",
    body: { token, new_password: newPassword },
    signal,
    suppressAuthRedirect: true,
  });
}

export function logoutUser(signal) {
  return apiRequest("/auth/logout", {
    method: "POST",
    signal,
    suppressAuthRedirect: true,
  });
}

export function updateProfile({ fullName }, signal) {
  return apiRequest("/auth/profile", {
    method: "PATCH",
    body: { full_name: fullName },
    signal,
  });
}

export function changePassword({ currentPassword, newPassword }, signal) {
  return apiRequest("/auth/change-password", {
    method: "POST",
    body: { current_password: currentPassword, new_password: newPassword },
    signal,
  });
}

export function deleteAccount({ currentPassword }, signal) {
  return apiRequest("/auth/account", {
    method: "DELETE",
    body: { current_password: currentPassword },
    signal,
  });
}
