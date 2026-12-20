import React, { useState } from "react";

export default function AuthModal({ auth, onClose, onDemoSignIn, onSignOut, onToggleConsent }) {
  const [name, setName] = useState(auth?.name || "Verma Family (Demo)");
  const [email, setEmail] = useState(auth?.email || "demo.family@arogyanav.local");

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Account & Google Auth">
      <div className="modal-card">
        <div className="card-header">
          <div>
            <h2>Google Sign-In &amp; Family Profile</h2>
            <p className="muted">
              Sign in to manage family members, health cards, plans, and encrypted records.
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="alert alert-info">
          <strong>Google OAuth Status:</strong> Backend Google ID token verification is implemented (<code>/api/family/*</code>), and stays in <strong>Demo Profile Mode</strong> while <code>GOOGLE_CLIENT_ID</code> is unset in <code>backend/.env</code>. Profiles persist locally in your browser.
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            onDemoSignIn({ name: name.trim() || "Demo Family", email: email.trim() || "demo@arogyanav.local" });
            onClose();
          }}
        >
          <div className="form-grid-2">
            <label className="field span-all" htmlFor="auth-name">
              Family Account Name
              <input
                id="auth-name"
                name="auth_name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label className="field span-all" htmlFor="auth-email">
              Email (Demo)
              <input
                id="auth-email"
                name="auth_email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label className="check-row span-all" htmlFor="auth-consent">
              <input
                id="auth-consent"
                name="privacy_consent"
                type="checkbox"
                checked={Boolean(auth?.privacyConsent)}
                onChange={(e) => onToggleConsent(e.target.checked)}
              />
              <span>Explicit consent for local demo health profile storage</span>
            </label>
          </div>

          <div className="actions">
            <button type="submit" className="btn btn-primary">
              Continue with Demo Profile
            </button>
            {auth?.signedIn && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  onSignOut();
                  onClose();
                }}
              >
                Sign Out
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
