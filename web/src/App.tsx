import { useEffect, useState } from "react";

import WorkerApp from "./citizen/WorkerApp";
import OfficerApp from "./officer/OfficerApp";
import { messages } from "./i18n";
import type { Language } from "./lib/api";

export default function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [role, setRole] = useState<"worker" | "officer">("worker");
  const [officerOpened, setOfficerOpened] = useState(false);
  const [workerFlowActive, setWorkerFlowActive] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const text = messages[language];

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  function selectRole(nextRole: "worker" | "officer") {
    if (nextRole === "officer") setOfficerOpened(true);
    setRole(nextRole);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <a className="brand" href="/" aria-label="NiyamaSahaya home">
          <span className="brand-mark">N</span>
          <span><strong>NiyamaSahaya</strong><small>{text.brandSubtitle}</small></span>
        </a>
        <nav className="top-controls" aria-label="Application controls">
          <div className="role-switch" role="group" aria-label="Choose view">
            <button
              type="button"
              className={role === "worker" ? "active" : ""}
              aria-pressed={role === "worker"}
              onClick={() => selectRole("worker")}
            >
              {text.worker}
            </button>
            <button
              type="button"
              className={role === "officer" ? "active" : ""}
              aria-pressed={role === "officer"}
              onClick={() => selectRole("officer")}
            >
              {text.officer}
            </button>
          </div>
          <label className="language-control">
            <span className="sr-only">{text.language}</span>
            <select
              value={language}
              disabled={workerFlowActive}
              aria-describedby={workerFlowActive ? "language-lock-note" : undefined}
              onChange={(event) => setLanguage(event.target.value as Language)}
            >
              {(["en", "si", "ta"] as const).map((code) => (
                <option value={code} key={code}>{text.languageNames[code]}</option>
              ))}
            </select>
            {workerFlowActive && (
              <small id="language-lock-note" className="language-lock-note" role="status">
                {text.languageLocked}
              </small>
            )}
          </label>
        </nav>
      </header>
      {!online && <div className="offline-banner" role="status">{text.offline}</div>}
      <main className="page-content">
        <div hidden={role !== "worker"}>
          <WorkerApp
            language={language}
            text={text}
            active={role === "worker"}
            onFlowActive={setWorkerFlowActive}
          />
        </div>
        {officerOpened && (
          <div hidden={role !== "officer"}>
            <OfficerApp text={text} />
          </div>
        )}
      </main>
      <footer className="app-footer">
        <span>NiyamaSahaya · {text.projectFooter}</span>
        <span>{online ? text.online : text.offline}</span>
      </footer>
    </div>
  );
}
