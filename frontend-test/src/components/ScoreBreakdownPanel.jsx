import React from "react";
import { SCORE_DIMENSION_META } from "../constants/plannerConfig";
import { formatScoreBadgeText } from "../utils/formatters";

export default function ScoreBreakdownPanel({
  rec,
  showReasons = true,
  showFacts = true,
}) {
  const entries = Object.entries(rec.score_breakdown || {});

  return (
    <div className="score-panel">
      {entries.length > 0 && (
        <div className="score-bars">
          {entries.map(([key, pts]) => {
            const meta = SCORE_DIMENSION_META[key];
            const maxPts = meta ? meta.max : 100;
            const pct = Math.max(0, Math.min(100, (Number(pts) / maxPts) * 100));
            const isHoursPenalty =
              key === "opening_hours" &&
              (rec.published_hours_status === "outside_daylight_guidance" ||
                rec.published_hours_status === "after_closing" ||
                rec.published_hours_status === "closed_on_day");

            return (
              <div key={key} className="score-bar-row">
                <div className="score-bar-label">
                  <span>{formatScoreBadgeText(key, pts)}</span>
                  <span className="score-pct">{Math.round(pct)}%</span>
                </div>
                <div className="score-track">
                  <div
                    className={`score-fill ${isHoursPenalty ? "warn" : ""}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showFacts &&
        (rec.verified_facts?.length > 0 ||
          rec.unknown_or_unverified_facts?.length > 0) && (
        <div className="facts-compare">
          {rec.verified_facts?.length > 0 && (
            <p className="field-hint">
              <strong>Verified facts:</strong> {rec.verified_facts.join(" · ")}
            </p>
          )}
          {rec.unknown_or_unverified_facts?.length > 0 && (
            <p className="field-hint">
              <strong>Unknown / unverified:</strong>{" "}
              {rec.unknown_or_unverified_facts.join(" · ")}
            </p>
          )}
        </div>
      )}

      {showReasons && rec.suitability_reasons?.length > 0 && (
        <ul className="reasons-list">
          {rec.suitability_reasons.map((reason, idx) => (
            <li key={idx}>{reason}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
