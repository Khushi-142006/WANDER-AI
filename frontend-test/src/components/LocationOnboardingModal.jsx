import React, { useEffect, useState } from "react";

export default function LocationOnboardingModal({
  isOpen,
  standalone = false,
  initialOrigin = "",
  gpsLoading = false,
  gpsError = "",
  onUseBrowserGps,
  onSaveManualOrigin,
}) {
  const [showManualForm, setShowManualForm] = useState(Boolean(gpsError));
  const [manualText, setManualText] = useState(initialOrigin || "");
  const [localError, setLocalError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) return undefined;
    setManualText(initialOrigin || "");
    setLocalError("");
    if (gpsError) {
      setShowManualForm(true);
    }
    const prevOverflow = document.body.style.overflow;
    if (!standalone) {
      document.body.style.overflow = "hidden";
    }
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [isOpen, standalone, initialOrigin, gpsError]);

  if (!isOpen) return null;

  async function handleManualSubmit(e) {
    e.preventDefault();
    const cleaned = manualText.trim();
    if (cleaned.length < 2) {
      setLocalError(
        "Please enter a starting city or locality (at least 2 characters)."
      );
      return;
    }
    setLocalError("");
    setSaving(true);
    try {
      await onSaveManualOrigin(cleaned);
    } catch (err) {
      setLocalError(err.message || "Unable to save starting location.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className={
        standalone ? "auth-gateway-screen" : "wander-modal-backdrop"
      }
      role="presentation"
    >
      <div
        className={`wander-modal-card onboarding-modal-card ${
          standalone ? "is-standalone-gate" : ""
        }`}
        role="dialog"
        aria-modal={!standalone}
        aria-labelledby="onboarding-title"
      >
        <div className="wander-modal-header">
          <span className="wander-modal-eyebrow">Location Permission</span>
          <h2 id="onboarding-title">Enable Location Access</h2>
          <p>
            Allow WANDER-AI to access your current location to provide nearby
            destinations, accurate road directions, estimated arrival times,
            personalized recommendations and location-based features throughout
            the website.
          </p>
        </div>

        <div className="wander-modal-form">
          <div className="onboarding-choice-pair">
            <button
              type="button"
              className="wander-btn-midnight full-width"
              onClick={onUseBrowserGps}
              disabled={gpsLoading || saving}
            >
              {gpsLoading ? "Requesting Location..." : "Allow Location Access"}
            </button>

            <button
              type="button"
              className="btn-outline-subtle full-width"
              onClick={() => setShowManualForm(true)}
              disabled={gpsLoading || saving}
            >
              Enter Location Manually
            </button>
          </div>

          {gpsError && (
            <div className="wander-modal-error" role="alert">
              {gpsError}
            </div>
          )}

          {showManualForm && (
            <form
              className="onboarding-manual-form"
              onSubmit={handleManualSubmit}
              noValidate
            >
              <div className="wander-field">
                <label htmlFor="onboardingLocalityInput">
                  Starting city or locality
                </label>
                <input
                  id="onboardingLocalityInput"
                  type="text"
                  value={manualText}
                  onChange={(e) => setManualText(e.target.value)}
                  placeholder="e.g. Tilakwadi, Belagavi · Panaji, Goa · Koramangala, Bengaluru"
                  disabled={saving || gpsLoading}
                  autoFocus
                />
              </div>

              {localError && (
                <div className="wander-modal-error" role="alert">
                  {localError}
                </div>
              )}

              <button
                type="submit"
                className="wander-btn-midnight full-width"
                disabled={saving || gpsLoading}
              >
                {saving ? "Saving Location..." : "Continue to WANDER-AI"}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
