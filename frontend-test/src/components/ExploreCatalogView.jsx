import React, { useMemo, useRef, useState } from "react";
import { resolveVenueMedia } from "../constants/plannerConfig";
import { formatIstClock } from "../utils/formatters";
import FieldVerificationGrid from "./FieldVerificationGrid";
import LiveCrowdOptInPanel from "./LiveCrowdOptInPanel";

const EXPLORE_CATEGORY_DEFS = [
  {
    key: "all",
    title: "All Destinations",
    subtitle: "Complete verified collection",
    fallbackImg: "/images/hero-wander.jpg",
    fallbackAlt: "Scenic mountain and river landscape",
    tone: "all",
  },
  {
    key: "waterfalls",
    title: "Waterfalls",
    subtitle: "Gokak, Chorla, Jamboti & border falls",
    fallbackImg: "/images/venues/gokak-falls.jpg",
    fallbackAlt: "Gokak Falls waterfall cascade",
    tone: "waterfalls",
  },
  {
    key: "nature",
    title: "Nature & Scenic",
    subtitle: "Dams, reservoirs & wildlife sanctuaries",
    fallbackImg: "/images/venues/navilutirtha-dam.jpg",
    fallbackAlt: "Navilutirtha Renuka Sagara Dam",
    tone: "nature",
  },
  {
    key: "temples",
    title: "Temples & Religious Places",
    subtitle: "Temples, shrines & sacred places",
    fallbackImg: "/images/venues/kamala-basadi.jpg",
    fallbackAlt: "Kamala Basadi Chalukyan Jain temple",
    tone: "temples",
  },
  {
    key: "historical",
    title: "Historical Places",
    subtitle: "Forts, palaces & heritage monuments",
    fallbackImg: "/images/venues/rajhansgad-fort.jpg",
    fallbackAlt: "Rajhansgad Yellur Fort stone bastion",
    tone: "historical",
  },
  {
    key: "cafes",
    title: "Cafes & Restaurants",
    subtitle: "Coffee houses & local dining",
    fallbackImg: null,
    fallbackAlt: null,
    tone: "cafes",
  },
  {
    key: "gaming",
    title: "Gaming & Entertainment",
    subtitle: "PC gaming rigs, console rooms & lounges",
    fallbackImg: null,
    fallbackAlt: null,
    tone: "gaming",
  },
];

function classifyExploreCategory(rec) {
  const venue = rec?.venue || {};
  const placeType = String(venue.place_type || "").toLowerCase();
  const cats = (venue.discovery_categories || []).map((c) => c.toLowerCase());
  const offerings = [
    ...(rec.optional_offerings || []),
    ...(rec.mandatory_offerings || []),
    ...(rec.selected_offerings || []),
    ...(rec.primary_offering ? [rec.primary_offering] : []),
  ];

  // 1. Primary verified place_type determines category cleanly (Temples strictly separated from Historical Forts)
  if (placeType === "waterfall") {
    return "waterfalls";
  }
  if (placeType === "temple" || placeType === "religious_site") {
    return "temples";
  }
  if (placeType === "heritage_site") {
    return "historical";
  }
  if (
    placeType === "viewpoint" ||
    placeType === "lakefront" ||
    placeType === "botanical_garden"
  ) {
    return "nature";
  }
  if (
    placeType === "multi_experience_venue" ||
    placeType === "adventure_park" ||
    cats.some((c) => c.includes("adventure") || c.includes("unique")) ||
    offerings.some((o) =>
      ["pc_gaming", "console_gaming", "sim_racing", "billiards_pool", "arcade"].includes(
        String(o?.offering?.offering_type || "").toLowerCase()
      )
    )
  ) {
    return "gaming";
  }
  if (placeType === "cafe" || placeType === "restaurant" || cats.some((c) => c.includes("food"))) {
    return "cafes";
  }
  // Never inspect description alone for category classification — use name & category labels only
  const nameOnly = String(venue.name || "").toLowerCase();
  if (/(temple|mandir|basadi|basti|church|mosque|masjid|gurudwara|shrine|iskcon|mahadev|siddheshwar|siddeswar|bhoothnath|bhootnath|kapileshwar|yellamma)/.test(nameOnly)) {
    return "temples";
  }
  if (/(fort|palace|monument|mahal|tomb|museum|memorial|gumbaz|castle|ruins)/.test(nameOnly)) {
    return "historical";
  }
  return "nature";
}

function getAllOfferingsForCard(rec) {
  const raw = [
    ...(rec.mandatory_offerings || []),
    ...(rec.selected_offerings || []),
    ...(rec.optional_offerings || []),
    ...(rec.primary_offering ? [rec.primary_offering] : []),
  ];
  const seen = new Set();
  const out = [];
  for (const item of raw) {
    const off = item?.offering;
    if (off?.id && !seen.has(off.id)) {
      seen.add(off.id);
      out.push(off);
    }
  }
  return out;
}

function ExploreDestinationCard({
  rec,
  categoryKey,
  categoryLabel,
  liveVenueAgg = null,
  onOpenDetails,
  animIndex = 0,
  isFocused = true,
  isAdjacent = false,
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const { venue } = rec;
  const media = !imgFailed ? resolveVenueMedia(venue) : null;
  const state = venue.location_details?.state;
  const areaLine =
    venue.geographical_area ||
    venue.location_details?.locality ||
    venue.location;
  const offerings = getAllOfferingsForCard(rec);

  const hasRoad =
    rec.distance_type === "road_routing" && rec.distance_km !== null;
  const arrivalClock = formatIstClock(rec.expected_arrival_at_ist);

  const entryUnit = venue.entry_charge?.pricing_unit;
  const priceText =
    entryUnit === "free"
      ? "Free entry"
      : rec.cost_breakdown?.venue_entry_price_known &&
        rec.cost_breakdown?.venue_entry_per_person_cost !== null
      ? `₹${rec.cost_breakdown.venue_entry_per_person_cost}/person`
      : "Entry price unavailable";

  let hoursShort = "Opening hours unavailable";
  if (venue.opening_hours?.verification_status === "verified") {
    if (rec.published_hours_status === "after_closing" || rec.published_hours_status === "closed_on_day") {
      hoursShort = "Closed at arrival";
    } else if (rec.published_hours_status === "within_published_hours" || rec.published_hours_status === "within_daylight_guidance") {
      hoursShort = "Open at arrival";
    } else if (rec.published_hours_status === "outside_daylight_guidance") {
      hoursShort = "Closing soon / dusk";
    } else {
      hoursShort = "Hours verified";
    }
  }
  const constraintPills = Array.isArray(rec.constraint_warnings)
    ? rec.constraint_warnings
    : [];

  const liveCount = liveVenueAgg?.active_participating_devices ?? 0;
  const mlLevel = rec.belagavi_peak_crowd_prediction?.crowd_level;
  const annualLevel =
    rec.crowd_estimate?.crowd_estimate_status === "annual_reference_only"
      ? rec.crowd_estimate?.crowd_level
      : null;
  const crowdSummary =
    liveCount > 0
      ? `Live opt-in (${liveCount}): ${liveVenueAgg.crowd_density_classification}`
      : mlLevel
      ? `Historical forecast: ${mlLevel}`
      : annualLevel
      ? `Historical annual: ${annualLevel}`
      : "Crowd data unavailable";

  return (
    <article
      className={`exp-dest-card videoo-card-enter ${
        isFocused ? "is-carousel-focus" : isAdjacent ? "is-carousel-near" : "is-carousel-far"
      }`}
      style={{ "--card-stagger": `${Math.min(animIndex, 6) * 38}ms` }}
      onClick={() => onOpenDetails && onOpenDetails(rec)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpenDetails && onOpenDetails(rec);
        }
      }}
      aria-label={`Explore ${venue.name}`}
    >
      <div className="exp-dest-media">
        {media ? (
          <img
            src={media.src}
            alt={media.alt}
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
        ) : (
          <div className={`exp-dest-placeholder tone-${categoryKey}`}>
            <span className="exp-dest-placeholder-cat">{categoryLabel}</span>
            <strong>{venue.name}</strong>
            <small>Verified photograph unavailable</small>
          </div>
        )}
        <div className="exp-dest-media-scrim" aria-hidden="true" />
        <span className="exp-dest-cat-badge">{categoryLabel}</span>
        {media?.isIllustrative && (
          <span
            className="exp-dest-illustrative-badge"
            title={media.caption || "Illustrative scenic landscape photograph"}
          >
            Illustrative landscape photo
          </span>
        )}
        {state && state !== "Karnataka" && (
          <span className="exp-dest-state-badge">{state}</span>
        )}
      </div>

      <div className="exp-dest-body">
        <h4 className="exp-dest-title">{venue.name}</h4>
        <p className="exp-dest-area">{areaLine}</p>

        <div className="exp-dest-facts">
          <span className={`exp-dest-fact ${hasRoad ? "ok" : "muted"}`}>
            {hasRoad
              ? `${rec.distance_km} km road${
                  rec.outbound_travel_minutes ? ` · ~${rec.outbound_travel_minutes} min` : ""
                }${arrivalClock ? ` · ETA ${arrivalClock.replace(" IST", "")}` : ""}`
              : "Route unavailable (set origin above)"}
          </span>
          <span className="exp-dest-fact-row">
            <span>{priceText}</span>
            <span>·</span>
            <span>{hoursShort}</span>
          </span>
          <span className="exp-dest-fact-crowd">{crowdSummary}</span>
        </div>

        {constraintPills.length > 0 && (
          <div className="exp-dest-constraint-pills">
            {constraintPills.map((warn) => (
              <span key={warn} className="exp-dest-warn-chip">
                {warn}
              </span>
            ))}
          </div>
        )}

        <FieldVerificationGrid
          rec={rec}
          liveVenueAgg={liveVenueAgg}
          compact
        />

        {offerings.length > 0 && (
          <div className="exp-dest-offerings-strip">
            {offerings.slice(0, 4).map((off) => (
              <span key={off.id} className="exp-dest-offering-chip">
                {off.name}
              </span>
            ))}
          </div>
        )}

        <div className="exp-dest-footer">
          <span className="exp-dest-action-label">Explore details &amp; route →</span>
        </div>
      </div>
    </article>
  );
}

function ExploreCategoryCarousel({
  categoryKey,
  title,
  count,
  items,
  categoryLabel,
  aggregatesById,
  onOpenDetails,
  onViewAllCategory,
}) {
  const trackRef = useRef(null);
  const [focusedIdx, setFocusedIdx] = useState(0);

  function scrollByCard(dir) {
    if (!trackRef.current) return;
    const cards = trackRef.current.querySelectorAll(".exp-dest-card");
    if (!cards.length) return;
    const nextIdx = Math.max(0, Math.min(cards.length - 1, focusedIdx + dir));
    setFocusedIdx(nextIdx);
    const targetCard = cards[nextIdx];
    const targetLeft =
      targetCard.offsetLeft -
      (trackRef.current.clientWidth - targetCard.offsetWidth) / 2;
    trackRef.current.scrollTo({
      left: Math.max(0, targetLeft),
      behavior: "smooth",
    });
  }

  function handleTrackScroll() {
    const el = trackRef.current;
    if (!el) return;
    const cards = el.querySelectorAll(".exp-dest-card");
    if (!cards.length) return;
    const viewCenter = el.scrollLeft + el.clientWidth / 2;
    let bestIdx = 0;
    let bestDist = Infinity;
    cards.forEach((card, i) => {
      const cardCenter = card.offsetLeft + card.offsetWidth / 2;
      const dist = Math.abs(cardCenter - viewCenter);
      if (dist < bestDist) {
        bestDist = dist;
        bestIdx = i;
      }
    });
    if (bestIdx !== focusedIdx) {
      setFocusedIdx(bestIdx);
    }
  }

  return (
    <section className="exp-shelf" aria-label={title}>
      <div className="exp-shelf-header">
        <div>
          <h3 className="exp-shelf-title">
            {title} <span className="exp-shelf-count">({count})</span>
          </h3>
        </div>
        <div className="exp-shelf-controls">
          {onViewAllCategory && (
            <button
              type="button"
              className="exp-shelf-filter-link"
              onClick={onViewAllCategory}
            >
              View only {title.toLowerCase()} →
            </button>
          )}
          <div className="exp-shelf-arrows">
            <button
              type="button"
              className="exp-arrow-btn"
              onClick={() => scrollByCard(-1)}
              aria-label={`Scroll ${title} left`}
            >
              ←
            </button>
            <button
              type="button"
              className="exp-arrow-btn"
              onClick={() => scrollByCard(1)}
              aria-label={`Scroll ${title} right`}
            >
              →
            </button>
          </div>
        </div>
      </div>

      <div
        ref={trackRef}
        className="exp-shelf-track"
        onScroll={handleTrackScroll}
      >
        {items.map((rec, idx) => (
          <ExploreDestinationCard
            key={rec.venue.id}
            rec={rec}
            categoryKey={categoryKey}
            categoryLabel={categoryLabel}
            liveVenueAgg={aggregatesById?.[rec.venue.id] || null}
            onOpenDetails={onOpenDetails}
            animIndex={idx}
            isFocused={idx === focusedIdx}
            isAdjacent={Math.abs(idx - focusedIdx) === 1}
          />
        ))}
      </div>
    </section>
  );
}

export default function ExploreCatalogView({
  vResponse,
  destinationLabel,
  liveCrowdState = null,
  originLabel = "",
  onApplyOriginInExplore,
  onUseGpsInExplore,
  gpsLoading = false,
  onOpenDetails,
  onOpenExploreModal,
  onSearchDestination,
  onBackHome,
  showMap,
  mapVisible,
  onToggleMap,
  mapElement,
  crowdPredictorElement = null,
}) {
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [quickInput, setQuickInput] = useState(destinationLabel || "Belagavi");
  const [originDraft, setOriginDraft] = useState(originLabel || "");

  const { dedupedItems, buckets, categoryTiles } = useMemo(() => {
    const raw = [
      ...(vResponse?.recommendations || []),
      ...(vResponse?.all_waterfalls_catalogue || []),
    ];
    const seen = new Set();
    const unique = [];
    for (const rec of raw) {
      const vid = rec?.venue?.id;
      if (vid && !seen.has(vid)) {
        seen.add(vid);
        unique.push(rec);
      }
    }

    const grouped = {
      waterfalls: [],
      nature: [],
      temples: [],
      historical: [],
      cafes: [],
      gaming: [],
    };
    for (const rec of unique) {
      const key = classifyExploreCategory(rec);
      grouped[key].push(rec);
    }

    const tiles = EXPLORE_CATEGORY_DEFS.map((def) => {
      const itemsForCat = def.key === "all" ? unique : grouped[def.key] || [];
      let coverImg = def.fallbackImg;
      let coverAlt = def.fallbackAlt;
      if (def.key !== "all" && itemsForCat.length > 0 && !coverImg) {
        for (const item of itemsForCat) {
          const resolved = resolveVenueMedia(item.venue);
          if (resolved?.src) {
            coverImg = resolved.src;
            coverAlt = resolved.alt;
            break;
          }
        }
      }
      return {
        ...def,
        count: itemsForCat.length,
        coverImg,
        coverAlt,
      };
    });

    return { dedupedItems: unique, buckets: grouped, categoryTiles: tiles };
  }, [vResponse]);

  const selectedCategoryDef = selectedCategory
    ? EXPLORE_CATEGORY_DEFS.find((d) => d.key === selectedCategory)
    : null;
  const isIndividualCategory = Boolean(
    selectedCategory && selectedCategory !== "all"
  );
  const filteredItems = isIndividualCategory
    ? buckets[selectedCategory] || []
    : [];

  function handleQuickSearchSubmit(e) {
    e.preventDefault();
    const clean = quickInput.trim();
    if (clean.length >= 2 && onSearchDestination) {
      setSelectedCategory("all");
      onSearchDestination(clean);
    } else if (onOpenExploreModal) {
      onOpenExploreModal();
    }
  }

  function handleCategoryClick(tileKey) {
    setSelectedCategory((prev) => (prev === tileKey ? null : tileKey));
  }

  return (
    <section className="exp-catalog-page" aria-label="Explore Destinations">
      {/* 1. Page Heading */}
      <div className="exp-catalog-hero-bar">
        <div className="exp-catalog-title-col">
          <div className="exp-top-nav-crumbs">
            {onBackHome && (
              <button
                type="button"
                className="btn-outline-subtle"
                onClick={onBackHome}
              >
                ← Home
              </button>
            )}
            <span className="exp-scope-pill">
              {vResponse?.contains_sample_data
                ? "Sample Dataset"
                : `Showing ${dedupedItems.length} destination${
                    dedupedItems.length === 1 ? "" : "s"
                  } · ${destinationLabel || "Belagavi"}`}
            </span>
          </div>

          <h2 className="exp-main-heading">Explore Destinations</h2>
          <p className="exp-main-subtitle">
            Find your next experience around Belagavi and beyond.
          </p>
        </div>

        <div className="exp-catalog-controls-col">
          <form className="exp-quick-search-form" onSubmit={handleQuickSearchSubmit}>
            <input
              type="text"
              value={quickInput}
              onChange={(e) => setQuickInput(e.target.value)}
              placeholder="Belagavi, Mysuru, Goa, Bengaluru..."
              aria-label="Explore another destination"
            />
            <button type="submit" className="wander-btn-gold">
              Explore
            </button>
          </form>

          <button
            type="button"
            className={`btn-outline-subtle ${settingsOpen ? "active" : ""}`}
            aria-expanded={settingsOpen}
            onClick={() => setSettingsOpen((prev) => !prev)}
          >
            Location &amp; Crowd Settings
          </button>

          {liveCrowdState?.sharingActive && (
            <button
              type="button"
              className="btn-outline-subtle live-optin-stop-mini"
              onClick={liveCrowdState.stopSharing}
            >
              ● Sharing Live · Stop
            </button>
          )}

          {showMap && dedupedItems.length > 0 && (
            <button
              type="button"
              className={`btn-outline-subtle ${mapVisible ? "active" : ""}`}
              onClick={onToggleMap}
            >
              {mapVisible ? "Hide Map" : "Show Map"}
            </button>
          )}
        </div>
      </div>

      {settingsOpen && (
        <div className="exp-shared-tools-grid settings-drawer-open">
          {onApplyOriginInExplore && (
            <form
              className="exp-origin-bar"
              onSubmit={(e) => {
                e.preventDefault();
                onApplyOriginInExplore(originDraft);
              }}
            >
              <label htmlFor="exploreOriginInput">
                Starting Location (for Road Distance &amp; ETA):
              </label>
              <div className="exp-origin-inputs">
                <input
                  id="exploreOriginInput"
                  type="text"
                  value={originDraft}
                  onChange={(e) => setOriginDraft(e.target.value)}
                  placeholder="e.g. Tilakwadi, Hindwadi, or use GPS"
                />
                <button type="submit" className="btn-outline-subtle">
                  Apply Locality
                </button>
                {vResponse?.origin_resolution_status !== "user_coordinates" &&
                  onUseGpsInExplore && (
                    <button
                      type="button"
                      className="btn-outline-subtle"
                      onClick={onUseGpsInExplore}
                      disabled={gpsLoading}
                    >
                      {gpsLoading ? "Locating..." : "Refresh Location"}
                    </button>
                  )}
              </div>
              <small className="exp-origin-status">
                {vResponse?.origin_resolution_status === "user_coordinates"
                  ? "Using verified global GPS coordinates for live road distance & ETA."
                  : vResponse?.origin_resolution_status === "geocoded_locality"
                  ? `Pinned global origin: ${vResponse?.request_summary?.location} (road estimates exclude live traffic).`
                  : "Set a specific locality or allow GPS to calculate road distances, ETAs, and arrival opening status."}
              </small>
            </form>
          )}

          {liveCrowdState && !vResponse?.contains_sample_data && (
            <LiveCrowdOptInPanel liveState={liveCrowdState} compact />
          )}
        </div>
      )}

      {/* 2. Six Destination Category Boxes */}
      <div className="exp-category-tiles-strip" role="tablist" aria-label="Destination Categories">
        {categoryTiles.map((tile) => {
          const isActive = selectedCategory === tile.key;
          return (
            <button
              key={tile.key}
              type="button"
              role="tab"
              aria-selected={isActive}
              aria-pressed={isActive}
              className={`exp-category-tile tone-${tile.tone} ${isActive ? "is-active" : ""}`}
              onClick={() => handleCategoryClick(tile.key)}
            >
              {tile.coverImg ? (
                <img
                  src={tile.coverImg}
                  alt={tile.coverAlt || tile.title}
                  className="exp-category-tile-bg"
                />
              ) : (
                <div className={`exp-category-tile-art tone-${tile.tone}`} aria-hidden="true" />
              )}
              <div className="exp-category-tile-veil" aria-hidden="true" />
              <div className="exp-category-tile-content">
                <span className="exp-category-tile-count">
                  {tile.count} {tile.count === 1 ? "place" : "places"}
                </span>
                <strong className="exp-category-tile-title">{tile.title}</strong>
                <small className="exp-category-tile-sub">{tile.subtitle}</small>
              </div>
            </button>
          );
        })}
      </div>

      {/* 3. Selected Individual Category Cards — immediately BELOW category boxes and ABOVE Map */}
      {isIndividualCategory && (
        <div className="exp-filtered-view exp-individual-above-map">
          <div className="exp-filtered-bar">
            <div>
              <h3 className="exp-shelf-title">
                {selectedCategoryDef?.title.toUpperCase()}{" "}
                <span className="exp-shelf-count">({filteredItems.length})</span>
              </h3>
              <p className="exp-filtered-sub">
                {selectedCategoryDef?.subtitle}
              </p>
            </div>
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={() => setSelectedCategory("all")}
            >
              All Destinations ({dedupedItems.length})
            </button>
          </div>

          {filteredItems.length > 0 &&
            (selectedCategory === "waterfalls" ? (
              <ExploreCategoryCarousel
                key={`filtered-carousel-${selectedCategory}-${destinationLabel}`}
                categoryKey={selectedCategory}
                title={selectedCategoryDef?.title.toUpperCase() || "WATERFALLS"}
                count={filteredItems.length}
                items={filteredItems}
                categoryLabel={selectedCategoryDef?.title || "Waterfalls"}
                aggregatesById={liveCrowdState?.aggregatesById}
                onOpenDetails={onOpenDetails}
              />
            ) : (
              <div
                key={`filtered-${selectedCategory}-${destinationLabel}`}
                className="exp-filtered-grid"
              >
                {filteredItems.map((rec, idx) => (
                  <ExploreDestinationCard
                    key={rec.venue.id}
                    rec={rec}
                    categoryKey={selectedCategory}
                    categoryLabel={selectedCategoryDef?.title || "Destination"}
                    liveVenueAgg={liveCrowdState?.aggregatesById?.[rec.venue.id] || null}
                    onOpenDetails={onOpenDetails}
                    animIndex={idx}
                    isFocused
                  />
                ))}
              </div>
            ))}
        </div>
      )}

      {/* 4. Map */}
      {showMap && mapVisible && mapElement && (
        <div className="exp-map-collapsible">{mapElement}</div>
      )}

      {/* 5. Crowd Prediction Section — below the Map, never between category boxes and cards */}
      {crowdPredictorElement}

      {/* 6. All Destinations Cards — strictly BELOW category boxes & BELOW Map */}
      {selectedCategory === "all" && dedupedItems.length > 0 && (
        <div className="exp-shelves-stack">
          {EXPLORE_CATEGORY_DEFS.filter((d) => d.key !== "all").map((catDef) => {
            const catItems = buckets[catDef.key] || [];
            if (catItems.length === 0) return null;
            return (
              <ExploreCategoryCarousel
                key={catDef.key}
                categoryKey={catDef.key}
                title={catDef.title.toUpperCase()}
                count={catItems.length}
                items={catItems}
                categoryLabel={catDef.title}
                aggregatesById={liveCrowdState?.aggregatesById}
                onOpenDetails={onOpenDetails}
                onViewAllCategory={() => setSelectedCategory(catDef.key)}
              />
            );
          })}
        </div>
      )}

      {dedupedItems.length === 0 && (
        <div className="alert empty" style={{ marginTop: "1.25rem" }}>
          <strong>No curated places found for &ldquo;{destinationLabel}&rdquo;.</strong>{" "}
          Try Belagavi, Mysuru, Goa, Bengaluru, Hampi, or Jaipur.
        </div>
      )}
    </section>
  );
}
