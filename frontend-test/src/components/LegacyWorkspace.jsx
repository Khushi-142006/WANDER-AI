import React from "react";
import {
  LEGACY_CATEGORIES,
  WEATHER_OPTIONS,
} from "../constants/plannerConfig";

export function LegacyFinderView({
  legacyLocation,
  setLegacyLocation,
  legacyTime,
  setLegacyTime,
  legacyBudget,
  setLegacyBudget,
  legacyGroupSize,
  setLegacyGroupSize,
  legacyMaxDistance,
  setLegacyMaxDistance,
  legacyWeather,
  setLegacyWeather,
  legacyInterestsText,
  setLegacyInterestsText,
  activeLegacyInterests,
  onToggleCommaTag,
  legacyCategories,
  setLegacyCategories,
  onToggleListItem,
  legacyLoading,
  legacyValidationError,
  legacyApiError,
  legacyResponse,
  onSubmit,
}) {
  return (
    <div className="workspace-stack">
      <div className="alert sample-banner">
        <strong>Legacy Sample Demo Endpoint</strong> — Uses the original 9
        sample/demo activities (<code>POST /recommendations</code>).
      </div>

      <form className="planner-panel" onSubmit={onSubmit}>
        <div className="panel-header">
          <div>
            <span className="panel-kicker">Legacy Compatibility</span>
            <h2>Legacy Activity Recommendations (POST /recommendations)</h2>
          </div>
        </div>

        <div className="planner-grid">
          <div className="field">
            <label htmlFor="legacyLocation">Location</label>
            <input
              id="legacyLocation"
              type="text"
              value={legacyLocation}
              onChange={(e) => setLegacyLocation(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="legacyTime">Available Time (minutes)</label>
            <input
              id="legacyTime"
              type="number"
              min="1"
              max="1440"
              value={legacyTime}
              onChange={(e) => setLegacyTime(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="legacyBudget">Budget per Person (INR)</label>
            <input
              id="legacyBudget"
              type="number"
              min="0"
              step="any"
              value={legacyBudget}
              onChange={(e) => setLegacyBudget(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="legacyGroupSize">Group Size</label>
            <input
              id="legacyGroupSize"
              type="number"
              min="1"
              max="50"
              value={legacyGroupSize}
              onChange={(e) => setLegacyGroupSize(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="legacyMaxDistance">Max Distance (km)</label>
            <input
              id="legacyMaxDistance"
              type="number"
              min="0.1"
              max="200"
              step="any"
              value={legacyMaxDistance}
              onChange={(e) => setLegacyMaxDistance(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="legacyWeather">Weather Condition (optional)</label>
            <select
              id="legacyWeather"
              value={legacyWeather}
              onChange={(e) => setLegacyWeather(e.target.value)}
            >
              {WEATHER_OPTIONS.map((opt) => (
                <option key={opt.value || "auto"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="field span-2">
            <label htmlFor="legacyInterests">Interests</label>
            <input
              id="legacyInterests"
              type="text"
              value={legacyInterestsText}
              onChange={(e) => setLegacyInterestsText(e.target.value)}
            />
            <div className="chip-row">
              {["art", "crafts", "nature", "hiking", "history", "food"].map(
                (tag) => (
                  <button
                    key={tag}
                    type="button"
                    className={`chip ${
                      activeLegacyInterests.includes(tag) ? "selected" : ""
                    }`}
                    onClick={() =>
                      onToggleCommaTag(
                        legacyInterestsText,
                        setLegacyInterestsText,
                        tag,
                        true
                      )
                    }
                  >
                    {tag}
                  </button>
                )
              )}
            </div>
          </div>

          <div className="field span-2">
            <label>Legacy Categories</label>
            <div className="checkbox-row">
              {LEGACY_CATEGORIES.map((category) => (
                <label key={category} className="checkbox-pill">
                  <input
                    type="checkbox"
                    checked={legacyCategories.includes(category)}
                    onChange={() =>
                      onToggleListItem(setLegacyCategories, category)
                    }
                  />
                  <span>{category}</span>
                </label>
              ))}
            </div>
          </div>
        </div>

        <div className="actions-row">
          <button
            type="submit"
            className="btn-accent"
            disabled={legacyLoading}
          >
            {legacyLoading
              ? "Fetching Legacy Recommendations..."
              : "Get Legacy Recommendations"}
          </button>
        </div>
      </form>

      {legacyValidationError && (
        <div className="alert error" role="alert">
          <strong>Validation Error:</strong> {legacyValidationError}
        </div>
      )}
      {legacyApiError && (
        <div className="alert error" role="alert">
          <strong>Backend / Network Error:</strong> {legacyApiError}
        </div>
      )}

      {legacyResponse && !legacyLoading && (
        <section className="results-panel">
          <div className="summary-bar">
            <div>
              <h2>Legacy Results ({legacyResponse.total_matches})</h2>
              <p className="subtitle">{legacyResponse.message}</p>
            </div>
          </div>
          {legacyResponse.total_matches === 0 ? (
            <div className="alert empty">No legacy activities matched.</div>
          ) : (
            <div className="cards-grid">
              {legacyResponse.recommendations.map((item) => (
                <article key={item.id} className="venue-card">
                  <div className="venue-card-body">
                    <div className="card-header">
                      <div>
                        <h3 className="card-title">{item.name}</h3>
                        <div className="card-subtitle">
                          {item.category} · {item.location} ·{" "}
                          <code>{item.id}</code>
                        </div>
                      </div>
                      <span className="score-pill">{item.match_score}/100</span>
                    </div>
                    <p className="card-desc">{item.description}</p>
                    <div className="stats-grid">
                      <div>
                        <span className="stat-label">Cost / Person</span>
                        <span className="stat-value">
                          {item.estimated_cost === 0
                            ? "Free"
                            : `${item.estimated_cost} ${item.currency}`}
                        </span>
                      </div>
                      <div>
                        <span className="stat-label">Group Total</span>
                        <span className="stat-value">
                          {item.estimated_group_cost} {item.currency}
                        </span>
                      </div>
                      <div>
                        <span className="stat-label">Duration</span>
                        <span className="stat-value">
                          {item.estimated_duration_minutes} min
                        </span>
                      </div>
                      <div>
                        <span className="stat-label">Travel Time</span>
                        <span className="stat-value">
                          {item.travel_time_status}
                        </span>
                      </div>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

export function LegacyDatasetView({
  actCategoryFilter,
  setActCategoryFilter,
  actInterestFilter,
  setActInterestFilter,
  actLoading,
  actError,
  actResponse,
  onSubmit,
}) {
  return (
    <section className="planner-panel">
      <div className="panel-header">
        <div>
          <span className="panel-kicker">Preserved Sample Endpoint</span>
          <h2>Legacy Activity Dataset (GET /activities)</h2>
        </div>
      </div>

      <form onSubmit={onSubmit}>
        <div className="planner-grid">
          <div className="field">
            <label htmlFor="actCategory">Category Filter (optional)</label>
            <select
              id="actCategory"
              value={actCategoryFilter}
              onChange={(e) => setActCategoryFilter(e.target.value)}
            >
              <option value="">All Categories</option>
              {LEGACY_CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {category}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="actInterest">Interest Tag Filter (optional)</label>
            <input
              id="actInterest"
              type="text"
              value={actInterestFilter}
              onChange={(e) => setActInterestFilter(e.target.value)}
              placeholder="e.g. nature"
            />
          </div>
        </div>
        <div className="actions-row">
          <button type="submit" className="btn-accent" disabled={actLoading}>
            {actLoading ? "Loading Activities..." : "Load Activities"}
          </button>
        </div>
      </form>

      {actError && (
        <div className="alert error" style={{ marginTop: "1rem" }}>
          <strong>Error:</strong> {actError}
        </div>
      )}

      {actResponse && !actLoading && (
        <div style={{ marginTop: "1.25rem" }}>
          <div className="summary-bar">
            <span className="subtitle">
              Returned <strong>{actResponse.total}</strong> legacy activity
              record(s)
            </span>
            {actResponse.contains_sample_data && (
              <span className="badge sample">Sample / Demo Dataset</span>
            )}
          </div>
          {actResponse.total === 0 ? (
            <div className="alert empty">
              No activities matched those filters.
            </div>
          ) : (
            <div className="cards-grid">
              {actResponse.activities.map((act) => (
                <article key={act.id} className="venue-card">
                  <div className="venue-card-body">
                    <div className="card-header">
                      <div>
                        <h3 className="card-title">{act.name}</h3>
                        <div className="card-subtitle">
                          {act.category} · {act.location} ·{" "}
                          <code>{act.id}</code>
                        </div>
                      </div>
                      <span className="badge sample">
                        {act.is_sample_data ? "Sample" : "Verified"}
                      </span>
                    </div>
                    <p className="card-desc">{act.description}</p>
                    <div className="stats-grid">
                      <div>
                        <span className="stat-label">Estimated Cost</span>
                        <span className="stat-value">
                          {act.estimated_cost === 0
                            ? "Free"
                            : `${act.estimated_cost} ${act.currency}`}
                        </span>
                      </div>
                      <div>
                        <span className="stat-label">Duration</span>
                        <span className="stat-value">
                          {act.estimated_duration_minutes} min
                        </span>
                      </div>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
