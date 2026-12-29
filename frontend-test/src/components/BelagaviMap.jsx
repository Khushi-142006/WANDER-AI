import React, { useEffect, useRef } from "react";
import L from "leaflet";
import { HeatLayer } from "leaflet.heat";
import "leaflet/dist/leaflet.css";

const CROWD_DOT_COLORS = {
  Low: "#22c55e",
  Moderate: "#eab308",
  High: "#f97316",
  "Very High": "#ef4444",
};

function createPinIcon(variant, labelText, crowdLevel) {
  const crowdColor = CROWD_DOT_COLORS[crowdLevel];
  const borderStyle = crowdColor
    ? `box-shadow: 0 0 0 3px ${crowdColor}, 0 2px 6px rgba(0,0,0,0.28);`
    : "";
  return L.divIcon({
    className: "wander-map-pin-wrap",
    html: `<div class="wander-pin ${variant}" style="${borderStyle}"><span>${labelText}</span></div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -14],
  });
}

function escapeHtml(text) {
  return String(text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export default function BelagaviMap({
  recommendations,
  heatmapPoints = [],
  originCoordinates,
  originResolutionStatus,
  originLabel,
  selectedVenueId,
  activeRouteGeometry = null,
  onSelectVenue,
  onJumpToVenue,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);
  const heatLayerRef = useRef(null);

  const mappedRecs = (recommendations || []).filter(
    (rec) =>
      rec.venue?.coordinates &&
      typeof rec.venue.coordinates.latitude === "number" &&
      typeof rec.venue.coordinates.longitude === "number"
  );
  const unmappedVenues = (recommendations || []).filter(
    (rec) =>
      !rec.venue?.coordinates ||
      typeof rec.venue.coordinates.latitude !== "number"
  );

  // Show user/origin marker when GPS permission granted OR backend geocoded a Belagavi locality
  const showOriginPin =
    originCoordinates &&
    typeof originCoordinates.latitude === "number" &&
    typeof originCoordinates.longitude === "number" &&
    (originResolutionStatus === "user_coordinates" ||
      originResolutionStatus === "geocoded_locality");

  const selectedRec =
    mappedRecs.find((r) => r.venue.id === selectedVenueId) || null;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [15.86, 74.52],
      zoom: 11,
      scrollWheelZoom: false,
    });

    // Standard OpenStreetMap public tiles (no API key required)
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      if (heatLayerRef.current) {
        map.removeLayer(heatLayerRef.current);
        heatLayerRef.current = null;
      }
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (!heatLayerRef.current) {
      heatLayerRef.current = new HeatLayer(heatmapPoints || [], {
        radius: 36,
        blur: 24,
        maxZoom: 14,
        max: 1.0,
        minOpacity: 0.4,
        gradient: {
          0.25: "#22c55e",
          0.5: "#eab308",
          0.75: "#f97316",
          1.0: "#ef4444",
        },
      }).addTo(map);
    } else {
      heatLayerRef.current.setLatLngs(heatmapPoints || []);
      if (typeof heatLayerRef.current.redraw === "function") {
        heatLayerRef.current.redraw();
      }
    }
  }, [heatmapPoints]);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const boundsPoints = [];

    if (showOriginPin) {
      const originLatLng = [
        originCoordinates.latitude,
        originCoordinates.longitude,
      ];
      boundsPoints.push(originLatLng);
      const originMarker = L.marker(originLatLng, {
        icon: createPinIcon(
          "origin",
          originResolutionStatus === "user_coordinates" ? "GPS" : "YOU"
        ),
        zIndexOffset: 500,
      });
      const originDesc =
        originResolutionStatus === "user_coordinates"
          ? "Your Browser GPS location"
          : `Starting area (${escapeHtml(originLabel)})`;
      originMarker.bindPopup(
        `<strong>${originDesc}</strong><br/><span>${originCoordinates.latitude.toFixed(
          4
        )}, ${originCoordinates.longitude.toFixed(4)}</span>`
      );
      originMarker.addTo(group);
    }

    mappedRecs.forEach((rec, idx) => {
      const { venue } = rec;
      const latlng = [venue.coordinates.latitude, venue.coordinates.longitude];
      boundsPoints.push(latlng);
      const isSelected = venue.id === selectedVenueId;
      const variant = isSelected
        ? "selected"
        : rec.interest_match_type === "general_fallback"
        ? "fallback"
        : "match";

      const marker = L.marker(latlng, {
        icon: createPinIcon(variant, String(idx + 1), rec.crowd_estimate?.crowd_level),
        zIndexOffset: isSelected ? 400 : 100,
      });

      const distLine =
        rec.distance_type === "road_routing" && rec.distance_km !== null
          ? `${rec.distance_km} km road (~${rec.outbound_travel_minutes ?? "?"} min estimate, not live traffic)`
          : rec.distance_km !== null
          ? `~${rec.distance_km} km straight-line approx.`
          : "Add a locality or GPS for road estimates";

      const crowdLine = rec.crowd_estimate
        ? rec.crowd_estimate.annual_visitors !== null &&
          rec.crowd_estimate.annual_visitors !== undefined
          ? `Crowd: ${rec.crowd_estimate.crowd_level} (${rec.crowd_estimate.annual_visitors.toLocaleString()} visits · ${rec.crowd_estimate.year} annual ref.)`
          : rec.crowd_estimate.crowd_estimate_status === "synthetic_test"
          ? `Crowd: ${rec.crowd_estimate.crowd_level} (synthetic_test · not real data)`
          : "Crowd: Insufficient data"
        : "";

      marker.bindPopup(
        `<div class="map-popup">
          <strong>${escapeHtml(venue.name)}</strong>
          <div>${escapeHtml(venue.place_type.replaceAll("_", " "))}</div>
          <div style="margin-top:4px;font-size:12px;">${escapeHtml(distLine)}</div>
          ${
            crowdLine
              ? `<div style="margin-top:3px;font-size:12px;"><strong>${escapeHtml(crowdLine)}</strong></div>`
              : ""
          }
        </div>`
      );
      marker.on("click", () => {
        onSelectVenue(venue.id, { fromMap: true });
      });
      marker.addTo(group);
      if (isSelected) {
        marker.openPopup();
      }
    });

    const resolvedRouteGeom =
      Array.isArray(activeRouteGeometry) && activeRouteGeometry.length >= 2
        ? activeRouteGeometry
        : Array.isArray(selectedRec?.outbound_route_geometry) &&
          selectedRec.outbound_route_geometry.length >= 2
        ? selectedRec.outbound_route_geometry
        : null;

    if (resolvedRouteGeom) {
      const roadLine = L.polyline(resolvedRouteGeom, {
        color: "#0A1680",
        weight: 5,
        opacity: 0.9,
        lineJoin: "round",
      });
      roadLine.addTo(group);
      resolvedRouteGeom.forEach((pt) => boundsPoints.push(pt));
    } else if (showOriginPin && selectedRec) {
      // Straight dashed pin-to-pin reference only when road geometry is unavailable
      const line = L.polyline(
        [
          [originCoordinates.latitude, originCoordinates.longitude],
          [
            selectedRec.venue.coordinates.latitude,
            selectedRec.venue.coordinates.longitude,
          ],
        ],
        {
          color: "#F1B94C",
          weight: 2.25,
          dashArray: "6 6",
          opacity: 0.85,
        }
      );
      line.addTo(group);
    }

    if (boundsPoints.length > 0) {
      const bounds = L.latLngBounds(boundsPoints);
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
    }
  }, [
    recommendations,
    originCoordinates,
    originResolutionStatus,
    originLabel,
    selectedVenueId,
    activeRouteGeometry,
  ]);

  return (
    <aside
      id="results-map-panel"
      className="map-card"
      aria-label="Interactive Belagavi map"
    >
      <div className="map-card-header">
        <div>
          <h3>
            {heatmapPoints.length > 0
              ? "Crowd Prediction Heatmap & Locations"
              : "Verified Map Locations"}
          </h3>
          <span>
            {mappedRecs.length}{" "}
            {mappedRecs.length === 1 ? "destination pinned" : "destinations pinned"}
            {showOriginPin ? " + your starting spot" : ""}
          </span>
        </div>
        <div className="map-legend">
          <span className="legend-dot match" /> Match
          <span className="legend-dot fallback" /> Other
          {showOriginPin && (
            <>
              <span className="legend-dot origin" /> Origin
            </>
          )}
          {heatmapPoints.length > 0 && (
            <>
              <span className="legend-dot" style={{ background: "#22c55e" }} /> Low
              <span className="legend-dot" style={{ background: "#eab308" }} /> Mod
              <span className="legend-dot" style={{ background: "#f97316" }} /> High
              <span className="legend-dot" style={{ background: "#ef4444" }} /> Very High
            </>
          )}
        </div>
      </div>

      <div ref={containerRef} className="leaflet-canvas" />

      <div className="map-card-footer">
        {selectedRec ? (
          <div className="map-selected-info">
            <div className="map-selected-head">
              <strong>{selectedRec.venue.name}</strong>
              {onJumpToVenue && (
                <button
                  type="button"
                  className="text-link-btn compact"
                  onClick={() => onJumpToVenue(selectedRec.venue.id)}
                >
                  Jump to card ↓
                </button>
              )}
            </div>
            <span>
              {selectedRec.distance_type === "road_routing" &&
              selectedRec.distance_km !== null
                ? `Approx. ${selectedRec.outbound_distance_km} km drive (~${selectedRec.outbound_travel_minutes} min outbound · ${selectedRec.total_round_trip_distance_km} km round-trip). Route estimates only, not live traffic. Dashed line links pins directly.`
                : "Road estimates unavailable. Enter a specific Belagavi locality or enable Browser GPS to calculate available road estimates."}
            </span>
          </div>
        ) : (
          <span>
            Select any pin on the map or &ldquo;Locate on Map&rdquo; on a card to
            highlight it here.
          </span>
        )}
      </div>

      {unmappedVenues.length > 0 && (
        <div className="map-unmapped-box">
          <div className="map-unmapped-title">
            Without verified map coordinates ({unmappedVenues.length})
          </div>
          <p className="map-unmapped-desc">
            Verified coordinates are not yet available for these places, so they
            are shown here separately and excluded from map pins and road
            estimates:
          </p>
          <div className="map-unmapped-list">
            {unmappedVenues.map((r) => (
              <button
                key={r.venue.id}
                type="button"
                className="unmapped-chip"
                onClick={() => onJumpToVenue && onJumpToVenue(r.venue.id)}
              >
                {r.venue.name}
              </button>
            ))}
          </div>
        </div>
      )}
    </aside>
  );
}
