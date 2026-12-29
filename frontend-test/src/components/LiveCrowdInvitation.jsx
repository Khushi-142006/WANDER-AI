import React, { useState } from "react";

export default function LiveCrowdInvitation({
  isOpen,
  onEnableSharing,
  onNotNow,
}) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  if (!isOpen) return null;

  async function handleEnable() {
    setError("");
    setSubmitting(true);
    try {
      await onEnableSharing();
    } catch (err) {
      setError(err.message || "Unable to update live crowd preference.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDecline() {
    setError("");
    setSubmitting(true);
    try {
      await onNotNow();
    } catch (err) {
      setError(err.message || "Unable to save preference.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="crowd-invite-banner" role="dialog" aria-labelledby="crowd-invite-title">
      <div className="crowd-invite-card">
        <div className="crowd-invite-header">
          <span className="wander-modal-eyebrow">Optional Live Crowd Estimation</span>
          <h3 id="crowd-invite-title">Help improve live crowd estimation</h3>
          <p>
            Allow WANDER-AI to temporarily use your location while you are actively
            using the website to estimate participating-device density at
            destinations.
          </p>
        </div>

        <p className="crowd-invite-note">
          Separate from travel planning routes: only aggregated participating-device
          counts from consenting WANDER-AI users are shown (never individual
          identities or total visitor claims). You can stop sharing anytime.
        </p>

        {error && (
          <div className="wander-modal-error" role="alert">
            {error}
          </div>
        )}

        <div className="crowd-invite-actions">
          <button
            type="button"
            className="wander-btn-midnight"
            onClick={handleEnable}
            disabled={submitting}
          >
            {submitting ? "Starting..." : "Enable Live Crowd Sharing"}
          </button>
          <button
            type="button"
            className="btn-outline-subtle"
            onClick={handleDecline}
            disabled={submitting}
          >
            Not Now
          </button>
        </div>
      </div>
    </div>
  );
}
