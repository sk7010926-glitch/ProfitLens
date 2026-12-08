import { evaluatePassphrasePolicy } from "../../utils/passwordPolicy.js";

export default function PasswordPolicyChecklist({
  password,
  email = "",
  fullName = "",
  currentPassword = null,
}) {
  const { checks } = evaluatePassphrasePolicy(password, {
    email,
    fullName,
    currentPassword,
  });

  return (
    <ul className="pl-policy-list" aria-label="Passphrase requirements">
      {checks.map((item) => (
        <li
          key={item.id}
          className={`pl-policy-item ${item.met ? "met" : "unmet"}`}
        >
          <span aria-hidden="true">{item.met ? "[OK]" : "[ ]"}</span>
          <span>{item.label}</span>
        </li>
      ))}
    </ul>
  );
}
