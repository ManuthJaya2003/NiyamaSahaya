import { useEffect, useState } from "react";

import WorkerApp from "./citizen/WorkerApp";
import OfficerApp from "./officer/OfficerApp";
import Logo from "./components/Logo";
import OfficerAccessModal from "./components/OfficerAccessModal";
import { messages } from "./i18n";
import type { Language } from "./lib/api";

type Role = "worker" | "officer";
type View = "landing" | "app";

export default function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [view, setView] = useState<View>("landing");
  const [role, setRole] = useState<Role>("worker");
  const [officerOpened, setOfficerOpened] = useState(false);
  const [showAccessModal, setShowAccessModal] = useState(false);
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

  function enterAsWorker() {
    setRole("worker");
    setView("app");
  }

  function requestOfficerAccess() {
    // Always require the PIN to enter the officer desk.
    setShowAccessModal(true);
  }

  function unlockOfficer() {
    setShowAccessModal(false);
    setOfficerOpened(true);
    setRole("officer");
    setView("app");
  }

  function exitDesk() {
    // Close and forget the officer session so re-entering requires the PIN again.
    setOfficerOpened(false);
    setRole("worker");
    setView("landing");
  }

  function switchRole(nextRole: Role) {
    if (nextRole === "officer") {
      if (role === "officer" && officerOpened) return; // already at the desk
      requestOfficerAccess();
    } else {
      setRole("worker");
    }
  }

  const showHeaderNav = view === "app";

  return (
    <div className="app-shell">
      <header className="app-header">
        <button
          type="button"
          className="brand"
          onClick={() => { if (!workerFlowActive) setView("landing"); }}
          aria-label="NiyamaSahaya home"
        >
          <Logo size={44} />
          <span><strong>NiyamaSahaya</strong><small>{text.brandSubtitle}</small></span>
        </button>
        <nav className="top-controls" aria-label="Application controls">
          {showHeaderNav ? (
            <>
              <div className="role-switch" role="group" aria-label="Choose view">
                <button
                  type="button"
                  className={role === "worker" ? "active" : ""}
                  aria-pressed={role === "worker"}
                  onClick={() => switchRole("worker")}
                >
                  {text.worker}
                </button>
                <button
                  type="button"
                  className={role === "officer" ? "active" : ""}
                  aria-pressed={role === "officer"}
                  onClick={() => switchRole("officer")}
                >
                  {text.officer}
                </button>
              </div>
              {role === "officer" ? (
                <button type="button" className="ghost-button" onClick={exitDesk}>
                  {text.signOut}
                </button>
              ) : null}
            </>
          ) : null}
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
        {view === "landing" ? (
          <section className="landing">
            <div className="landing-hero">
              <Logo size={88} className="landing-logo" />
              <span className="landing-badge">{text.landingBadge}</span>
              <h1>{text.welcomeTitle}</h1>
              <p className="lead landing-lead">{text.welcomeBody}</p>
            </div>
            <h2 className="access-heading">{text.chooseAccess}</h2>
            <div className="access-cards">
              <button type="button" className="access-card worker" onClick={enterAsWorker}>
                <span className="access-card-icon" aria-hidden="true">
                  <svg width="28" height="28" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="8" r="4" stroke="currentColor" strokeWidth="2" />
                    <path d="M4 20a8 8 0 0 1 16 0" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </span>
                <strong>{text.enterAsWorker}</strong>
                <span>{text.workerAccessDesc}</span>
                <span className="access-card-cta" aria-hidden="true">{text.continue} →</span>
              </button>
              <button type="button" className="access-card officer" onClick={requestOfficerAccess}>
                <span className="access-card-icon" aria-hidden="true">
                  <svg width="28" height="28" viewBox="0 0 24 24" fill="none">
                    <path d="M3 21h18M5 21V9l7-5 7 5v12M9 21v-6h6v6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <strong>{text.enterAsOfficer}</strong>
                <span>{text.officerAccessDesc}</span>
                <span className="access-card-cta" aria-hidden="true">{text.unlock} →</span>
              </button>
            </div>
            <p className="landing-disclaimer">{text.introNotice}</p>
          </section>
        ) : (
          <>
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
          </>
        )}
      </main>

      <footer className="app-footer">
        <span>NiyamaSahaya · {text.projectFooter}</span>
        <span>{online ? text.online : text.offline}</span>
      </footer>

      {showAccessModal && (
        <OfficerAccessModal
          text={text}
          onConfirm={unlockOfficer}
          onCancel={() => setShowAccessModal(false)}
        />
      )}
    </div>
  );
}
