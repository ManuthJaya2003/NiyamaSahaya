import { useEffect, useState } from "react";

import WorkerApp from "./citizen/WorkerApp";
import OfficerApp from "./officer/OfficerApp";
import { messages } from "./i18n";
import type { Language } from "./lib/api";

export default function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [role, setRole] = useState<"worker" | "officer">("worker");
  const [online, setOnline] = useState(navigator.onLine);
  const text = messages[language];

  useEffect(() => {
    document.documentElement.lang = language;
    const update = () => setOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  return (
    <div className="app-shell">
      <header className="app-header">
        <a className="brand" href="/" aria-label="NiyamaSahaya home">
          <span className="brand-mark">N</span>
          <span><strong>NiyamaSahaya</strong><small>Labour rights support</small></span>
        </a>
        <nav className="top-controls" aria-label="Application controls">
          <div className="role-switch" aria-label="Choose view">
            <button className={role === "worker" ? "active" : ""} onClick={() => setRole("worker")}>{text.worker}</button>
            <button className={role === "officer" ? "active" : ""} onClick={() => setRole("officer")}>{text.officer}</button>
          </div>
          <label className="language-control">
            <span className="sr-only">{text.language}</span>
            <select value={language} onChange={(event) => setLanguage(event.target.value as Language)}>
              {(["en", "si", "ta"] as const).map((code) => (
                <option value={code} key={code}>{text.languageNames[code]}</option>
              ))}
            </select>
          </label>
        </nav>
      </header>
      {!online && <div className="offline-banner" role="status">{text.offline}</div>}
      <main className="page-content">
        {role === "worker"
          ? <WorkerApp key={language} language={language} text={text} />
          : <OfficerApp key={language} text={text} />}
      </main>
      <footer className="app-footer">
        <span>NiyamaSahaya · Government digital services prototype</span>
        <span>{online ? text.online : text.offline}</span>
      </footer>
    </div>
  );
}
