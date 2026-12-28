import React, { useRef } from "react";
import {
  getLocationHeroShowcase,
  getLocationStoryArchive,
  VISUAL_INTEREST_OPTIONS,
} from "../constants/plannerConfig";

const VISITING_HOUR_OPTIONS = Array.from({ length: 17 }, (_, idx) => {
  const hr = idx + 6;
  const period = hr >= 12 ? "PM" : "AM";
  const labelHr = hr % 12 === 0 ? 12 : hr % 12;
  return { value: hr, label: `${labelHr}:00 ${period}` };
});

function CategorySpecimenArtwork({ id }) {
  if (id === "food") {
    return (
      <div className="specimen-art specimen-food" aria-hidden="true">
        <svg viewBox="0 0 64 64" width="44" height="44" fill="none">
          <circle cx="32" cy="32" r="27" stroke="#F2BD55" strokeWidth="1.2" strokeDasharray="3 3" />
          <path d="M21 28h18v11a9 9 0 0 1-9 9h0a9 9 0 0 1-9-9V28Z" stroke="#17283F" strokeWidth="1.8" />
          <path d="M39 30h3a4 4 0 0 1 0 8h-3" stroke="#17283F" strokeWidth="1.8" />
          <path d="M26 22c0-2 2-3 2-5M31 22c0-2 2-3 2-5M36 22c0-2 2-3 2-5" stroke="#F36F52" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </div>
    );
  }
  if (id === "adventure") {
    return (
      <div className="specimen-art specimen-adventure" aria-hidden="true">
        <svg viewBox="0 0 64 64" width="44" height="44" fill="none">
          <path d="M8 46c8-14 14-24 22-24s10 14 16 14 6-18 10-22" stroke="#F36F52" strokeWidth="2" strokeLinecap="round" />
          <circle cx="32" cy="32" r="24" stroke="#315B49" strokeWidth="1.2" strokeDasharray="4 4" />
          <circle cx="30" cy="22" r="3" fill="#17283F" />
          <circle cx="46" cy="36" r="2.5" fill="#F2BD55" />
        </svg>
      </div>
    );
  }
  return (
    <div className="specimen-art specimen-unique" aria-hidden="true">
      <svg viewBox="0 0 64 64" width="44" height="44" fill="none">
        <polygon points="32,8 54,32 32,56 10,32" stroke="#17283F" strokeWidth="1.5" />
        <circle cx="32" cy="32" r="9" stroke="#F36F52" strokeWidth="1.5" />
        <circle cx="32" cy="32" r="3" fill="#F2BD55" />
      </svg>
    </div>
  );
}

export default function LandingHome({
  quickPrompt,
  setQuickPrompt,
  selectedVisualInterest,
  onSelectVisualInterest,
  onSelectFeaturedDestination,
  vLocation,
  setVLocation,
  travelDate,
  setTravelDate,
  visitingHour,
  setVisitingHour,
  useCoordinates,
  gpsLoading,
  gpsStatusMsg,
  onUseBrowserGps,
  onClearCoordinates,
  vLoading,
  onExploreNow,
  onExploreEverything,
  onToggleCustomize,
  showCustomize,
}) {
  const showcase = getLocationHeroShowcase(vLocation);
  const leadFeatured = showcase.lead;
  const archFeatured = showcase.arch;
  const medallionFeatured = showcase.medallion;

  const storyArchive = getLocationStoryArchive(vLocation);
  const storyLead = storyArchive.stories[0];
  const storyMiddle = storyArchive.stories[1];
  const storyAccent = storyArchive.stories[2];

  const locationInputRef = useRef(null);

  function handleChangeLocationClick() {
    if (useCoordinates && onClearCoordinates) {
      onClearCoordinates();
    }
    if (locationInputRef.current) {
      locationInputRef.current.focus();
      locationInputRef.current.select();
    }
  }

  return (
    <div className="atlas-landing-wrap">
      {/* ACT I: Dramatic Asymmetric Living Atlas Hero */}
      <section className="atlas-hero" aria-label="Discover Belagavi">
        {/* Decorative Topographic Contour Layer */}
        <svg
          className="atlas-contour-bg"
          viewBox="0 0 1200 720"
          fill="none"
          aria-hidden="true"
        >
          <path
            className="contour-line"
            d="M-60 540 C160 440, 290 610, 520 490 C760 365, 860 150, 1260 220"
            stroke="#315B49"
            strokeWidth="1.2"
          />
          <path
            className="contour-line"
            d="M-40 600 C210 490, 350 670, 590 540 C830 410, 930 220, 1260 290"
            stroke="#17283F"
            strokeWidth="1"
          />
          <path
            className="contour-line dashed"
            d="M120 80 C340 180, 480 60, 720 190 C940 310, 1020 520, 1240 470"
            stroke="#F36F52"
            strokeWidth="1.2"
            strokeDasharray="6 8"
          />
          <circle
            cx="940"
            cy="310"
            r="230"
            stroke="#315B49"
            strokeWidth="0.9"
            strokeDasharray="3 7"
          />
          <circle cx="940" cy="310" r="165" stroke="#17283F" strokeWidth="0.8" />
        </svg>

        {/* Left Editorial Column */}
        <div className="atlas-hero-left">
          <div className="atlas-masthead-meta">
            <span className="atlas-issue-tag">
              WANDER · THE LIVING ATLAS
            </span>
            <span className="atlas-coord-stamp">BELAGAVI · KARNATAKA · ALL INDIA</span>
          </div>

          <h1 className="atlas-hero-title">
            The world
            <br />
            is <em>closer</em> than
            <br />
            you think.
          </h1>

          <p className="atlas-hero-lead">
            Real-time Karnataka &amp; All-India discovery shaped around your starting spot,
            open hours, budget, road distance, and crowd estimates.
          </p>

          {/* Compact Art-Directed Mobile Feature Strip (shown on <=960px above fold) */}
          <div className="atlas-mobile-visual-strip" aria-hidden="true">
            {leadFeatured && (
              <button
                type="button"
                className="mobile-arch-thumb"
                onClick={() =>
                  onSelectFeaturedDestination &&
                  onSelectFeaturedDestination(leadFeatured)
                }
                disabled={vLoading}
                tabIndex={-1}
              >
                <img src={leadFeatured.image} alt={leadFeatured.alt} />
                <span>{leadFeatured.title}</span>
              </button>
            )}
            {archFeatured && (
              <button
                type="button"
                className="mobile-circle-thumb"
                onClick={() =>
                  onSelectFeaturedDestination &&
                  onSelectFeaturedDestination(archFeatured)
                }
                disabled={vLoading}
                tabIndex={-1}
              >
                <img src={archFeatured.image} alt={archFeatured.alt} />
                <span>{archFeatured.title}</span>
              </button>
            )}
          </div>

          {/* Location & GPS Status Control Ribbon */}
          <div className="atlas-location-block">
            <div className="atlas-location-ribbon" aria-label="Starting location status">
              <span
                className={`atlas-status-chip ${
                  gpsLoading ? "loading" : useCoordinates ? "gps" : "inactive"
                }`}
                aria-busy={gpsLoading}
              >
                <span className="atlas-pulse-dot" aria-hidden="true" />
                {gpsLoading
                  ? "Detecting GPS..."
                  : useCoordinates
                  ? `GPS Active · ${vLocation || "Belagavi"}`
                  : `GPS Inactive · ${vLocation || "Belagavi"}`}
              </span>

              <button
                type="button"
                className="atlas-ghost-action"
                onClick={handleChangeLocationClick}
              >
                Change location
              </button>

              <button
                type="button"
                className={`atlas-gps-action ${useCoordinates ? "active" : ""}`}
                onClick={useCoordinates ? onClearCoordinates : onUseBrowserGps}
                disabled={gpsLoading}
                title={
                  useCoordinates
                    ? "Clear GPS coordinates and use manual locality"
                    : "Detect Browser GPS for road estimates"
                }
              >
                {gpsLoading
                  ? "Locating..."
                  : useCoordinates
                  ? "Clear GPS ×"
                  : "Use Browser GPS"}
              </button>

              {gpsStatusMsg && (
                <span className="gps-feedback">{gpsStatusMsg}</span>
              )}
            </div>

            {!useCoordinates &&
              (vLocation.trim().toLowerCase() === "belagavi" ||
                !vLocation.trim()) && (
                <p className="atlas-location-hint">
                  Add a locality or use GPS for road route estimates.
                </p>
              )}
          </div>

          {/* Swiss-Grid Editorial Query Console */}
          <form className="atlas-query-console" onSubmit={onExploreNow}>
            <div className="console-cell origin">
              <label htmlFor="heroLocationInput" className="console-label">
                01 · Starting from
              </label>
              <input
                ref={locationInputRef}
                id="heroLocationInput"
                type="text"
                value={vLocation}
                onChange={(e) => setVLocation(e.target.value)}
                placeholder="Belagavi, Karnataka, Hampi, Jaipur..."
              />
            </div>

            <div className="console-cell mood">
              <label htmlFor="quickPromptInput" className="console-label">
                02 · What are you in the mood for?
              </label>
              <input
                id="quickPromptInput"
                type="text"
                value={quickPrompt}
                onChange={(e) => setQuickPrompt(e.target.value)}
                placeholder="Waterfalls, cafés, forts..."
              />
            </div>

            <div className="console-cell date-cell">
              <label htmlFor="heroDateInput" className="console-label">
                03 · Travel Date
              </label>
              <input
                id="heroDateInput"
                type="date"
                value={travelDate || ""}
                onChange={(e) => setTravelDate && setTravelDate(e.target.value)}
              />
            </div>

            <div className="console-cell time-cell">
              <label htmlFor="heroHourSelect" className="console-label">
                04 · Visiting Time
              </label>
              <select
                id="heroHourSelect"
                value={visitingHour ?? 11}
                onChange={(e) => setVisitingHour && setVisitingHour(Number(e.target.value))}
              >
                {VISITING_HOUR_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="console-cell cta">
              <button
                type="submit"
                className="atlas-explore-cta"
                disabled={vLoading}
              >
                <span>{vLoading ? "Mapping..." : "Explore Now"}</span>
                <svg
                  className="cta-arrow-icon"
                  viewBox="0 0 20 20"
                  width="17"
                  height="17"
                  fill="none"
                  aria-hidden="true"
                >
                  <circle cx="5" cy="10" r="2.2" fill="#F2BD55" />
                  <path
                    d="M8.5 10h8m0 0-3.2-3.2M16.5 10l-3.2 3.2"
                    stroke="currentColor"
                    strokeWidth="1.75"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
            </div>
          </form>

          <div className="atlas-hero-utility">
            <button
              type="button"
              className="atlas-utility-link"
              onClick={onExploreEverything}
              disabled={vLoading}
            >
              Explore all destinations →
            </button>
            <span className="utility-sep" aria-hidden="true">/</span>
            <button
              type="button"
              className={`atlas-utility-customize ${showCustomize ? "active" : ""}`}
              onClick={onToggleCustomize}
              aria-expanded={showCustomize}
            >
              {showCustomize ? "Close Filters" : "Customize Outing"}
            </button>
          </div>
        </div>

        {/* Right Asymmetric Organic / Arched / Circular Collage */}
        <div
          className="atlas-hero-collage"
          aria-label={`Featured landmarks for ${vLocation || "India"}`}
        >
          {/* Floating Editorial Destination Annotation */}
          <div className="collage-float-tag top" aria-hidden="true">
            <span className="float-dot" />
            <span>{showcase.floatTag}</span>
          </div>

          {/* Primary Organic Pebble Mask */}
          {leadFeatured && (
            <button
              type="button"
              className="collage-organic-main"
              onClick={() =>
                onSelectFeaturedDestination &&
                onSelectFeaturedDestination(leadFeatured)
              }
              disabled={vLoading}
              aria-label={`Explore ${leadFeatured.title}`}
            >
              <img src={leadFeatured.image} alt={leadFeatured.alt} />
              <div className="collage-scrim" aria-hidden="true" />
              <div className="collage-caption">
                <span className="collage-kicker">{leadFeatured.tag}</span>
                <strong>{leadFeatured.title}</strong>
                <span>{leadFeatured.subtitle}</span>
              </div>
            </button>
          )}

          {/* Top-Right Circular Medallion with Animated Compass Ring */}
          {medallionFeatured && (
            <button
              type="button"
              className="collage-medallion"
              onClick={() =>
                onSelectFeaturedDestination &&
                onSelectFeaturedDestination(medallionFeatured)
              }
              disabled={vLoading}
              aria-label={`Explore ${medallionFeatured.title}`}
            >
              <svg
                className="compass-ring-svg"
                viewBox="0 0 180 180"
                aria-hidden="true"
              >
                <circle
                  cx="90"
                  cy="90"
                  r="86"
                  fill="none"
                  stroke="#F2BD55"
                  strokeWidth="1.5"
                  strokeDasharray="4 6"
                />
              </svg>
              <div className="medallion-photo">
                <img src={medallionFeatured.image} alt={medallionFeatured.alt} />
              </div>
              <span className="medallion-pill">{medallionFeatured.title}</span>
            </button>
          )}

          {/* Bottom-Left Arched Architectural Portal */}
          {archFeatured && (
            <button
              type="button"
              className="collage-arch-portal"
              onClick={() =>
                onSelectFeaturedDestination &&
                onSelectFeaturedDestination(archFeatured)
              }
              disabled={vLoading}
              aria-label={`Explore ${archFeatured.title}`}
            >
              <img src={archFeatured.image} alt={archFeatured.alt} />
              <div className="collage-scrim" aria-hidden="true" />
              <div className="arch-caption">
                <strong>{archFeatured.title}</strong>
                <span>{archFeatured.subtitle}</span>
              </div>
            </button>
          )}

          {/* Editorial Stamp Annotation */}
          <div className="collage-stamp-badge" aria-hidden="true">
            <span className="stamp-title">{showcase.stampTitle}</span>
            <span className="stamp-sub">{showcase.stampSub}</span>
          </div>
        </div>
      </section>

      {/* Editorial Category Specimen Strip */}
      <section className="atlas-categories" aria-label="Explore by category">
        <div className="atlas-section-rule">
          <span className="rule-kicker">CURATED TERRAINS · PICK ONE</span>
          <span className="rule-line" aria-hidden="true" />
          <span className="rule-index">01 — 05</span>
        </div>

        <div className="atlas-category-grid">
          {VISUAL_INTEREST_OPTIONS.map((opt, idx) => {
            const isSelected = selectedVisualInterest === opt.id;
            const displayLabel =
              opt.id === "heritage" ? "History" : opt.label;
            const indexNum = String(idx + 1).padStart(2, "0");

            return (
              <button
                key={opt.id}
                type="button"
                className={`specimen-card shape-${opt.id} ${
                  isSelected ? "selected" : ""
                }`}
                aria-pressed={isSelected}
                onClick={() => onSelectVisualInterest(opt)}
              >
                <div className="specimen-top">
                  <span className="specimen-num">{indexNum}</span>
                  <span className="specimen-dot" aria-hidden="true" />
                </div>

                <div className="specimen-visual">
                  {opt.image ? (
                    <div className={`specimen-photo crop-${opt.id}`}>
                      <img src={opt.image} alt="" />
                    </div>
                  ) : (
                    <CategorySpecimenArtwork id={opt.id} />
                  )}
                </div>

                <div className="specimen-copy">
                  <strong>{displayLabel}</strong>
                  <span>{opt.subtitle}</span>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* ACT II: Editorial Storytelling Section */}
      <section
        className="atlas-story-section"
        aria-labelledby="story-section-title"
      >
        <div className="story-header">
          <div>
            <span className="rule-kicker">{storyArchive.archiveKicker}</span>
            <h2 id="story-section-title" className="story-title">
              Every place has a story. <em>Find yours.</em>
            </h2>
          </div>
          <p className="story-aside">{storyArchive.archiveAside}</p>
        </div>

        <div className="story-spread-grid">
          {/* Column 1: Tall Arched Feature */}
          {storyLead && (
            <button
              type="button"
              className="story-card story-lead-arch"
              onClick={() =>
                onSelectFeaturedDestination &&
                onSelectFeaturedDestination(storyLead)
              }
              disabled={vLoading}
            >
              <div className="story-img-wrap arch">
                <img src={storyLead.image} alt={storyLead.alt} />
              </div>
              <div className="story-card-body">
                <span className="story-kicker">{storyLead.kicker}</span>
                <h3>{storyLead.title}</h3>
                <p>{storyLead.summary}</p>
                <span className="story-link">Explore story →</span>
              </div>
            </button>
          )}

          {/* Column 2: Asymmetric Stacked Spread */}
          <div className="story-right-stack">
            {storyMiddle && (
              <button
                type="button"
                className="story-card story-wide-offset"
                onClick={() =>
                  onSelectFeaturedDestination &&
                  onSelectFeaturedDestination(storyMiddle)
                }
                disabled={vLoading}
              >
                <div className="story-img-wrap landscape">
                  <img src={storyMiddle.image} alt={storyMiddle.alt} />
                </div>
                <div className="story-card-body">
                  <span className="story-kicker">{storyMiddle.kicker}</span>
                  <h3>{storyMiddle.title}</h3>
                  <p>{storyMiddle.summary}</p>
                  <span className="story-link">{storyArchive.middleLinkLabel}</span>
                </div>
              </button>
            )}

            <div className="story-bottom-pair">
              {storyAccent && (
                <button
                  type="button"
                  className="story-card story-circle-feature"
                  onClick={() =>
                    onSelectFeaturedDestination &&
                    onSelectFeaturedDestination(storyAccent)
                  }
                  disabled={vLoading}
                >
                  <div className="story-img-wrap circle">
                    <img src={storyAccent.image} alt={storyAccent.alt} />
                  </div>
                  <div className="story-card-body compact">
                    <span className="story-kicker">{storyAccent.kicker}</span>
                    <h3>{storyAccent.title}</h3>
                    <span className="story-link">View details →</span>
                  </div>
                </button>
              )}

              <div className="story-manifesto-card">
                <span className="manifesto-stamp">REAL-TIME ENGINE</span>
                <h3>Calculated to your clock &amp; road.</h3>
                <p>
                  No invented hours or hidden guesses — combine your locality,
                  available minutes, and budget to see realistic round-trip paths.
                </p>
                <button
                  type="button"
                  className="manifesto-btn"
                  onClick={onExploreEverything}
                  disabled={vLoading}
                >
                  Open Full Atlas →
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
