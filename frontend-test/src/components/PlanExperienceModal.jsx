import React, { useEffect, useState } from "react";
import {
  FACILITY_FIELDS,
  PLANNER_DURATION_PRESETS,
  PLANNER_INTEREST_PILLS,
  WEATHER_OPTIONS,
} from "../constants/plannerConfig";
import { formatDurationReadable } from "../utils/formatters";

const VISITING_HOUR_OPTIONS = Array.from({ length: 17 }, (_, idx) => {
  const hr = idx + 6;
  const period = hr >= 12 ? "PM" : "AM";
  const labelHr = hr % 12 === 0 ? 12 : hr % 12;
  return { value: hr, label: `${labelHr}:00 ${period}` };
});

export default function PlanExperienceModal({
  isOpen,
  onClose,
  onSubmit,
  vLocation,
  setVLocation,
  travelDestination,
  setTravelDestination,
  useCoordinates,
  gpsLoading,
  gpsStatusMsg,
  onUseBrowserGps,
  onClearCoordinates,
  selectedInterestIds,
  onToggleInterestPill,
  customInterestsText,
  setCustomInterestsText,
  travelDate,
  setTravelDate,
  visitingHour,
  setVisitingHour,
  vAvailableTime,
  setVAvailableTime,
  vBudget,
  setVBudget,
  vGroupSize,
  setVGroupSize,
  vMaxDistance,
  setVMaxDistance,
  vWeatherCondition,
  setVWeatherCondition,
  vExperiencePreference,
  setVExperiencePreference,
  vSurpriseMe,
  setVSurpriseMe,
  vFacilityFilters,
  onSetFacilityFilter,
  vIncludeUnknownPrices,
  setVIncludeUnknownPrices,
  loading,
  validationError,
  apiError,
}) {
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    if (!isOpen) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function handleKeyDown(e) {
      if (e.key === "Escape" && !loading) {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => {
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
        className="wander-modal-card planner-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="planner-modal-title"
      >
        <button
          type="button"
          className="wander-modal-close"
          onClick={onClose}
          disabled={loading}
          aria-label="Close personalized trip planner modal"
        >
          ×
        </button>

        <div className="wander-modal-header">
          <span className="wander-modal-eyebrow">Real-Time Context Engine</span>
          <h2 id="planner-modal-title">What can we plan for you?</h2>
          <p>
            Tell us a little about your journey, and we&apos;ll find
            experiences that fit your time, location and preferences.
          </p>
        </div>

        <form className="wander-modal-scrollform" onSubmit={onSubmit} noValidate>
          <div className="wander-modal-body">
            {/* A. Starting Location & B. Travel Destination */}
            <div className="planner-section-grid">
              <div className="wander-field">
                <label htmlFor="planStartingLocation">Starting location</label>
                <div className="planner-location-row">
                  <input
                    id="planStartingLocation"
                    name="starting_location"
                    type="text"
                    value={vLocation}
                    onChange={(e) => setVLocation(e.target.value)}
                    placeholder="Tilakwadi, Belagavi or current area..."
                    disabled={loading}
                  />
                  {useCoordinates ? (
                    <span className="planner-gps-active-tag">
                      Using Saved GPS
                    </span>
                  ) : (
                    gpsStatusMsg &&
                    gpsStatusMsg.toLowerCase().includes("unavailable") && (
                      <button
                        type="button"
                        className="planner-gps-btn"
                        onClick={onUseBrowserGps}
                        disabled={gpsLoading || loading}
                      >
                        {gpsLoading ? "Locating..." : "Refresh Location"}
                      </button>
                    )
                  )}
                </div>
                {gpsStatusMsg && (
                  <span className="wander-helper-note">{gpsStatusMsg}</span>
                )}
              </div>

              <div className="wander-field">
                <label htmlFor="planTravelDestination">
                  Where would you like to travel?
                </label>
                <input
                  id="planTravelDestination"
                  name="travel_destination"
                  type="text"
                  value={travelDestination}
                  onChange={(e) => setTravelDestination(e.target.value)}
                  placeholder="Belagavi, Gokak, Kittur, Mysuru..."
                  disabled={loading}
                />
              </div>
            </div>

            {/* C. Interests & Activities */}
            <div className="wander-field">
              <span className="wander-field-label">Interests &amp; activities</span>
              <div className="planner-pills-wrap" role="group" aria-label="Select interests">
                {PLANNER_INTEREST_PILLS.map((pill) => {
                  const selected = selectedInterestIds.includes(pill.id);
                  return (
                    <button
                      key={pill.id}
                      type="button"
                      className={`planner-pill ${selected ? "selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => onToggleInterestPill(pill.id)}
                      disabled={loading}
                    >
                      {pill.label}
                    </button>
                  );
                })}
              </div>
              <input
                id="planCustomInterests"
                type="text"
                value={customInterestsText}
                onChange={(e) => setCustomInterestsText(e.target.value)}
                placeholder="Or add custom tags (e.g. dam, wifi, biryani, sim_racing)"
                disabled={loading}
              />
            </div>

            {/* D. Travel Date & E. Visiting Time */}
            <div className="planner-section-grid">
              <div className="wander-field">
                <label htmlFor="planTravelDate">Travel date</label>
                <input
                  id="planTravelDate"
                  name="travel_date"
                  type="date"
                  value={travelDate}
                  onChange={(e) => setTravelDate(e.target.value)}
                  disabled={loading}
                />
              </div>

              <div className="wander-field">
                <label htmlFor="planVisitingHour">Visiting / departure time</label>
                <select
                  id="planVisitingHour"
                  name="visiting_hour"
                  value={visitingHour}
                  onChange={(e) => setVisitingHour(Number(e.target.value))}
                  disabled={loading}
                >
                  {VISITING_HOUR_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* F. Available Time */}
            <div className="wander-field">
              <div className="wander-label-row">
                <label htmlFor="planAvailableTime">Available time</label>
                <span className="wander-helper-inline">
                  {formatDurationReadable(vAvailableTime)}
                </span>
              </div>
              <div className="planner-pills-wrap">
                {PLANNER_DURATION_PRESETS.map((preset) => {
                  const active = vAvailableTime.trim() === preset.minutes;
                  return (
                    <button
                      key={preset.minutes}
                      type="button"
                      className={`planner-pill ${active ? "selected" : ""}`}
                      onClick={() => setVAvailableTime(preset.minutes)}
                      disabled={loading}
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>
              <input
                id="planAvailableTime"
                name="available_time_minutes"
                type="number"
                min="1"
                max="1440"
                value={vAvailableTime}
                onChange={(e) => setVAvailableTime(e.target.value)}
                placeholder="Minutes (1–1440)"
                disabled={loading}
              />
            </div>

            {/* G. Budget & H. Group Size */}
            <div className="planner-section-grid">
              <div className="wander-field">
                <label htmlFor="planBudget">Budget per person (INR)</label>
                <input
                  id="planBudget"
                  name="budget"
                  type="number"
                  min="0"
                  step="any"
                  value={vBudget}
                  onChange={(e) => setVBudget(e.target.value)}
                  placeholder="e.g. 500"
                  disabled={loading}
                />
                {Number(vBudget) >= 0 && Number(vGroupSize) >= 1 && (
                  <span className="wander-helper-note">
                    Group total limit: ₹
                    {(Number(vBudget) * Number(vGroupSize)).toFixed(0)}
                  </span>
                )}
              </div>

              <div className="wander-field">
                <label htmlFor="planGroupSize">Group size</label>
                <div className="planner-stepper">
                  <button
                    type="button"
                    aria-label="Decrease group size"
                    onClick={() => {
                      const cur = Math.max(1, Number(vGroupSize) || 1);
                      if (cur > 1) setVGroupSize(String(cur - 1));
                    }}
                    disabled={loading}
                  >
                    −
                  </button>
                  <input
                    id="planGroupSize"
                    name="group_size"
                    type="number"
                    min="1"
                    max="50"
                    value={vGroupSize}
                    onChange={(e) => setVGroupSize(e.target.value)}
                    disabled={loading}
                  />
                  <button
                    type="button"
                    aria-label="Increase group size"
                    onClick={() => {
                      const cur = Math.max(1, Number(vGroupSize) || 1);
                      if (cur < 50) setVGroupSize(String(cur + 1));
                    }}
                    disabled={loading}
                  >
                    +
                  </button>
                </div>
              </div>
            </div>

            {/* I. Additional Preferences */}
            <div className="planner-advanced-box">
              <button
                type="button"
                className="planner-advanced-toggle"
                aria-expanded={showAdvanced}
                onClick={() => setShowAdvanced((prev) => !prev)}
              >
                <span>Additional preferences (weather, facilities &amp; radius)</span>
                <span>{showAdvanced ? "Hide −" : "Customize +"}</span>
              </button>

              {showAdvanced && (
                <div className="planner-advanced-content">
                  <div className="planner-section-grid">
                    <div className="wander-field">
                      <label htmlFor="planWeather">Weather preference</label>
                      <select
                        id="planWeather"
                        value={vWeatherCondition}
                        onChange={(e) => setVWeatherCondition(e.target.value)}
                        disabled={loading}
                      >
                        {WEATHER_OPTIONS.map((opt) => (
                          <option key={opt.value || "auto"} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="wander-field">
                      <label htmlFor="planMaxDistance">Max distance (km)</label>
                      <input
                        id="planMaxDistance"
                        type="number"
                        min="0.5"
                        max="200"
                        step="any"
                        value={vMaxDistance}
                        onChange={(e) => setVMaxDistance(e.target.value)}
                        disabled={loading}
                      />
                    </div>
                  </div>

                  <div className="planner-section-grid">
                    <div className="wander-field">
                      <label htmlFor="planExperiencePref">Setting</label>
                      <select
                        id="planExperiencePref"
                        value={vExperiencePreference}
                        onChange={(e) => setVExperiencePreference(e.target.value)}
                        disabled={loading}
                      >
                        <option value="">Any setting</option>
                        <option value="outdoor">Outdoor</option>
                        <option value="indoor">Indoor</option>
                      </select>
                    </div>

                    <div className="wander-field planner-checkbox-stack">
                      <label className="planner-check-label">
                        <input
                          type="checkbox"
                          checked={vSurpriseMe}
                          onChange={(e) => setVSurpriseMe(e.target.checked)}
                          disabled={loading}
                        />
                        <span>Surprise Me (cross-category)</span>
                      </label>
                      <label className="planner-check-label">
                        <input
                          type="checkbox"
                          checked={vIncludeUnknownPrices}
                          onChange={(e) =>
                            setVIncludeUnknownPrices(e.target.checked)
                          }
                          disabled={loading}
                        />
                        <span>Include venues with unverified prices</span>
                      </label>
                    </div>
                  </div>

                  <div className="wander-field">
                    <span className="wander-field-label">Facilities</span>
                    <div className="planner-facilities-grid">
                      {FACILITY_FIELDS.map((fac) => {
                        const val = vFacilityFilters[fac.key];
                        return (
                          <label key={fac.key} className="facility-select-item">
                            <span>{fac.label}</span>
                            <select
                              value={val === null ? "" : String(val)}
                              onChange={(e) =>
                                onSetFacilityFilter(fac.key, e.target.value)
                              }
                              disabled={loading}
                            >
                              <option value="">Any</option>
                              <option value="true">Required</option>
                              <option value="false">No</option>
                            </select>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {validationError && (
              <div className="wander-modal-error" role="alert">
                {validationError}
              </div>
            )}

            {apiError && (
              <div className="wander-modal-error" role="alert">
                {apiError}
              </div>
            )}
          </div>

          <div className="wander-modal-footer">
            <button
              type="button"
              className="wander-btn-ghost"
              onClick={onClose}
              disabled={loading}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="wander-btn-midnight"
              disabled={loading}
            >
              {loading ? "Finding Experiences..." : "Find My Experience"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
