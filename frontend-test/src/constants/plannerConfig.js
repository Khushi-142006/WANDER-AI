const LOOPBACK_HOSTS = new Set(["localhost", "127.0.0.1"]);

/**
 * Session cookies are host-only and SameSite=Lax. `localhost` and `127.0.0.1`
 * are different sites, so a page on one will not send a cookie set by the other.
 * When both sides are loopback, use the page hostname and keep the API port.
 */
export function alignLoopbackApiBase(configuredBase, pageHostname) {
  const raw = (configuredBase || "http://localhost:8000").trim().replace(/\/$/, "");
  if (!pageHostname || !LOOPBACK_HOSTS.has(pageHostname)) return raw;
  let url;
  try {
    url = new URL(raw);
  } catch {
    return raw;
  }
  if (!LOOPBACK_HOSTS.has(url.hostname) || url.hostname === pageHostname) {
    return raw;
  }
  url.hostname = pageHostname;
  return url.toString().replace(/\/$/, "");
}

export const API_BASE_URL = alignLoopbackApiBase(
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000",
  typeof window !== "undefined" ? window.location.hostname : ""
);

export const DISCOVERY_CATEGORIES = [
  "Nature & Tourist Places",
  "Food & Cafés",
  "Adventure & Fun",
  "Unique Experiences",
];

// Friendly Visual Interest Cards mapped strictly to existing backend discovery categories & interests
export const VISUAL_INTEREST_OPTIONS = [
  {
    id: "nature",
    label: "Nature",
    subtitle: "Waterfalls & wildlife",
    category: "Nature & Tourist Places",
    interestTags: [],
    image: "/images/venues/godachinmalki-falls.jpg",
  },
  {
    id: "food",
    label: "Food & Cafés",
    subtitle: "Coffee houses & dining",
    category: "Food & Cafés",
    interestTags: [],
    image: null,
  },
  {
    id: "heritage",
    label: "Historical Places",
    subtitle: "Forts, palaces & monuments",
    category: "Nature & Tourist Places",
    interestTags: ["heritage", "fort", "history"],
    image: "/images/venues/rajhansgad-fort.jpg",
  },
  {
    id: "temples",
    label: "Temples & Religious Places",
    subtitle: "Temples, shrines & sacred places",
    category: "Nature & Tourist Places",
    interestTags: ["temple", "pilgrimage"],
    image: "/images/venues/kamala-basadi.jpg",
  },
  {
    id: "adventure",
    label: "Adventure",
    subtitle: "Sim racing & outdoor",
    category: "Adventure & Fun",
    interestTags: [],
    image: null,
  },
  {
    id: "unique",
    label: "Unique Experiences",
    subtitle: "Gaming & lounges",
    category: "Unique Experiences",
    interestTags: [],
    image: null,
  },
];

// Multi-select interest & activity pills for the "What Can I Do Right Now?" planner modal
export const PLANNER_INTEREST_PILLS = [
  { id: "nature", label: "Nature", category: "Nature & Tourist Places", tags: ["nature", "scenic"] },
  { id: "waterfalls", label: "Waterfalls", category: "Nature & Tourist Places", tags: ["waterfall"] },
  { id: "history", label: "History", category: "Nature & Tourist Places", tags: ["heritage", "history", "fort"] },
  { id: "adventure", label: "Adventure", category: "Adventure & Fun", tags: ["trekking", "sim_racing", "gaming"] },
  { id: "food", label: "Food & Cafés", category: "Food & Cafés", tags: ["food", "cafe", "coffee"] },
  { id: "temples", label: "Temples & Religious Places", category: "Nature & Tourist Places", tags: ["temple", "pilgrimage"] },
  { id: "photography", label: "Photography", category: "Nature & Tourist Places", tags: ["scenic", "viewpoint", "hilltop"] },
  { id: "shopping", label: "Shopping", category: null, tags: ["shopping"] },
  { id: "unique", label: "Unique Experiences", category: "Unique Experiences", tags: ["gaming", "esports", "indoor_fun"] },
];

export const PLANNER_DURATION_PRESETS = [
  { minutes: "60", label: "1 hour" },
  { minutes: "120", label: "2 hours" },
  { minutes: "180", label: "3 hours" },
  { minutes: "240", label: "4 hours" },
  { minutes: "480", label: "Full day" },
];

// Featured Belagavi Hero Atlas destinations mapped strictly to verified dataset IDs
export const FEATURED_DESTINATIONS = [
  {
    id: "gokak-falls",
    venueId: "VEN-BGM-GOKAK-FALLS",
    title: "Gokak Falls",
    subtitle: "52m sandstone cataract · Ghataprabha River",
    tag: "Gokak Taluk",
    image: "/images/venues/gokak-falls.jpg",
    alt: "Gokak Falls cascading over the sandstone cliff on the Ghataprabha River",
    visualInterestId: "nature",
    category: "Nature & Tourist Places",
    interestsText: "waterfall",
    minDistanceKm: 80,
    size: "main",
  },
  {
    id: "rajhansgad-fort",
    venueId: "VEN-BGM-RAJHANSGAD-FORT",
    title: "Rajhansgad Fort",
    subtitle: "Hilltop stone ramparts",
    tag: "Yellur · Belagavi",
    image: "/images/venues/rajhansgad-fort.jpg",
    alt: "Hilltop stone bastion and entrance of Rajhansgad Yellur Fort near Belagavi",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "fort",
    minDistanceKm: 25,
    size: "small",
  },
  {
    id: "kamala-basadi",
    venueId: "VEN-BGM-KAMALA-BASADI",
    title: "Kamala Basadi",
    subtitle: "Chalukyan lotus temple",
    tag: "Fort Precinct",
    image: "/images/venues/kamala-basadi.jpg",
    alt: "Chalukyan stone carving at Kamala Basadi inside Belagavi Fort",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "temple, heritage",
    minDistanceKm: 15,
    size: "small",
  },
];

// Curated editorial storytelling spread ("Every place has a story. Find yours.")
export const STORY_DESTINATIONS = [
  {
    id: "story-godachinmalki",
    venueId: "VEN-BGM-GODACHINMALKI-FALLS",
    kicker: "River Gorge · Natural Waterfall",
    title: "Godachinmalki Falls",
    summary:
      "A two-tier waterfall tucked inside the rugged Markandeya valley — explore via road estimates and daylight schedules.",
    image: "/images/venues/godachinmalki-falls.jpg",
    alt: "Godachinmalki two-tier waterfall on the Markandeya River",
    visualInterestId: "nature",
    category: "Nature & Tourist Places",
    interestsText: "waterfall",
    minDistanceKm: 80,
  },
  {
    id: "story-kittur",
    venueId: "VEN-BGM-KITTUR-FORT",
    kicker: "Living Heritage · Kittur Taluk",
    title: "Kittur Fort & Palace",
    summary:
      "Black basalt walls and archaeological museum commemorating Queen Chennamma's 1824 stand.",
    image: "/images/venues/kittur-fort.jpg",
    alt: "Kittur Fort and Palace stone entrance in Belagavi district",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "fort, heritage",
    minDistanceKm: 65,
  },
  {
    id: "story-rajhansgad",
    venueId: "VEN-BGM-RAJHANSGAD-FORT",
    kicker: "Hilltop Bastion · Belagavi Taluk",
    title: "Rajhansgad Yellur Fort",
    summary:
      "Basalt hilltop fortification overlooking the southern plains near Yellur.",
    image: "/images/venues/rajhansgad-fort.jpg",
    alt: "Hilltop stone bastion of Rajhansgad Yellur Fort",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "fort, heritage",
    minDistanceKm: 25,
  },
];

export const LEGACY_CATEGORIES = [
  "Adventure Finder",
  "Themed Experience Finder",
  "Activity Finder",
];

export const BELAGAVI_INTEREST_SUGGESTIONS = [
  "waterfall",
  "fort",
  "heritage",
  "temple",
  "dam",
  "wildlife",
  "coffee",
  "cafe",
  "food",
  "biryani",
  "gaming",
  "ps5",
  "sim_racing",
  "pool",
  "wifi",
];

export const SAMPLE_INTEREST_SUGGESTIONS = [
  "nature",
  "waterfall",
  "coffee",
  "board games",
  "go karting",
  "horse riding",
  "art",
  "pottery",
  "history",
  "food",
  "hiking",
  "kayaking",
  "cycling",
  "indoor",
  "pet friendly",
];

export const BELAGAVI_OFFERING_IDS = [
  { id: "OFF-BGM-GAMEBREW-PC-GAMING", label: "GAMEBREW: PC Gaming (₹90/hr pp)" },
  { id: "OFF-BGM-GAMEBREW-PS5-ROOM", label: "GAMEBREW: PS5 Room (₹150/hr grp)" },
  { id: "OFF-BGM-GAMEBREW-SIM-RACING", label: "GAMEBREW: Sim Racing (₹200/hr pp)" },
  { id: "OFF-BGM-GAMEBREW-POOL-TABLE", label: "GAMEBREW: Pool Table (₹200/hr grp)" },
];

export const SAMPLE_OFFERING_IDS = [
  { id: "OFF-SAMPLE-CAFE-FOOD", label: "OFF-SAMPLE-CAFE-FOOD" },
  { id: "OFF-SAMPLE-CAFE-GAMES", label: "OFF-SAMPLE-CAFE-GAMES" },
  { id: "OFF-SAMPLE-ADV-KART", label: "OFF-SAMPLE-ADV-KART" },
  { id: "OFF-SAMPLE-ADV-HORSE", label: "OFF-SAMPLE-ADV-HORSE" },
  { id: "OFF-SAMPLE-POT-WORKSHOP", label: "OFF-SAMPLE-POT-WORKSHOP" },
  { id: "OFF-SAMPLE-HER-TOUR", label: "OFF-SAMPLE-HER-TOUR" },
  { id: "OFF-SAMPLE-REST-MEAL", label: "OFF-SAMPLE-REST-MEAL" },
];

export const QUICK_DURATION_PRESETS = [
  { minutes: "60", label: "1 hr" },
  { minutes: "120", label: "2 hrs" },
  { minutes: "180", label: "3 hrs" },
  { minutes: "240", label: "4 hrs" },
];

export const ACTIVITY_WORDS_FOR_LOCATION_HINT = [
  "waterfall",
  "waterfalls",
  "coffee",
  "cafe",
  "cafes",
  "gaming",
  "pool",
  "sim racing",
  "pottery",
  "adventure",
  "kayaking",
  "go karting",
  "biryani",
  "food",
];

export const WEATHER_OPTIONS = [
  { value: "", label: "Auto (backend weather service)" },
  { value: "sunny", label: "Sunny" },
  { value: "cloudy", label: "Cloudy" },
  { value: "rainy", label: "Rainy" },
  { value: "windy", label: "Windy" },
  { value: "hot", label: "Hot" },
  { value: "cold", label: "Cold" },
  { value: "any", label: "Any" },
];

export const FACILITY_FIELDS = [
  { key: "pet_friendly", label: "Pet-friendly" },
  { key: "wheelchair_accessible", label: "Wheelchair accessible" },
  { key: "parking_available", label: "Parking available" },
  { key: "wifi_available", label: "Wi-Fi available" },
  { key: "outdoor_seating", label: "Outdoor seating" },
];

export const SCORE_DIMENSION_META = {
  interests: { label: "Interests", max: 30 },
  category: { label: "Category", max: 5 },
  budget_fit: { label: "Budget", max: 15 },
  time_fit: { label: "Time Fit", max: 15 },
  opening_hours: { label: "Opening Hours", max: 10 },
  distance_weather: { label: "Distance & Weather", max: 20 },
  facilities: { label: "Facilities", max: 5 },
};

// Verified local Wikimedia Commons photographs for real Belagavi destinations (zero people, no illustrations)
export const VENUE_MEDIA_MAP = {
  "VEN-BGM-GOKAK-FALLS": {
    src: "/images/venues/gokak-falls.jpg",
    alt: "Gokak Falls cascading over the Ghataprabha sandstone cliff",
    caption: "Gokak Falls · Wikimedia Commons",
  },
  "VEN-BGM-GODACHINMALKI-FALLS": {
    src: "/images/venues/godachinmalki-falls.jpg",
    alt: "Godachinmalki two-tier waterfall on the Markandeya River",
    caption: "Godachinmalki Falls · Wikimedia Commons",
  },
  "VEN-BGM-MH-AMBOLI-FALLS": {
    src: "/images/venues/amboli-falls.jpg",
    alt: "Amboli Main Waterfall rushing over mossy Sahyadri boulders in Maharashtra",
    caption: "Amboli Main Waterfall · Wikimedia Commons (File:Amboli_waterfall_(2).jpg)",
  },
  "VEN-BGM-KAMALA-BASADI": {
    src: "/images/venues/kamala-basadi.jpg",
    alt: "Chalukyan stone carving at Kamala Basadi inside Belagavi Fort",
    caption: "Kamala Basadi · Wikimedia Commons",
  },
  "VEN-BGM-KITTUR-FORT": {
    src: "/images/venues/kittur-fort.jpg",
    alt: "Kittur Fort and Palace stone entrance in Belagavi district",
    caption: "Kittur Fort · Wikimedia Commons",
  },
  "VEN-BGM-RAJHANSGAD-FORT": {
    src: "/images/venues/rajhansgad-fort.jpg",
    alt: "Hilltop stone bastion and entrance of Rajhansgad Yellur Fort near Belagavi",
    caption: "Rajhansgad Yellur Fort · Wikimedia Commons (File:Rajhansgad_belgaum.jpg)",
  },
  "VEN-BGM-NAVILUTIRTHA-DAM": {
    src: "/images/venues/navilutirtha-dam.jpg",
    alt: "Panoramic view of Navilutirtha Renuka Sagara Dam across the Malaprabha River",
    caption: "Navilutirtha Dam · Wikimedia Commons (File:Panoramic_view_of_Navilu_theertha_dam.jpg)",
  },
  // Illustrative realistic landscape photography (people-free Wikimedia Commons Western Ghats / Karnataka / Maharashtra photos)
  "VEN-BGM-CHIKHALE-FALLS": {
    src: "/images/venues/chikhale-falls.jpg",
    alt: "Illustrative Western Ghats mossy forest waterfall over dark rock ledges for Chikhale Waterfall",
    caption: "Illustrative scenic photo · Sahyadri forest cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-SHIMBOLA-FALLS": {
    src: "/images/venues/shimbola-falls.jpg",
    alt: "Illustrative Sahyadri misty mountain escarpment waterfalls for Shimbola Waterfalls",
    caption: "Illustrative scenic photo · Sahyadri cliffside cascades (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-KALASA-FALLS": {
    src: "/images/venues/kalasa-falls.jpg",
    alt: "Illustrative wooded Western Ghats gorge waterfall for Delta Kalasa Waterfalls",
    caption: "Illustrative scenic photo · Western Ghats forest cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-VAJRAPOHA-FALLS": {
    src: "/images/venues/vajrapoha-falls.jpg",
    alt: "Illustrative sheer layered basalt cliff waterfall in wooded gorge for Vajrapoha Falls",
    caption: "Illustrative scenic photo · Western Ghats basalt canyon drop (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-SADAGUNDI-FALLS": {
    src: "/images/venues/sadagundi-falls.jpg",
    alt: "Illustrative rock canyon waterfall plunging into an emerald forest pool for Sādagundi Waterfalls",
    caption: "Illustrative scenic photo · Sahyadri canyon plunge pool (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-CHIGULE-FALLS": {
    src: "/images/venues/chigule-falls.jpg",
    alt: "Illustrative secluded Western Ghats green valley waterfall for Chigule Waterfall",
    caption: "Illustrative scenic photo · Chandgad–Chorla ghat valley cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-BETNE-FALLS": {
    src: "/images/venues/betne-falls.jpg",
    alt: "Illustrative mossy forest rock cascade and clear stream pool for Betne Waterfalls",
    caption: "Illustrative scenic photo · Surla border forest stream (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-AMATE-FALLS": {
    src: "/images/venues/amate-falls.jpg",
    alt: "Illustrative forest woodland waterfall over dark boulders for Amate Waterfalls",
    caption: "Illustrative scenic photo · Woodland granite cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-MH-KITWAD-FALLS": {
    src: "/images/venues/kitwad-falls.jpg",
    alt: "Illustrative stepped rocky woodland waterfall in green hills for Kitwad Waterfalls",
    caption: "Illustrative scenic photo · Stepped forest cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-MH-SUNDI-FALLS": {
    src: "/images/venues/sundi-falls.jpg",
    alt: "Illustrative slender Sahyadri monsoon cliff waterfall down green slopes for Sundi Waterfalls",
    caption: "Illustrative scenic photo · Sahyadri slope cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-MH-TILARI-FALLS": {
    src: "/images/venues/tilari-falls.jpg",
    alt: "Illustrative two-tier Sahyadri escarpment cliff waterfall for Tilari Waterfalls",
    caption: "Illustrative scenic photo · Two-tier Sahyadri escarpment falls (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-SOGAL-FALLS": {
    src: "/images/venues/sogal-falls.jpg",
    alt: "Illustrative sunlit stepped rock waterfall in woodland gorge for Sogal Falls",
    caption: "Illustrative scenic photo · Karnataka woodland rock cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
  "VEN-BGM-VARAVI-FALLS": {
    src: "/images/venues/varavi-falls.jpg",
    alt: "Illustrative multi-step green hillside waterfall for Varavi Siddheshwara Falls",
    caption: "Illustrative scenic photo · Sahyadri hillside cascade (Wikimedia Commons)",
    isIllustrative: true,
  },
};

const INDIA_PHOTO_MATCHERS = [
  {
    keywords: ["mandoli view point", "mandoli viewpoint"],
    src: "/images/venues/mandoli-viewpoint.jpg",
    alt: "Illustrative lush Sahyadri mountain ridge and forested valley viewpoint for Mandoli View Point",
    caption: "Illustrative scenic photo · Western Ghats ridge valley (Wikimedia Commons)",
    isIllustrative: true,
  },
  {
    keywords: ["sunset point"],
    src: "/images/venues/sunset-point.jpg",
    alt: "Illustrative golden sunset glowing over misty Karnataka hilltops and trees for Sunset Point",
    caption: "Illustrative scenic photo · Karnataka hilltop sunset (Wikimedia Commons)",
    isIllustrative: true,
  },
  {
    keywords: ["group of monuments at hampi", "group of monuments, hampi", "virupaksha temple", "vittala temple", "hazara rama temple", "lotus mahal hampi"],
    src: "/images/india/hampi.jpg",
    alt: "Group of Monuments at Hampi, Karnataka",
  },
  {
    keywords: ["gol-gumbaz", "gol gumbaz", "golgumbaz"],
    src: "/images/india/gol-gumbaz.jpg",
    alt: "Gol Gumbaz in Vijayapura, Karnataka",
  },
  {
    keywords: ["jog falls", "gersoppa falls"],
    src: "/images/india/jog-falls.jpg",
    alt: "Jog Falls in Karnataka",
  },
  {
    keywords: ["badami cave", "badami caves", "vaishnava cave, badami", "jaina & vaishnava cave", "pattadakal", "aihole"],
    src: "/images/india/badami-caves.jpg",
    alt: "Badami Cave Temples in Karnataka",
  },
  {
    keywords: ["amber fort", "amer fort", "amber palace"],
    src: "/images/india/amber-fort.jpg",
    alt: "Amber Fort in Jaipur, Rajasthan",
  },
  {
    keywords: ["qutub minar", "qutb minar", "qutub complex"],
    src: "/images/india/qutub-minar.jpg",
    alt: "Qutub Minar in New Delhi, India",
  },
];

export function resolveVenueMedia(venue) {
  if (!venue) return null;
  if (VENUE_MEDIA_MAP[venue.id]) {
    return VENUE_MEDIA_MAP[venue.id];
  }
  // Never match city/locality strings alone — match only specific landmark names
  const nameOnly = (venue.name || "").toLowerCase().trim();
  const match = INDIA_PHOTO_MATCHERS.find((item) =>
    item.keywords.some((kw) => nameOnly.includes(kw))
  );
  if (match) {
    return {
      src: match.src,
      alt: match.alt,
      caption: match.caption || `${venue.name} · Wikimedia Commons`,
      ...(match.isIllustrative ? { isIllustrative: true } : {}),
    };
  }
  return null;
}

export function getLocationHeroShowcase(locationText) {
  const loc = (locationText || "").trim().toLowerCase();

  if (
    !loc ||
    ["belagavi", "belgaum", "tilakwadi", "hindwadi", "sadashiv", "gokak", "kittur", "saundatti", "khanapur"].some((t) =>
      loc.includes(t)
    )
  ) {
    return {
      floatTag: "Ghataprabha Gorge · Belagavi",
      stampTitle: "DAYLIGHT",
      stampSub: "52m Drop",
      lead: FEATURED_DESTINATIONS[0],
      arch: FEATURED_DESTINATIONS[1],
      medallion: FEATURED_DESTINATIONS[2],
    };
  }

  if (loc.includes("jaipur")) {
    return {
      floatTag: "Amber Hilltop · Jaipur, Rajasthan",
      stampTitle: "JAIPUR",
      stampSub: "Rajasthan",
      lead: {
        title: "Amber Fort",
        subtitle: "Hilltop Rajput citadel & Sheesh Mahal",
        tag: "Jaipur Heritage",
        image: "/images/india/amber-fort.jpg",
        alt: "Amber Fort overlooking Maota Lake in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "fort, heritage",
      },
      arch: {
        title: "Qutub Minar",
        subtitle: "73m UNESCO victory tower · Delhi circuit",
        image: "/images/india/qutub-minar.jpg",
        alt: "Qutub Minar in New Delhi",
        locationOverride: "New Delhi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
      medallion: {
        title: "Gol-Gumbaz",
        subtitle: "Karnataka architecture",
        image: "/images/india/gol-gumbaz.jpg",
        alt: "Gol Gumbaz in Vijayapura",
        locationOverride: "Vijayapura",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
    };
  }

  if (loc.includes("delhi") || loc.includes("agra")) {
    return {
      floatTag: "Historic Circuit · North India",
      stampTitle: loc.includes("agra") ? "AGRA" : "DELHI",
      stampSub: "Heritage",
      lead: {
        title: "Qutub Minar",
        subtitle: "73m UNESCO victory tower",
        tag: "New Delhi",
        image: "/images/india/qutub-minar.jpg",
        alt: "Qutub Minar in Delhi",
        locationOverride: "New Delhi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
      arch: {
        title: "Amber Fort",
        subtitle: "16th-century Rajput fort",
        image: "/images/india/amber-fort.jpg",
        alt: "Amber Fort in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "fort, heritage",
      },
      medallion: {
        title: "Hampi",
        subtitle: "UNESCO stone architecture",
        image: "/images/india/hampi.jpg",
        alt: "Hampi monuments",
        locationOverride: "Hampi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
    };
  }

  if (
    ["karnataka", "hampi", "vijayapura", "bijapur", "badami", "bengaluru", "bangalore", "mysuru", "mysore"].some((k) =>
      loc.includes(k)
    )
  ) {
    return {
      floatTag: "Heritage & Falls · Karnataka",
      stampTitle: "KARNATAKA",
      stampSub: "23 Sites",
      lead: {
        title: "Hampi Monuments",
        subtitle: "1.1M+ annual visitors · UNESCO Vijayanagara",
        tag: "ASI Karnataka",
        image: "/images/india/hampi.jpg",
        alt: "Virupaksha Temple gopuram at Hampi, Karnataka",
        locationOverride: "Hampi",
        category: "Nature & Tourist Places",
        interestsText: "heritage, temple",
      },
      arch: {
        title: "Gol-Gumbaz, Vijayapura",
        subtitle: "765K+ annual visits · Whispering Gallery",
        image: "/images/india/gol-gumbaz.jpg",
        alt: "Gol Gumbaz in Vijayapura, Karnataka",
        locationOverride: "Vijayapura",
        category: "Nature & Tourist Places",
        interestsText: "heritage, monument",
      },
      medallion: {
        title: "Jog Falls",
        subtitle: "Sharavathi cascade · Karnataka",
        image: "/images/india/jog-falls.jpg",
        alt: "Jog Falls waterfall in Karnataka",
        locationOverride: "Karnataka",
        category: "Nature & Tourist Places",
        interestsText: "nature, waterfall",
      },
    };
  }

  // Default All-India showcase
  const cityTitle = locationText.trim();
  return {
    floatTag: `All-India Atlas · ${cityTitle}`,
    stampTitle: "INDIA",
    stampSub: "Atlas",
    lead: {
      title: `${cityTitle} Highlights`,
      subtitle: `Explore attractions & crowd map for ${cityTitle}`,
      tag: cityTitle,
      image: "/images/india/qutub-minar.jpg",
      alt: `Architectural landmark view for ${cityTitle}`,
      locationOverride: cityTitle,
      category: "Nature & Tourist Places",
      interestsText: "",
    },
    arch: {
      title: "Hampi, Karnataka",
      subtitle: "UNESCO ruins & temple circuit",
      image: "/images/india/hampi.jpg",
      alt: "Hampi monuments in Karnataka",
      locationOverride: "Hampi",
      category: "Nature & Tourist Places",
      interestsText: "heritage",
    },
    medallion: {
      title: "Amber Fort, Jaipur",
      subtitle: "Rajasthan heritage fortress",
      image: "/images/india/amber-fort.jpg",
      alt: "Amber Fort in Jaipur",
      locationOverride: "Jaipur",
      category: "Nature & Tourist Places",
      interestsText: "fort",
    },
  };
}

export function getLocationStoryArchive(locationText) {
  const loc = (locationText || "").trim().toLowerCase();

  if (
    !loc ||
    ["belagavi", "belgaum", "tilakwadi", "hindwadi", "sadashiv", "gokak", "kittur", "saundatti", "khanapur"].some((t) =>
      loc.includes(t)
    )
  ) {
    return {
      archiveKicker: "FIELD NOTES · BELAGAVI ARCHIVE",
      archiveAside:
        "Curated across gorges, basalt forts, hilltop shrines, and neighbourhood hangouts — every destination carries verified provenance.",
      middleLinkLabel: "Inspect fort & hours →",
      stories: STORY_DESTINATIONS,
    };
  }

  if (
    ["karnataka", "hampi", "vijayapura", "bijapur", "badami", "bengaluru", "bangalore", "mysuru", "mysore"].some((k) =>
      loc.includes(k)
    )
  ) {
    return {
      archiveKicker: "FIELD NOTES · KARNATAKA ARCHIVE",
      archiveAside:
        "Curated across Badami rock-cut caves, Mysore heritage palaces, Western Ghats waterfalls, and ASI Karnataka monuments.",
      middleLinkLabel: "Explore place & crowd →",
      stories: [
        {
          id: "story-ka-badami",
          kicker: "Rock-Cut Heritage · Bagalkot",
          title: "Badami Cave Temples",
          summary:
            "6th-century Chalukyan sandstone caves overlooking Agastya Lake — 488,955 official ASI visits in FY2025-26.",
          image: "/images/india/badami-caves.jpg",
          alt: "Badami Cave Temples carved into red sandstone cliffs in Karnataka",
          locationOverride: "Badami",
          category: "Nature & Tourist Places",
          interestsText: "heritage, temple",
        },
        {
          id: "story-ka-mysore",
          kicker: "Royal Precinct · Mysuru",
          title: "Mysore Palace",
          summary:
            "Indo-Saracenic landmark in Mysuru — explore nearby Keshav Temple (Somnathpur) and heritage landmarks with crowd estimates.",
          image: "/images/india/mysore-palace.jpg",
          alt: "Mysore Palace illuminated in Mysuru, Karnataka",
          locationOverride: "Mysuru",
          category: "Nature & Tourist Places",
          interestsText: "heritage, palace",
        },
        {
          id: "story-ka-jog",
          kicker: "Western Ghats · Shivamogga",
          title: "Jog Falls",
          summary: "Sharavathi River plunge cascade inside lush forested cliffs.",
          image: "/images/india/jog-falls.jpg",
          alt: "Jog Falls in Karnataka",
          locationOverride: "Karnataka",
          category: "Nature & Tourist Places",
          interestsText: "waterfall, nature",
        },
      ],
    };
  }

  if (loc.includes("jaipur")) {
    return {
      archiveKicker: "FIELD NOTES · JAIPUR ARCHIVE",
      archiveAside:
        "Curated across Rajput hill forts and heritage architecture in Jaipur.",
      middleLinkLabel: "Explore place & crowd →",
      stories: [
        {
          id: "story-jpr-amber",
          kicker: "Hilltop Citadel · Amer",
          title: "Amber Fort",
          summary:
            "16th-century Rajput fort and marble pavilions overlooking Maota Lake in Jaipur.",
          image: "/images/india/amber-fort.jpg",
          alt: "Amber Fort in Jaipur, Rajasthan",
          locationOverride: "Jaipur",
          category: "Nature & Tourist Places",
          interestsText: "fort, heritage",
        },
        {
          id: "story-jpr-gol",
          kicker: "Historic Architecture · Karnataka",
          title: "Gol Gumbaz",
          summary: "Explore monumental Adil Shahi stone architecture.",
          image: "/images/india/gol-gumbaz.jpg",
          alt: "Gol Gumbaz in Vijayapura",
          locationOverride: "Vijayapura",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
        {
          id: "story-jpr-qutub",
          kicker: "UNESCO Complex · Delhi",
          title: "Qutub Minar",
          summary: "73-metre fluted sandstone tower in Mehrauli.",
          image: "/images/india/qutub-minar.jpg",
          alt: "Qutub Minar in New Delhi",
          locationOverride: "New Delhi",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
      ],
    };
  }

  const cityTitle = locationText.trim();
  return {
    archiveKicker: `FIELD NOTES · ${cityTitle.toUpperCase()} & INDIA ARCHIVE`,
    archiveAside: `Curated landmarks, nature spots, and crowd intelligence across ${cityTitle} and India.`,
    middleLinkLabel: "Explore place & crowd →",
    stories: [
      {
        id: "story-in-qutub",
        kicker: "Historic Complex · New Delhi",
        title: "Qutub Minar",
        summary: "73-metre fluted sandstone victory tower and surrounding historic complex.",
        image: "/images/india/qutub-minar.jpg",
        alt: "Qutub Minar in New Delhi",
        locationOverride: "New Delhi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
      {
        id: "story-in-hampi",
        kicker: "UNESCO Heritage · Karnataka",
        title: "Group of Monuments, Hampi",
        summary: "1.1M+ official annual ASI visits across Hampi's Vijayanagara stone temples.",
        image: "/images/india/hampi.jpg",
        alt: "Hampi monuments in Karnataka",
        locationOverride: "Hampi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
      {
        id: "story-in-jaipur",
        kicker: "Pink City · Rajasthan",
        title: "Amber Fort, Jaipur",
        summary: "Explore Rajasthan's hilltop forts and palaces.",
        image: "/images/india/amber-fort.jpg",
        alt: "Amber Fort in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "fort",
      },
    ],
  };
}
