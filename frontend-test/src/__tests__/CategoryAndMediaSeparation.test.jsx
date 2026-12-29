import "@testing-library/jest-dom/vitest";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import ExploreCatalogView from "../components/ExploreCatalogView";
import ResultsSection from "../components/ResultsSection";
import { VENUE_MEDIA_MAP, resolveVenueMedia } from "../constants/plannerConfig";

vi.mock("../components/BelagaviMap", () => ({
  default: () => <div data-testid="mock-map">Map</div>,
}));

afterEach(() => {
  cleanup();
});

function buildRec(id, name, placeType, interestMatchType = "direct_match") {
  return {
    venue: {
      id,
      name,
      place_type: placeType,
      discovery_categories: ["Nature & Tourist Places"],
      description: `${name} destination`,
      location: "Belagavi, Karnataka",
      location_details: { state: "Karnataka", district: "Belagavi" },
      geographical_area: "Belagavi",
      coordinates: { latitude: 15.85, longitude: 74.50, is_verified: true },
      entry_charge: { pricing_unit: "free", verification_status: "verified" },
      opening_hours: { schedule_text: "06:00-18:00", verification_status: "verified" },
    },
    cost_breakdown: {
      venue_entry_price_known: true,
      venue_entry_per_person_cost: "0.00",
      venue_entry_group_cost: "0.00",
      total_group_cost: "0.00",
      total_per_person_cost: "0.00",
      has_unknown_price_component: false,
      is_final_total_confirmed: true,
    },
    distance_km: 12.0,
    distance_type: "road_routing",
    outbound_distance_km: 12.0,
    outbound_travel_minutes: 20,
    published_hours_status: "within_published_hours",
    interest_match_type: interestMatchType,
    constraint_warnings: [],
    suitability_reasons: ["Verified match"],
  };
}

describe("Waterfalls vs Nature & Scenic separation & realistic photographic media", () => {
  it("maps every dataset waterfall and viewpoint to a unique, existing JPEG photo with accurate illustrative flags", () => {
    for (const entry of Object.values(VENUE_MEDIA_MAP)) {
      expect(entry.src).not.toMatch(/\.svg$/i);
    }

    const datasetPath = path.resolve(
      process.cwd(),
      "../backend/data/belagavi_venues_offerings.json"
    );
    const dataset = JSON.parse(fs.readFileSync(datasetPath, "utf-8"));
    const venues = Array.isArray(dataset) ? dataset : dataset.venues || [];
    const waterfallVenues = venues.filter(
      (v) => v.id?.includes("FALLS") || /waterfall|falls/i.test(v.name || "")
    );
    expect(waterfallVenues).toHaveLength(16);

    const seenSrcs = new Set();
    for (const wf of waterfallVenues) {
      const media = resolveVenueMedia(wf);
      expect(media, `Missing media for ${wf.id}`).not.toBeNull();
      expect(media.src).toMatch(/^\/images\/venues\/.+\.jpg$/);
      expect(seenSrcs.has(media.src), `Duplicate image ${media.src} for ${wf.id}`).toBe(false);
      seenSrcs.add(media.src);

      const diskPath = path.resolve(process.cwd(), "public", media.src.replace(/^\//, ""));
      expect(fs.existsSync(diskPath), `Missing image file on disk: ${diskPath}`).toBe(true);
      expect(fs.statSync(diskPath).size).toBeGreaterThan(10000);
    }

    // Authentic vs illustrative labelling
    expect(resolveVenueMedia({ id: "VEN-BGM-GOKAK-FALLS", name: "Gokak Falls" })?.isIllustrative).toBeFalsy();
    expect(resolveVenueMedia({ id: "VEN-BGM-GODACHINMALKI-FALLS", name: "Godachinamalki Falls" })?.isIllustrative).toBeFalsy();
    expect(resolveVenueMedia({ id: "VEN-BGM-MH-AMBOLI-FALLS", name: "Amboli Main Waterfall" })?.isIllustrative).toBeFalsy();
    expect(resolveVenueMedia({ id: "VEN-BGM-VAJRAPOHA-FALLS", name: "Vajrapoha Falls" })?.isIllustrative).toBe(true);

    // Mandoli View Point & Sunset Point map to distinct scenic JPEGs marked illustrative
    const mandoliMedia = resolveVenueMedia({ id: "OSM-MANDOLI", name: "Mandoli View Point" });
    const sunsetMedia = resolveVenueMedia({ id: "OSM-SUNSET", name: "Sunset Point, Belagavi" });
    expect(mandoliMedia?.src).toBe("/images/venues/mandoli-viewpoint.jpg");
    expect(mandoliMedia?.isIllustrative).toBe(true);
    expect(sunsetMedia?.src).toBe("/images/venues/sunset-point.jpg");
    expect(sunsetMedia?.isIllustrative).toBe(true);
    expect(
      fs.existsSync(path.resolve(process.cwd(), "public/images/venues/mandoli-viewpoint.jpg"))
    ).toBe(true);
    expect(
      fs.existsSync(path.resolve(process.cwd(), "public/images/venues/sunset-point.jpg"))
    ).toBe(true);

    // Unmatched arbitrary places still cleanly return null rather than unrelated city-level photos
    expect(resolveVenueMedia({ id: "OSM-RAND", name: "Unspecified Plaza, Belagavi" })).toBeNull();
  });

  it("Explore Destinations strictly separates Waterfalls from Nature & Scenic viewpoints", () => {
    const gokak = buildRec("VEN-BGM-GOKAK-FALLS", "Gokak Falls", "waterfall");
    const godach = buildRec("VEN-BGM-GODACHINMALKI-FALLS", "Godachinamalki Falls", "waterfall");
    const vajra = buildRec("VEN-BGM-VAJRAPOHA-FALLS", "Vajrapoha Falls", "waterfall");
    const mandoli = buildRec("VEN-MANDOLI", "Mandoli View Point", "viewpoint");
    const sunset = buildRec("VEN-SUNSET", "Sunset Point, Belagavi", "viewpoint");

    render(
      <ExploreCatalogView
        vResponse={{
          recommendations: [gokak, godach, mandoli, sunset],
          all_waterfalls_catalogue: [gokak, godach, vajra],
          excluded_interest_matches: [],
          extended_interest_matches: [],
        }}
        destinationLabel="Belagavi"
      />
    );

    // Category tabs show exact separated counts: 3 waterfalls, 2 Nature & Scenic viewpoints
    expect(screen.getByRole("tab", { name: /3 places.*Waterfalls/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /2 places.*Nature & Scenic/i })).toBeInTheDocument();

    // Selecting Waterfalls shows ONLY waterfalls (no Mandoli View Point or Sunset Point)
    fireEvent.click(screen.getByRole("tab", { name: /Waterfalls/i }));
    expect(screen.getByRole("button", { name: "Explore Gokak Falls" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Explore Godachinamalki Falls" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Explore Vajrapoha Falls" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Mandoli View Point" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Sunset Point, Belagavi" })).not.toBeInTheDocument();

    // Selecting Nature & Scenic shows ONLY viewpoints (no waterfalls)
    fireEvent.click(screen.getByRole("tab", { name: /Nature & Scenic/i }));
    expect(screen.getByRole("button", { name: "Explore Mandoli View Point" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Explore Sunset Point, Belagavi" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Gokak Falls" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Vajrapoha Falls" })).not.toBeInTheDocument();
  });

  it("What Can I Do Right Now? does not force Nature/Scenic searches into Waterfall-only mode", () => {
    const mandoli = buildRec("VEN-MANDOLI", "Mandoli View Point", "viewpoint");
    const sunset = buildRec("VEN-SUNSET", "Sunset Point, Belagavi", "viewpoint");
    const gokak = buildRec("VEN-BGM-GOKAK-FALLS", "Gokak Falls", "waterfall");

    render(
      <ResultsSection
        resultsMode="planner"
        vResponse={{
          request_summary: {
            location: "Belagavi",
            interests: ["Nature"],
            max_distance_km: 30,
          },
          recommendations: [mandoli, sunset, gokak],
          all_waterfalls_catalogue: [gokak],
          excluded_interest_matches: [],
          extended_interest_matches: [],
          total_matches: 3,
        }}
        savedVenueIds={new Set()}
        onSelectVenueId={() => {}}
      />
    );

    expect(screen.getByRole("heading", { name: "Mandoli View Point" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Sunset Point, Belagavi" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /ALL WATERFALLS/i })).not.toBeInTheDocument();
  });

  it("Explore Destinations strictly separates Temples & Religious Places from Historical Places with exact counts", () => {
    const iskcon = buildRec("VEN-BGM-ISKCON-TEMPLE", "ISKCON Temple (Sri Sri Radha Gokulananda Mandir)", "temple");
    const mahadev = buildRec("VEN-BGM-MILITARY-MAHADEV-TEMPLE", "Military Mahadev Temple", "temple");
    const bhoothnath = buildRec("VEN-BGM-BHOOTHNATH-TEMPLE", "Bhoothnath Temple", "temple");
    const siddeswar = buildRec("VEN-BGM-SIDDHESHWAR-TEMPLE", "Siddeswar Temple", "temple");
    const kamala = buildRec("VEN-BGM-KAMALA-BASADI", "Kamala Basadi", "temple");
    const belagaviFort = buildRec("VEN-BGM-BELAGAVI-FORT", "Belagavi Fort", "heritage_site");
    const rajhansgad = buildRec("VEN-BGM-RAJHANSGAD-FORT", "Rajhansgad Yellur Fort", "heritage_site");
    // Ensure description mentioning "temple" does not reclassify a fort
    rajhansgad.venue.description = "Hilltop historical fort near Yellur with Siddheshwar temple heritage.";

    render(
      <ExploreCatalogView
        vResponse={{
          recommendations: [iskcon, mahadev, bhoothnath, siddeswar, kamala, belagaviFort, rajhansgad],
          all_waterfalls_catalogue: [],
          excluded_interest_matches: [],
          extended_interest_matches: [],
        }}
        destinationLabel="Belagavi"
      />
    );

    expect(screen.getByRole("tab", { name: /7 places.*All Destinations/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /5 places.*Temples & Religious Places/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /2 places.*Historical Places/i })).toBeInTheDocument();

    // Selecting Temples & Religious Places shows ONLY temples (no forts)
    fireEvent.click(screen.getByRole("tab", { name: /Temples & Religious Places/i }));
    expect(screen.getAllByRole("button", { name: /Explore ISKCON Temple/i })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Explore Military Mahadev Temple" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Explore Bhoothnath Temple" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Explore Siddeswar Temple" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Explore Kamala Basadi" })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Explore Belagavi Fort" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Rajhansgad Yellur Fort" })).not.toBeInTheDocument();

    // Selecting Historical Places shows ONLY forts (no temples)
    fireEvent.click(screen.getByRole("tab", { name: /Historical Places/i }));
    expect(screen.getAllByRole("button", { name: "Explore Belagavi Fort" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Explore Rajhansgad Yellur Fort" })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /Explore ISKCON Temple/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Explore Kamala Basadi" })).not.toBeInTheDocument();
  });
});
