import React from "react";
import {
  DISCOVERY_CATEGORIES,
  FACILITY_FIELDS,
  QUICK_DURATION_PRESETS,
  WEATHER_OPTIONS,
} from "../constants/plannerConfig";
import { formatDurationReadable } from "../utils/formatters";

export default function OutingPlannerForm({
  isBelagaviTab,
  vLocation,
  setVLocation,
  locationLooksLikeActivity,
  useCoordinates,
  setUseCoordinates,
  latitude,
  setLatitude,
  longitude,
  setLongitude,
  coordsVerified,
  setCoordsVerified,
  gpsStatusMsg,
  gpsLoading,
  onUseBrowserGps,
  onClearCoordinates,
  vAvailableTime,
  setVAvailableTime,
  shortTimeWarning,
  vBudget,
  setVBudget,
  vGroupSize,
  setVGroupSize,
  vMaxDistance,
  setVMaxDistance,
  vDepartureMode,
  setVDepartureMode,
  vCustomDeparture,
  setVCustomDeparture,
  vInterestsText,
  setVInterestsText,
  activeVenueInterests,
  interestSuggestions,
  onToggleCommaTag,
  vPreferredCategories,
  setVPreferredCategories,
  onToggleListItem,
  vSurpriseMe,
  setVSurpriseMe,
  vWeatherCondition,
  setVWeatherCondition,
  vExperiencePreference,
  setVExperiencePreference,
  vFacilityFilters,
  onSetFacilityFilter,
  vSelectedOfferingsText,
  setVSelectedOfferingsText,
  activeSelectedOfferings,
  offeringPresets,
  vIncludeUnknownPrices,
  setVIncludeUnknownPrices,
  vLoading,
  onSubmit,
}) {
  return (
    <form className="planner-panel" onSubmit={onSubmit}>
      <div className="panel-header">
        <div>
          <span className="panel-kicker">
            {isBelagaviTab
              ? "Real-World Belagavi Preview · Experimental"
              : "Sample Demo Mode · Fictional Dataset"}
          </span>
          <h2>
            {isBelagaviTab
              ? "Plan Your Belagavi Outing"
              : "Sample Context Planner"}
          </h2>
        </div>

        <label className="surprise-toggle">
          <input
            type="checkbox"
            checked={vSurpriseMe}
            onChange={(e) => setVSurpriseMe(e.target.checked)}
          />
          <span>Surprise Me (all 4 categories)</span>
        </label>
      </div>

      <div className="planner-grid">
        <div className="field span-2">
          <label htmlFor="vLocation">Starting Location (Area / City)</label>
          <div className="location-row">
            <input
              id="vLocation"
              name="location"
              type="text"
              value={vLocation}
              onChange={(e) => setVLocation(e.target.value)}
              placeholder={
                isBelagaviTab
                  ? "e.g. Tilakwadi, Belagavi or Gokak"
                  : "e.g. Sample Central Zone"
              }
            />
            <button
              type="button"
              className="btn-secondary"
              onClick={onUseBrowserGps}
              disabled={gpsLoading}
            >
              {gpsLoading ? "Locating..." : "Use My Browser GPS"}
            </button>
            {useCoordinates && (
              <button
                type="button"
                className="btn-secondary"
                onClick={onClearCoordinates}
              >
                Clear GPS
              </button>
            )}
          </div>
          <span className="helper-text">
            Enter a specific Belagavi locality (such as &ldquo;Tilakwadi,
            Belagavi&rdquo;) for automatic coordinate lookup, or use Browser GPS.
          </span>
          {gpsStatusMsg && (
            <span className="helper-text gps-note">{gpsStatusMsg}</span>
          )}
          {locationLooksLikeActivity && (
            <span className="field-hint-warn">
              &ldquo;{vLocation}&rdquo; looks like an activity or interest, not a
              starting place. Put places here and activities like
              &ldquo;waterfall&rdquo; in Interests below.
            </span>
          )}
        </div>

        <div className="field">
          <label htmlFor="vAvailableTime">Available Time (minutes)</label>
          <input
            id="vAvailableTime"
            name="available_time_minutes"
            type="number"
            min="1"
            max="1440"
            value={vAvailableTime}
            onChange={(e) => setVAvailableTime(e.target.value)}
          />
          <span className="helper-text">
            {formatDurationReadable(vAvailableTime)}
          </span>
          <div className="chip-row">
            {QUICK_DURATION_PRESETS.map((preset) => (
              <button
                key={preset.minutes}
                type="button"
                className={`chip ${
                  vAvailableTime.trim() === preset.minutes ? "selected" : ""
                }`}
                onClick={() => setVAvailableTime(preset.minutes)}
              >
                {preset.label}
              </button>
            ))}
          </div>
          {shortTimeWarning && (
            <span className="field-hint-warn">
              You entered {vAvailableTime} min — Available Time is in minutes
              (e.g. 60 = 1 hr, 180 = 3 hrs).
            </span>
          )}
        </div>

        <div className="field">
          <label htmlFor="vBudget">Budget per Person (INR)</label>
          <input
            id="vBudget"
            name="budget"
            type="number"
            min="0"
            step="any"
            value={vBudget}
            onChange={(e) => setVBudget(e.target.value)}
          />
          <span className="helper-text">
            {Number(vBudget) >= 0 && Number(vGroupSize) >= 1
              ? `Max group budget: ₹${(Number(vBudget) * Number(vGroupSize)).toFixed(2)}`
              : "Maximum spend per person in INR."}
          </span>
        </div>

        <div className="field">
          <label htmlFor="vGroupSize">Group Size (people)</label>
          <input
            id="vGroupSize"
            name="group_size"
            type="number"
            min="1"
            max="50"
            value={vGroupSize}
            onChange={(e) => setVGroupSize(e.target.value)}
          />
          <span className="helper-text">1 to 50 people.</span>
        </div>

        <div className="field">
          <label htmlFor="vMaxDistance">Max Radius (km)</label>
          <input
            id="vMaxDistance"
            name="max_distance_km"
            type="number"
            min="0.1"
            max="200"
            step="any"
            value={vMaxDistance}
            onChange={(e) => setVMaxDistance(e.target.value)}
          />
          <span className="helper-text">
            Enforced when origin coordinates resolve or GPS is active.
          </span>
        </div>

        <div className="field span-2">
          <label htmlFor="vInterests">Activities / Interests</label>
          <input
            id="vInterests"
            name="interests"
            type="text"
            value={vInterestsText}
            onChange={(e) => setVInterestsText(e.target.value)}
            placeholder={
              isBelagaviTab
                ? "e.g. waterfall, fort, coffee, gaming"
                : "e.g. board games, coffee, waterfall"
            }
          />
          <div className="chip-row">
            {interestSuggestions.map((tag) => (
              <button
                key={tag}
                type="button"
                className={`chip ${
                  activeVenueInterests.includes(tag) ? "selected" : ""
                }`}
                onClick={() =>
                  onToggleCommaTag(vInterestsText, setVInterestsText, tag, true)
                }
              >
                {tag}
              </button>
            ))}
          </div>
        </div>

        <div className="field span-2">
          <label>
            Discovery Categories{" "}
            {vSurpriseMe
              ? "(all 4 searched while Surprise Me is active)"
              : "(leave unchecked to search all 4)"}
          </label>
          <div className="checkbox-row">
            {DISCOVERY_CATEGORIES.map((category) => (
              <label key={category} className="checkbox-pill">
                <input
                  type="checkbox"
                  disabled={vSurpriseMe}
                  checked={!vSurpriseMe && vPreferredCategories.includes(category)}
                  onChange={() =>
                    onToggleListItem(setVPreferredCategories, category)
                  }
                />
                <span>{category}</span>
              </label>
            ))}
          </div>
        </div>
      </div>

      <details className="advanced-drawer" open={useCoordinates}>
        <summary className="drawer-toggle">
          Advanced Filters, Facilities, Departure Time &amp; Coordinates
        </summary>

        <div className="drawer-body">
          <div className="planner-grid">
            <div className="field">
              <label htmlFor="vDepartureMode">Departure (Asia/Kolkata)</label>
              <select
                id="vDepartureMode"
                value={vDepartureMode}
                onChange={(e) => setVDepartureMode(e.target.value)}
              >
                <option value="now">Now (current Asia/Kolkata time)</option>
                <option value="custom">Custom local ISO time</option>
              </select>
              {vDepartureMode === "custom" && (
                <input
                  id="vCustomDeparture"
                  type="datetime-local"
                  value={vCustomDeparture}
                  onChange={(e) => setVCustomDeparture(e.target.value)}
                  style={{ marginTop: "0.4rem" }}
                />
              )}
            </div>

            <div className="field">
              <label htmlFor="vWeather">Weather Condition (optional)</label>
              <select
                id="vWeather"
                name="weather_condition"
                value={vWeatherCondition}
                onChange={(e) => setVWeatherCondition(e.target.value)}
              >
                {WEATHER_OPTIONS.map((opt) => (
                  <option key={opt.value || "auto"} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              {isBelagaviTab && (
                <span className="helper-text">
                  Specific weather excludes Belagavi venues whose weather
                  suitability is unknown.
                </span>
              )}
            </div>

            <div className="field span-2">
              <label htmlFor="vExperience">
                Experience Preference (optional)
              </label>
              <input
                id="vExperience"
                name="experience_preference"
                type="text"
                value={vExperiencePreference}
                onChange={(e) => setVExperiencePreference(e.target.value)}
                placeholder="e.g. Calm and peaceful"
              />
            </div>

            <div className="field span-2">
              <label>Facility Filters (Tri-state)</label>
              <div className="facility-grid">
                {FACILITY_FIELDS.map((fac) => (
                  <div key={fac.key} className="field">
                    <label htmlFor={`fac-${fac.key}`}>{fac.label}</label>
                    <select
                      id={`fac-${fac.key}`}
                      value={
                        vFacilityFilters[fac.key] === null
                          ? ""
                          : String(vFacilityFilters[fac.key])
                      }
                      onChange={(e) =>
                        onSetFacilityFilter(fac.key, e.target.value)
                      }
                    >
                      <option value="">Any (do not filter)</option>
                      <option value="true">Required (Yes)</option>
                      <option value="false">Excluded (No)</option>
                    </select>
                  </div>
                ))}
              </div>
            </div>

            <div className="field span-2">
              <label htmlFor="vSelectedOfferings">
                Selected Offering IDs (optional, comma-separated)
              </label>
              <input
                id="vSelectedOfferings"
                type="text"
                value={vSelectedOfferingsText}
                onChange={(e) => setVSelectedOfferingsText(e.target.value)}
                placeholder={
                  isBelagaviTab
                    ? "e.g. OFF-BGM-GAMEBREW-PS5-ROOM"
                    : "e.g. OFF-SAMPLE-CAFE-GAMES"
                }
              />
              <div className="chip-row">
                {offeringPresets.map((off) => (
                  <button
                    key={off.id}
                    type="button"
                    className={`chip ${
                      activeSelectedOfferings.includes(off.id) ? "selected" : ""
                    }`}
                    onClick={() =>
                      onToggleCommaTag(
                        vSelectedOfferingsText,
                        setVSelectedOfferingsText,
                        off.id,
                        false
                      )
                    }
                  >
                    {off.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="field span-2">
              <div className="checkbox-row">
                <label className="checkbox-pill">
                  <input
                    type="checkbox"
                    checked={vIncludeUnknownPrices}
                    onChange={(e) => setVIncludeUnknownPrices(e.target.checked)}
                  />
                  <span>
                    Include unknown-price venues as conditional matches (
                    <code>include_unknown_prices</code>)
                  </span>
                </label>
                <label className="checkbox-pill">
                  <input
                    type="checkbox"
                    checked={useCoordinates}
                    onChange={(e) => setUseCoordinates(e.target.checked)}
                  />
                  <span>Enter manual GPS coordinates</span>
                </label>
              </div>
            </div>

            {useCoordinates && (
              <>
                <div className="field">
                  <label htmlFor="vLat">Latitude (-90 to 90)</label>
                  <input
                    id="vLat"
                    type="number"
                    step="any"
                    value={latitude}
                    onChange={(e) => setLatitude(e.target.value)}
                    placeholder={isBelagaviTab ? "e.g. 15.8369" : "e.g. 12.9716"}
                  />
                </div>
                <div className="field">
                  <label htmlFor="vLon">Longitude (-180 to 180)</label>
                  <input
                    id="vLon"
                    type="number"
                    step="any"
                    value={longitude}
                    onChange={(e) => setLongitude(e.target.value)}
                    placeholder={isBelagaviTab ? "e.g. 74.5019" : "e.g. 77.5946"}
                  />
                </div>
                <div className="field">
                  <label className="checkbox-pill" style={{ marginTop: "1.55rem" }}>
                    <input
                      type="checkbox"
                      checked={coordsVerified}
                      onChange={(e) => setCoordsVerified(e.target.checked)}
                    />
                    <span>Coordinates are verified</span>
                  </label>
                </div>
              </>
            )}
          </div>
        </div>
      </details>

      <div className="actions-row">
        <button type="submit" className="btn-accent" disabled={vLoading}>
          {vLoading
            ? "Evaluating Context & Routes..."
            : isBelagaviTab
            ? "Find Belagavi Matches"
            : "Find Sample Matches"}
        </button>
      </div>
    </form>
  );
}
