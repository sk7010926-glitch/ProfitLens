import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export default function App() {
  const [health, setHealth] = useState({ status: "checking", detail: "" });

  useEffect(() => {
    const controller = new AbortController();

    fetch(`${API_BASE}/health`, {
      credentials: "include",
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return res.json();
      })
      .then((data) => {
        setHealth({ status: "ok", detail: `${data.service} (${data.version})` });
      })
      .catch((err) => {
        if (err.name !== "AbortError") {
          setHealth({ status: "offline", detail: err.message });
        }
      });

    return () => controller.abort();
  }, []);

  return (
    <main className="phase1-shell">
      <section className="phase1-card">
        <h1>ProfitLens</h1>
        <p className="subtitle">Retail Profit &amp; Loss Analytics — Phase 1 Environment Ready</p>
        <div className="status-row" role="status" aria-live="polite">
          <span>Backend API Status:</span>
          <strong>{health.status}</strong>
          {health.detail && <code>{health.detail}</code>}
        </div>
      </section>
    </main>
  );
}
