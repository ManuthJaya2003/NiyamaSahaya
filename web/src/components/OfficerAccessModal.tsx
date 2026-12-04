import { useState } from "react";
import type { Messages } from "../i18n";

interface Props {
  text: Messages;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Simple role-gate: asks for a PIN before showing the officer desk. */
export default function OfficerAccessModal({ text, onConfirm, onCancel }: Props) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const OFFICER_PIN = "1234"; // demo PIN — replace with server auth in production

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (pin === OFFICER_PIN) {
      onConfirm();
    } else {
      setError(text.pinIncorrect);
      setPin("");
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="officer-modal-title">
      <div className="modal-box">
        <div className="modal-icon">
          <svg width="36" height="36" viewBox="0 0 36 36" fill="none" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#e8f4f1" />
            <path
              d="M18 10a5 5 0 0 1 5 5v2h1a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h1v-2a5 5 0 0 1 5-5zm0 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm0-7a2 2 0 0 0-2 2v2h4v-2a2 2 0 0 0-2-2z"
              fill="#087e70"
            />
          </svg>
        </div>
        <h2 id="officer-modal-title" className="modal-title">{text.officerAccess}</h2>
        <p className="modal-lead">{text.officerAccessHint}</p>
        <form onSubmit={handleSubmit} className="modal-form">
          <label className="field">
            <span>{text.officerPin}</span>
            <input
              type="password"
              inputMode="numeric"
              maxLength={8}
              autoFocus
              autoComplete="current-password"
              value={pin}
              onChange={(e) => { setPin(e.target.value); setError(""); }}
              aria-describedby={error ? "pin-error" : undefined}
            />
          </label>
          {error && <p id="pin-error" className="error-message" role="alert">{error}</p>}
          <div className="modal-actions">
            <button type="button" className="secondary-button" onClick={onCancel}>
              {text.back}
            </button>
            <button type="submit" className="primary-button modal-confirm-button" disabled={pin.length === 0}>
              {text.unlock}
            </button>
          </div>
        </form>
        <p className="modal-demo-note">{text.officerPinDemo}</p>
      </div>
    </div>
  );
}
