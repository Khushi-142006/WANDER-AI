import React, { useState } from "react";

export default function Navbar({
  activeView,
  onNavigate,
  currentLocationLabel,
  savedCount,
  useCoordinates = false,
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  function go(view) {
    onNavigate(view);
    setMobileOpen(false);
  }

  function handleJumpToLocation() {
    go("explore");
    setTimeout(() => {
      const el = document.getElementById("heroLocationInput");
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.focus();
      }
    }, 80);
  }

  return (
    <header className="top-nav-wrap">
      <div className="top-nav">
        <button
          type="button"
          className="brand-btn"
          onClick={() => go("explore")}
          aria-label="WANDER-AI Home"
        >
          <span className="brand-mark" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
              <circle
                cx="12"
                cy="12"
                r="9.25"
                stroke="currentColor"
                strokeWidth="1.5"
              />
              <circle
                cx="12"
                cy="12"
                r="2.2"
                fill="#F36F52"
              />
              <path
                d="M16.4 7.6L13.5 13.5L7.6 16.4L10.5 10.5L16.4 7.6Z"
                stroke="#F2BD55"
                strokeWidth="1.35"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="brand-text">
            <strong>WANDER-AI</strong>
            <span>Living Atlas · India &amp; Karnataka</span>
          </span>
        </button>

        <nav className="nav-links" aria-label="Main navigation">
          <button
            type="button"
            className={`nav-link ${activeView === "explore" ? "active" : ""}`}
            onClick={() => go("explore")}
          >
            Explore
          </button>
          <button
            type="button"
            className={`nav-link ${
              activeView === "discoveries" ? "active" : ""
            }`}
            onClick={() => go("discoveries")}
          >
            My Discoveries{savedCount > 0 ? ` (${savedCount})` : ""}
          </button>
          <button
            type="button"
            className={`nav-link ${activeView === "about" ? "active" : ""}`}
            onClick={() => go("about")}
          >
            About
          </button>
        </nav>

        <div className="nav-right">
          <button
            type="button"
            className={`loc-indicator ${useCoordinates ? "gps" : ""}`}
            onClick={handleJumpToLocation}
            title={
              useCoordinates
                ? "Using Browser GPS — click to change starting location"
                : "Click to change starting location"
            }
          >
            <span className="loc-pin-dot" aria-hidden="true" />
            <span>
              {useCoordinates
                ? `GPS · ${currentLocationLabel || "Belagavi"}`
                : currentLocationLabel || "Belagavi"}
            </span>
          </button>

          <button
            type="button"
            className="mobile-menu-btn"
            aria-expanded={mobileOpen}
            aria-label="Toggle navigation"
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? "Close" : "Menu"}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="mobile-nav-drawer">
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "explore" ? "active" : ""
            }`}
            onClick={() => go("explore")}
          >
            Explore India &amp; Karnataka
          </button>
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "discoveries" ? "active" : ""
            }`}
            onClick={() => go("discoveries")}
          >
            My Discoveries ({savedCount})
          </button>
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "about" ? "active" : ""
            }`}
            onClick={() => go("about")}
          >
            About
          </button>
        </div>
      )}
    </header>
  );
}
