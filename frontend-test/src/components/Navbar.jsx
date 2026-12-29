import React, { useState } from "react";
import { useGlobalLocation } from "../context/LocationContext";

export default function Navbar({
  activeView,
  scrollProgress = 0,
  onNavigate,
  onOpenExploreModal,
  onOpenAboutSection,
  savedCount,
  authUser = null,
  liveCrowdState = null,
  onOpenAuthModal,
  onLogout,
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const globalLoc = useGlobalLocation();

  const isHome = activeView === "home";
  const clampedP = isHome ? Math.max(0, Math.min(1, scrollProgress)) : 1;
  // Navbar background fades in smoothly during the second half of the scroll morph
  const bgAlpha = isHome ? Math.max(0, Math.min(1, (clampedP - 0.42) / 0.45)) : 1;
  const isLightBar = bgAlpha > 0.55;

  // On medium tablets, gently shift centered links slightly right as top-left wordmark arrives
  const navShiftPx = isHome ? Math.round(bgAlpha * 36) : 0;

  function go(view) {
    onNavigate(view);
    setMobileOpen(false);
  }

  function handleExploreNav() {
    setMobileOpen(false);
    if (onOpenExploreModal) {
      onOpenExploreModal();
    } else {
      go("results");
    }
  }

  function handleAboutNav() {
    setMobileOpen(false);
    if (onOpenAboutSection) {
      onOpenAboutSection();
    } else {
      go("about");
    }
  }

  return (
    <header
      className={`top-nav-wrap ${
        isHome && bgAlpha < 0.05 ? "transparent-hero" : ""
      } ${isLightBar ? "solid-bar" : "morphing-bar"}`}
      style={
        isHome
          ? {
              backgroundColor: `rgba(252, 253, 255, ${(0.95 * bgAlpha).toFixed(3)})`,
              backdropFilter: bgAlpha > 0.1 ? `blur(${(14 * bgAlpha).toFixed(1)}px)` : "none",
              borderBottom:
                bgAlpha > 0.25
                  ? `1px solid rgba(10, 22, 128, ${(0.12 * bgAlpha).toFixed(3)})`
                  : "none",
              boxShadow:
                bgAlpha > 0.5
                  ? `0 4px 20px rgba(10, 22, 128, ${(0.07 * bgAlpha).toFixed(3)})`
                  : "none",
            }
          : undefined
      }
    >
      <div className={`top-nav ${isHome ? "home-centered-nav" : ""}`}>
        {/* On non-home views, render the settled top-left wordmark immediately */}
        {!isHome ? (
          <button
            type="button"
            className="brand-btn"
            onClick={() => go("home")}
            aria-label="WANDER-AI Home"
          >
            <span className="brand-wordmark-compact">WANDER-AI</span>
          </button>
        ) : (
          <div className="brand-slot-spacer" aria-hidden="true" />
        )}

        <nav
          className="nav-links"
          aria-label="Main navigation"
          style={
            isHome && navShiftPx > 0
              ? { transform: `translate3d(${navShiftPx}px, 0, 0)` }
              : undefined
          }
        >
          <button
            type="button"
            className={`nav-link ${activeView === "home" ? "active" : ""}`}
            onClick={() => {
              go("home");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          >
            Home
          </button>
          <button
            type="button"
            className={`nav-link ${activeView === "results" ? "active" : ""}`}
            onClick={handleExploreNav}
          >
            Explore
          </button>
          <button
            type="button"
            className={`nav-link ${activeView === "about" ? "active" : ""}`}
            onClick={handleAboutNav}
          >
            About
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
        </nav>

        <div className="nav-right">
          {authUser ? (
            <div className="nav-auth-group">
              {authUser.onboarding_completed && (
                <span
                  className="nav-location-pill"
                  title={
                    globalLoc.coordinates
                      ? `Global GPS: ${globalLoc.coordinates.latitude.toFixed(4)}, ${globalLoc.coordinates.longitude.toFixed(4)}`
                      : `Global origin: ${globalLoc.originLabel}`
                  }
                >
                  {globalLoc.coordinates
                    ? "GPS Active"
                    : globalLoc.originLabel || "Manual Origin"}
                </span>
              )}
              {liveCrowdState?.sharingActive && (
                <button
                  type="button"
                  className="nav-crowd-live-pill"
                  onClick={liveCrowdState.stopSharing}
                  title="Live Crowd Sharing Active — Click to Stop Sharing"
                >
                  ● Live Sharing · Stop Sharing
                </button>
              )}
              <span className="nav-user-pill" title={authUser.email}>
                {authUser.full_name}
              </span>
              {onLogout && (
                <button
                  type="button"
                  className="nav-auth-btn subtle"
                  onClick={onLogout}
                >
                  Logout
                </button>
              )}
            </div>
          ) : (
            onOpenAuthModal && (
              <div className="nav-auth-group">
                <button
                  type="button"
                  className="nav-auth-btn subtle"
                  onClick={() => onOpenAuthModal("login")}
                >
                  Log In
                </button>
                <button
                  type="button"
                  className="nav-auth-btn primary"
                  onClick={() => onOpenAuthModal("signup")}
                >
                  Sign Up
                </button>
              </div>
            )
          )}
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
              activeView === "home" ? "active" : ""
            }`}
            onClick={() => {
              go("home");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          >
            Home
          </button>
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "results" ? "active" : ""
            }`}
            onClick={handleExploreNav}
          >
            Explore
          </button>
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "about" ? "active" : ""
            }`}
            onClick={handleAboutNav}
          >
            About
          </button>
          <button
            type="button"
            className={`mobile-nav-item ${
              activeView === "discoveries" ? "active" : ""
            }`}
            onClick={() => go("discoveries")}
          >
            My Discoveries{savedCount > 0 ? ` (${savedCount})` : ""}
          </button>
          {authUser ? (
            <>
              {liveCrowdState?.sharingActive && (
                <button
                  type="button"
                  className="mobile-nav-item"
                  onClick={() => {
                    setMobileOpen(false);
                    liveCrowdState.stopSharing();
                  }}
                >
                  ● Live Crowd Sharing Active · Stop Sharing
                </button>
              )}
              <button
                type="button"
                className="mobile-nav-item"
                onClick={() => {
                  setMobileOpen(false);
                  if (onLogout) onLogout();
                }}
              >
                Logout ({authUser.full_name})
              </button>
            </>
          ) : (
            onOpenAuthModal && (
              <>
                <button
                  type="button"
                  className="mobile-nav-item"
                  onClick={() => {
                    setMobileOpen(false);
                    onOpenAuthModal("login");
                  }}
                >
                  Log In
                </button>
                <button
                  type="button"
                  className="mobile-nav-item"
                  onClick={() => {
                    setMobileOpen(false);
                    onOpenAuthModal("signup");
                  }}
                >
                  Sign Up
                </button>
              </>
            )
          )}
        </div>
      )}
    </header>
  );
}
