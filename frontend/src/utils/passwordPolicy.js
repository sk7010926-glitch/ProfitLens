/**
 * Client-side passphrase feedback aligned with backend auth_service.validate_password (15-128 chars).
 * Server-side offline common/compromised blocklist checks remain authoritative on submission.
 */
export function evaluatePassphrasePolicy(
  password,
  { email = "", fullName = "", currentPassword = null } = {}
) {
  const value = password || "";
  const lowered = value.toLowerCase();
  const normalizedEmail = (email || "").trim().toLowerCase();
  const localPart = normalizedEmail.includes("@") ? normalizedEmail.split("@", 1)[0] : "";

  const nameTokens = (fullName || "")
    .trim()
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((tok) => tok.length >= 4);

  const lengthOk = value.length >= 15 && value.length <= 128;
  const nonBlankOk = value.trim().length > 0;
  const notSingleCharOk = value.length === 0 ? false : new Set(value).size > 1;
  const noBrandOk = !lowered.includes("profitlens");
  const noEmailOk =
    !normalizedEmail ||
    (!lowered.includes(normalizedEmail) && !(localPart.length >= 4 && lowered.includes(localPart)));
  const noNameOk = !nameTokens.some((tok) => lowered.includes(tok));
  const differsCurrentOk = currentPassword === null ? true : value !== currentPassword;

  const checks = [
    { id: "length", label: "Between 15 and 128 characters (spaces & passphrases welcome)", met: lengthOk },
    { id: "nonBlank", label: "Not blank or a single repeated character", met: nonBlankOk && notSingleCharOk },
    {
      id: "context",
      label: "Does not include 'profitlens', your email, or parts of your name",
      met: noBrandOk && noEmailOk && noNameOk,
    },
  ];

  if (currentPassword !== null) {
    checks.push({
      id: "differs",
      label: "Differs from your current password",
      met: differsCurrentOk,
    });
  }

  return {
    checks,
    isValid: checks.every((item) => item.met),
  };
}
