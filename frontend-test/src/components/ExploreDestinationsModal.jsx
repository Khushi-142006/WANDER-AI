import React, { useEffect, useRef } from "react";

export default function ExploreDestinationsModal({
  isOpen,
  destination,
  setDestination,
  loading,
  error,
  onSubmit,
  onClose,
}) {
  const inputRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const timer = setTimeout(() => {
      if (inputRef.current) inputRef.current.focus();
    }, 50);

    function handleKeyDown(e) {
      if (e.key === "Escape" && !loading) {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      clearTimeout(timer);
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, loading, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="wander-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !loading) onClose();
      }}
    >
      <div
        className="wander-modal-card explore-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="explore-modal-title"
      >
        <button
          type="button"
          className="wander-modal-close"
          onClick={onClose}
          disabled={loading}
          aria-label="Close Explore Destinations modal"
        >
          ×
        </button>

        <div className="wander-modal-header">
          <span className="wander-modal-eyebrow">Quick Destination Discovery</span>
          <h2 id="explore-modal-title">Where would you like to explore?</h2>
          <p>
            Enter a destination and discover interesting places worth visiting.
          </p>
        </div>

        <form className="wander-modal-form" onSubmit={onSubmit} noValidate>
          <div className="wander-field">
            <label htmlFor="exploreDestinationInput">Destination name</label>
            <input
              ref={inputRef}
              id="exploreDestinationInput"
              name="destination"
              type="text"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              placeholder="Belagavi, Mysuru, Goa, Bengaluru..."
              autoComplete="off"
              disabled={loading}
            />
          </div>

          {error && (
            <div className="wander-modal-error" role="alert">
              {error}
            </div>
          )}

          <div className="wander-modal-actions">
            <button
              type="submit"
              className="wander-btn-gold full-width"
              disabled={loading}
            >
              {loading ? "Discovering Places..." : "Discover Places"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
