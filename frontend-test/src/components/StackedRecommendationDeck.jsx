import React, { useRef, useState } from "react";
import { resolveVenueMedia } from "../constants/plannerConfig";

function getVerifiedEntryLabel(rec) {
  const cost = rec.cost_breakdown;
  const entry = rec.venue?.entry_charge;
  if (
    !cost ||
    !cost.venue_entry_price_known ||
    cost.venue_entry_per_person_cost === null ||
    entry?.pricing_unit === "unknown"
  ) {
    return null;
  }
  if (
    entry?.pricing_unit === "free" ||
    Number(cost.venue_entry_group_cost) === 0
  ) {
    return "Free";
  }
  return `₹${cost.venue_entry_per_person_cost}/person`;
}

function getCalculatedDistanceLabel(rec) {
  if (rec.distance_km === null || rec.distance_type === "unavailable") {
    return null;
  }
  if (rec.distance_type === "road_routing") {
    return `${rec.distance_km} km`;
  }
  if (rec.distance_type === "straight_line_haversine") {
    return `~${rec.distance_km} km (approx.)`;
  }
  return null;
}

function getExpectedCrowdLabel(rec) {
  if (rec.belagavi_peak_crowd_prediction?.crowd_level) {
    return rec.belagavi_peak_crowd_prediction.crowd_level;
  }
  if (
    rec.crowd_estimate?.crowd_level &&
    rec.crowd_estimate.crowd_level !== "Insufficient data"
  ) {
    return rec.crowd_estimate.crowd_level;
  }
  return null;
}

export default function StackedRecommendationDeck({
  recommendations = [],
  activeIndex = 0,
  onChangeIndex,
  onSelectCard,
}) {
  const [dragX, setDragX] = useState(0);
  const [isDragging, setIsDragging] = useState(false);
  const [exitingDir, setExitingDir] = useState(null); // "left" | "right" | null
  const [failedImages, setFailedImages] = useState({});

  const pointerStartRef = useRef(null);
  const movedRef = useRef(false);

  const total = recommendations.length;
  const safeIndex = Math.max(0, Math.min(activeIndex, total));
  const isAtEnd = safeIndex >= total;

  function triggerAdvance(direction) {
    if (exitingDir) return;
    if (direction === "left" && safeIndex < total) {
      setIsDragging(false);
      setDragX(0);
      setExitingDir("left");
      onChangeIndex(safeIndex + 1);
      setTimeout(() => {
        setExitingDir(null);
      }, 340);
    } else if (direction === "right" && safeIndex > 0) {
      setIsDragging(false);
      setDragX(0);
      setExitingDir("right");
      onChangeIndex(safeIndex - 1);
      setTimeout(() => {
        setExitingDir(null);
      }, 340);
    }
  }

  function handlePointerDown(e) {
    if (exitingDir || isAtEnd) return;
    if (e.target.closest("button")) return;
    pointerStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      time: Date.now(),
    };
    movedRef.current = false;
    setIsDragging(true);
    if (e.currentTarget.setPointerCapture) {
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // ignore if unsupported
      }
    }
  }

  function handlePointerMove(e) {
    if (!isDragging || !pointerStartRef.current) return;
    const dx = e.clientX - pointerStartRef.current.x;
    const dy = e.clientY - pointerStartRef.current.y;
    if (Math.abs(dx) > 7 || Math.abs(dy) > 7) {
      movedRef.current = true;
    }
    const clampedDx = dx > 0 && safeIndex === 0 ? dx * 0.25 : dx;
    setDragX(clampedDx);
  }

  function handlePointerEnd(e, frontRec) {
    if (!pointerStartRef.current) return;
    const dx = e.clientX - pointerStartRef.current.x;
    const dy = e.clientY - pointerStartRef.current.y;
    const elapsed = Math.max(1, Date.now() - pointerStartRef.current.time);
    const velocity = dx / elapsed;

    pointerStartRef.current = null;
    setIsDragging(false);

    if (!movedRef.current && Math.abs(dx) < 8 && Math.abs(dy) < 8) {
      setDragX(0);
      if (frontRec && onSelectCard) {
        onSelectCard(frontRec);
      }
      return;
    }

    if (dx < -85 || (dx < -35 && velocity < -0.45)) {
      triggerAdvance("left");
      return;
    }

    if ((dx > 85 || (dx > 35 && velocity > 0.45)) && safeIndex > 0) {
      triggerAdvance("right");
      return;
    }

    setDragX(0);
  }

  if (total === 0) return null;

  const windowStart = Math.max(0, safeIndex - 2);
  const windowEnd = Math.min(total - 1, safeIndex + 2);
  const windowCards = [];
  for (let idx = windowStart; idx <= windowEnd; idx += 1) {
    windowCards.push({ rec: recommendations[idx], idx, offset: idx - safeIndex });
  }
  // Render far cards first so center (offset === 0) sits crisply on top
  windowCards.sort((a, b) => Math.abs(b.offset) - Math.abs(a.offset));

  return (
    <div
      className="deck-stage-wrap"
      tabIndex={0}
      aria-label="Recommended places card carousel"
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          e.preventDefault();
          if (e.key === "ArrowRight" && safeIndex < total - 1) {
            triggerAdvance("left");
          } else if (e.key === "ArrowLeft" && safeIndex > 0) {
            triggerAdvance("right");
          }
        }
      }}
    >
      <div className="deck-stack-viewport">
        {isAtEnd ? (
          <div className="deck-end-card">
            <span className="deck-end-eyebrow">End of Recommendations</span>
            <h3>You&apos;ve viewed all {total} places</h3>
            <p>Start over to revisit any destination.</p>
            <button
              type="button"
              className="wander-btn-gold"
              onClick={() => onChangeIndex(0)}
            >
              Start Over from #1
            </button>
          </div>
        ) : (
          windowCards.map(({ rec, idx, offset }) => {
            const absOff = Math.abs(offset);
            const isFront = offset === 0;
            const isSide = absOff === 1;
            const venue = rec.venue;
            const media = !failedImages[venue.id] ? resolveVenueMedia(venue) : null;
            const entryLabel = getVerifiedEntryLabel(rec);
            const distLabel = getCalculatedDistanceLabel(rec);
            const crowdLabel = getExpectedCrowdLabel(rec);
            const missingHours = venue.opening_hours?.verification_status !== "verified";
            const statusLabels = [
              ...(Array.isArray(rec.constraint_warnings) ? rec.constraint_warnings : []),
              ...(!entryLabel ? ["Entry price unavailable"] : []),
              ...(missingHours ? ["Opening hours unavailable"] : []),
            ];

            // Match videoo.mp4 centered horizontal card transition:
            // center card = scale 1, adjacent side cards peek on left/right scaled down smoothly along X
            const baseScale = isFront ? 1 : isSide ? 0.89 : 0.79;
            const dragProgress = Math.max(-1, Math.min(1, dragX / 260));
            const dynamicScale = isFront
              ? Math.max(0.9, 1 - Math.abs(dragProgress) * 0.08)
              : isSide && ((offset === 1 && dragX < 0) || (offset === -1 && dragX > 0))
              ? Math.min(1, baseScale + Math.abs(dragProgress) * 0.1)
              : baseScale;
            const baseShiftPct = offset * 66;
            const dragShiftPx = dragX * (isFront ? 0.92 : isSide ? 0.72 : 0.45);
            const cardTransform = `translate3d(calc(${baseShiftPct}% + ${dragShiftPx.toFixed(
              1
            )}px), 0, 0) scale(${dynamicScale.toFixed(3)})`;
            const cardOpacity = isFront ? 1 : isSide ? 0.86 : 0.44;
            const zOrder = isFront ? 30 : isSide ? 20 : 10;

            return (
              <article
                key={venue.id}
                className={`deck-portrait-card minimal-card ${
                  isFront ? "is-front" : "is-behind is-side-peek"
                } ${isDragging ? "is-dragging" : ""}`}
                style={{
                  zIndex: zOrder,
                  transform: cardTransform,
                  opacity: cardOpacity,
                  pointerEvents: isFront || isSide ? "auto" : "none",
                }}
                onClick={
                  isSide
                    ? () => {
                        if (!exitingDir) {
                          onChangeIndex(idx);
                        }
                      }
                    : undefined
                }
                onPointerDown={isFront ? handlePointerDown : undefined}
                onPointerMove={isFront ? handlePointerMove : undefined}
                onPointerUp={
                  isFront ? (e) => handlePointerEnd(e, rec) : undefined
                }
                onPointerCancel={
                  isFront
                    ? () => {
                        pointerStartRef.current = null;
                        setIsDragging(false);
                        setDragX(0);
                      }
                    : undefined
                }
              >
                <div className="deck-card-media tall">
                  {media ? (
                    <>
                      <img
                        src={media.src}
                        alt={media.alt}
                        draggable={false}
                        onError={() =>
                          setFailedImages((prev) => ({
                            ...prev,
                            [venue.id]: true,
                          }))
                        }
                      />
                      {media.isIllustrative && (
                        <span
                          className="deck-illustrative-tag"
                          title={media.caption || "Illustrative scenic landscape photograph"}
                        >
                          Illustrative landscape photo
                        </span>
                      )}
                    </>
                  ) : (
                    <div className="deck-card-fallback-art neutral-placeholder">
                      <span>
                        {venue.geographical_area ||
                          venue.location_details?.state ||
                          "Destination"}
                      </span>
                      <strong>{venue.name}</strong>
                      <small>Verified photograph unavailable</small>
                    </div>
                  )}
                </div>

                <div className="deck-card-body minimal-body">
                  <div className="deck-card-heading">
                    <h3>{venue.name}</h3>
                    {venue.location_details?.state &&
                      venue.location_details.state !== "Karnataka" && (
                        <span className="deck-state-note">
                          {venue.location_details.state}
                        </span>
                      )}
                  </div>

                  {statusLabels.length > 0 && (
                    <div className="deck-constraint-warnings">
                      {statusLabels.map((warnText) => (
                        <span key={warnText} className="deck-warning-pill">
                          {warnText}
                        </span>
                      ))}
                    </div>
                  )}

                  {(entryLabel || distLabel || crowdLabel) && (
                    <div className="deck-minimal-facts">
                      {entryLabel && (
                        <div className="deck-minimal-row">
                          <span>Price</span>
                          <strong>{entryLabel}</strong>
                        </div>
                      )}
                      {distLabel && (
                        <div className="deck-minimal-row">
                          <span>Distance</span>
                          <strong>{distLabel}</strong>
                        </div>
                      )}
                      {crowdLabel && (
                        <div className="deck-minimal-row">
                          <span>Crowd</span>
                          <strong>{crowdLabel}</strong>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="deck-card-footer minimal-footer">
                    <span className="deck-tap-hint">Tap for details</span>
                  </div>
                </div>
              </article>
            );
          })
        )}
      </div>

      <div className="deck-controls-bar">
        <button
          type="button"
          className="deck-nav-btn"
          onClick={() => triggerAdvance("right")}
          disabled={safeIndex === 0 || Boolean(exitingDir)}
          aria-label="Previous recommendation"
        >
          ← Previous
        </button>

        <div className="deck-counter-group">
          <span className="deck-counter-text">
            {isAtEnd ? `${total} of ${total}` : `${safeIndex + 1} of ${total}`}
          </span>
          <span className="deck-swipe-caption">
            Drag left for next
          </span>
        </div>

        <button
          type="button"
          className="deck-nav-btn primary"
          onClick={() =>
            isAtEnd ? onChangeIndex(0) : triggerAdvance("left")
          }
          disabled={Boolean(exitingDir)}
          aria-label={isAtEnd ? "Restart deck" : "Next recommendation"}
        >
          {isAtEnd ? "Restart ↺" : "Next →"}
        </button>
      </div>
    </div>
  );
}
