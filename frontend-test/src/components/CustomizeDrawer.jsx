import React from "react";
import {
  DISCOVERY_CATEGORIES,
  FACILITY_FIELDS,
  QUICK_DURATION_PRESETS,
  WEATHER_OPTIONS,
} from "../constants/plannerConfig";
import { formatDurationReadable } from "../utils/formatters";

export default function CustomizeDrawer({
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
  onApply,
  onClose,
}) {
  return (
    <form className="customize-panel" onSubmit={onApply}>
      <div className="customize-header">
        <div>
          <span className="panel-kicker">Trip Preferences</span>
          <h3>Refine Your Outing</h3>
          <p>
            Start with defaults anytime, or tailor travel radius, budget, group
            size, interests, and verified facilities.
          </p>
        </div>
        <div className="customize-header-actions">
          <label className="pill-checkbox">
            <input
              type="checkbox"
              checked={vSurpriseMe}
              onChange={(e) => setVSurpriseMe(e.target.checked)}
            />
            <span>Surprise Me (all 4 categories)</span>
          </label>
          {onClose && (
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={onClose}
            >
              Close
            </button>
          )}
        </div>
      </div>

      <div className="customize-grid">
        <div className="field span-2">
          <label htmlFor="cLocation">Starting Location (Area / City)</label>
          <div className="inline-controls">
            <input
              id="cLocation"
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
              className="btn-outline-subtle"
              onClick={onUseBrowserGps}
              disabled={gpsLoading}
            >
              {gpsLoading
                ? "Detecting GPS..."
                : useCoordinates
                ? "GPS Active"
                : "Use Browser GPS"}
            </button>
            {useCoordinates && (
              <button
                type="button"
                className="btn-outline-subtle"
                onClick={onClearCoordinates}
              >
                Clear GPS
              </button>
            )}
          </div>
          {!useCoordinates &&
            isBelagaviTab &&
            (vLocation.trim().toLowerCase() === "belagavi" ||
              !vLocation.trim()) && (
              <span className="helper-text">
                Add a locality or use GPS for road route estimates.
              </span>
            )}
          {gpsStatusMsg && (
            <span className="helper-text ok-text">{gpsStatusMsg}</span>
          )}
          {locationLooksLikeActivity && (
            <span className="helper-warn">
              &ldquo;{vLocation}&rdquo; looks like an activity rather than a
              place name. Put places here and activities in Interests.
            </span>
          )}
        </div>

        <div className="field">
          <label htmlFor="cTime">Available Time (minutes)</label>
          <input
            id="cTime"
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
          <div className="mini-chips">
            {QUICK_DURATION_PRESETS.map((preset) => (
              <button
                key={preset.minutes}
                type="button"
                className={`mini-chip ${
                  vAvailableTime.trim() === preset.minutes ? "selected" : ""
                }`}
                onClick={() => setVAvailableTime(preset.minutes)}
              >
                {preset.label}
              </button>
            ))}
          </div>
          {shortTimeWarning && (
            <span className="helper-warn">
              Entered {vAvailableTime} min — time is in minutes (e.g. 180 = 3
              hrs).
            </span>
          )}
        </div>

        <div className="field">
          <label htmlFor="cBudget">Budget per Person (INR)</label>
          <input
            id="cBudget"
            name="budget"
            type="number"
            min="0"
            step="any"
            value={vBudget}
            onChange={(e) => setVBudget(e.target.value)}
          />
          <span className="helper-text">
            {Number(vBudget) >= 0 && Number(vGroupSize) >= 1
              ? `Group limit (${vGroupSize}): ₹${(Number(vBudget) * Number(vGroupSize)).toFixed(2)}`
              : "Per-person budget in INR."}
          </span>
        </div>

        <div className="field">
          <label htmlFor="cGroupSize">Group Size (pricing &amp; capacity)</label>
          <div className="stepper-input-row">
            <button
              type="button"
              className="stepper-btn"
              aria-label="Decrease group size"
              onClick={() => {
                const cur = Math.max(1, Number(vGroupSize) || 1);
                if (cur > 1) setVGroupSize(String(cur - 1));
              }}
            >
              −
            </button>
            <input
              id="cGroupSize"
              name="group_size"
              type="number"
              min="1"
              max="50"
              value={vGroupSize}
              onChange={(e) => setVGroupSize(e.target.value)}
            />
            <button
              type="button"
              className="stepper-btn"
              aria-label="Increase group size"
              onClick={() => {
                const cur = Math.max(1, Number(vGroupSize) || 1);
                if (cur < 50) setVGroupSize(String(cur + 1));
              }}
            >
              +
            </button>
          </div>
          <span className="helper-text">1 to 50 people.</span>
        </div>

        <div className="field">
          <label htmlFor="cRadius">Maximum Distance (km)</label>
          <input
            id="cRadius"
            name="max_distance_km"
            type="number"
            min="0.1"
            max="200"
            step="any"
            value={vMaxDistance}
            onChange={(e) => setVMaxDistance(e.target.value)}
          />
          <div className="mini-chips">
            {["5", "15", "30", "80"].map((km) => (
              <button
                key={km}
                type="button"
                className={`mini-chip ${
                  vMaxDistance.trim() === km ? "selected" : ""
                }`}
                onClick={() => setVMaxDistance(km)}
              >
                {km} km
              </button>
            ))}
          </div>
          <span className="helper-text">0.1 to 200 km from origin.</span>
        </div>

        <div className="field span-2">
          <label htmlFor="cInterests">Interests (comma-separated)</label>
          <input
            id="cInterests"
            name="interests"
            type="text"
            value={vInterestsText}
            onChange={(e) => setVInterestsText(e.target.value)}
            placeholder="e.g. waterfall, fort, coffee, gaming"
          />
          <div className="mini-chips">
            {interestSuggestions.map((tag) => (
              <button
                key={tag}
                type="button"
                className={`mini-chip ${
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
            Categories{" "}
            {vSurpriseMe
              ? "(all 4 searched under Surprise Me)"
              : "(leave unchecked to search all 4)"}
          </label>
          <div className="inline-wrap">
            {DISCOVERY_CATEGORIES.map((category) => (
              <label key={category} className="pill-checkbox">
                <input
                  type="checkbox"
                  disabled={vSurpriseMe}
                  checked={
                    !vSurpriseMe && vPreferredCategories.includes(category)
                  }
                  onChange={() =>
                    onToggleListItem(setVPreferredCategories, category)
                  }
                />
                <span>{category}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="field span-4">
          <label>Facility Preferences</label>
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
                  onChange={(e) => onSetFacilityFilter(fac.key, e.target.value)}
                >
                  <option value="">Any preference</option>
                  <option value="true">Must have</option>
                  <option value="false">Exclude</option>
                </select>
              </div>
            ))}
          </div>
        </div>
      </div>

      <details className="customize-advanced-drawer">
        <summary className="customize-advanced-summary">
          <span>More planning options</span>
          <small>
            Departure time, weather, experience vibe, unknown prices, optional
            activities &amp; manual coordinates
          </small>
        </summary>

        <div className="customize-grid customize-advanced-grid">
          <div className="field">
            <label htmlFor="cDeparture">Departure Time</label>
            <select
              id="cDeparture"
              value={vDepartureMode}
              onChange={(e) => setVDepartureMode(e.target.value)}
            >
              <option value="now">Now (Asia/Kolkata)</option>
              <option value="custom">Custom local time</option>
            </select>
            {vDepartureMode === "custom" && (
              <input
                id="cCustomDeparture"
                type="datetime-local"
                value={vCustomDeparture}
                onChange={(e) => setVCustomDeparture(e.target.value)}
                style={{ marginTop: "0.35rem" }}
              />
            )}
          </div>

          <div className="field">
            <label htmlFor="cWeather">Weather Preference</label>
            <select
              id="cWeather"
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
                Places without verified weather info stay visible as uncertain;
                verified unsuitable places are filtered out.
              </span>
            )}
          </div>

          <div className="field span-2">
            <label htmlFor="cExperience">Experience Vibe (optional)</label>
            <input
              id="cExperience"
              name="experience_preference"
              type="text"
              value={vExperiencePreference}
              onChange={(e) => setVExperiencePreference(e.target.value)}
              placeholder="e.g. Calm and peaceful"
            />
          </div>

          <div className="field span-4">
            <label htmlFor="cOfferings">Optional Paid Activities</label>
            <input
              id="cOfferings"
              type="text"
              value={vSelectedOfferingsText}
              onChange={(e) => setVSelectedOfferingsText(e.target.value)}
              placeholder="Select preset activities below or enter activity IDs"
            />
            <div className="mini-chips">
              {offeringPresets.map((off) => (
                <button
                  key={off.id}
                  type="button"
                  className={`mini-chip ${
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

          <div className="field span-4">
            <div className="inline-wrap">
              <label className="pill-checkbox">
                <input
                  type="checkbox"
                  checked={vIncludeUnknownPrices}
                  onChange={(e) => setVIncludeUnknownPrices(e.target.checked)}
                />
                <span>
                  Include places whose entry price is unverified (marked
                  clearly in results)
                </span>
              </label>
              <label className="pill-checkbox">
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
                <label htmlFor="cLat">Latitude</label>
                <input
                  id="cLat"
                  type="number"
                  step="any"
                  value={latitude}
                  onChange={(e) => setLatitude(e.target.value)}
                  placeholder="e.g. 15.8369"
                />
              </div>
              <div className="field">
                <label htmlFor="cLon">Longitude</label>
                <input
                  id="cLon"
                  type="number"
                  step="any"
                  value={longitude}
                  onChange={(e) => setLongitude(e.target.value)}
                  placeholder="e.g. 74.5019"
                />
              </div>
              <div className="field">
                <label
                  className="pill-checkbox"
                  style={{ marginTop: "1.55rem" }}
                >
                  <input
                    type="checkbox"
                    checked={coordsVerified}
                    onChange={(e) => setCoordsVerified(e.target.checked)}
                  />
                  <span>Coordinates verified</span>
                </label>
              </div>
            </>
          )}
        </div>
      </details>

      <div className="customize-footer">
        <button type="submit" className="btn-primary-forest" disabled={vLoading}>
          <span>{vLoading ? "Updating..." : "Apply & Explore"}</span>
          <span className="btn-arrow-glyph" aria-hidden="true">→</span>
        </button>
      </div>
    </form>
  );
}
