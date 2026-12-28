export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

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
    label: "History & Heritage",
    subtitle: "Forts & temples",
    category: "Nature & Tourist Places",
    interestTags: ["heritage", "fort", "temple"],
    image: "/images/venues/belagavi-fort.jpg",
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
    id: "belagavi-fort",
    venueId: "VEN-BGM-BELAGAVI-FORT",
    title: "Belagavi Fort",
    subtitle: "Historic stone ramparts",
    tag: "Belagavi City",
    image: "/images/venues/belagavi-fort.jpg",
    alt: "Historic stone gateway of Belagavi Fort",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "fort",
    minDistanceKm: 15,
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
    id: "story-yellamma",
    venueId: "VEN-BGM-YELLAMMA-TEMPLE",
    kicker: "Hilltop Precinct · Saundatti",
    title: "Saundatti Yellamma Temple",
    summary:
      "Historic hilltop shrine on Siddhachal Parvat overlooking the Malaprabha basin.",
    image: "/images/venues/yellamma-temple.jpg",
    alt: "Shri Yellamma Devi Temple complex at Saundatti hill",
    visualInterestId: "heritage",
    category: "Nature & Tourist Places",
    interestsText: "temple, heritage",
    minDistanceKm: 95,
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

// Verified local Wikimedia Commons photographs for Belagavi landmarks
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
  "VEN-BGM-BELAGAVI-FORT": {
    src: "/images/venues/belagavi-fort.jpg",
    alt: "Historic Belagavi Fort stone gate and ramparts",
    caption: "Belagavi Fort · Wikimedia Commons",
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
  "VEN-BGM-YELLAMMA-TEMPLE": {
    src: "/images/venues/yellamma-temple.jpg",
    alt: "Shri Yellamma Devi Temple complex at Saundatti hill",
    caption: "Saundatti Yellamma Temple · Wikimedia Commons",
  },
};

const INDIA_PHOTO_MATCHERS = [
  { keywords: ["hampi", "virupaksha"], src: "/images/india/hampi.jpg", alt: "Group of Monuments at Hampi, Karnataka" },
  { keywords: ["gol-gumbaz", "gol gumbaz", "vijayapura", "bijapur"], src: "/images/india/gol-gumbaz.jpg", alt: "Gol Gumbaz in Vijayapura, Karnataka" },
  { keywords: ["jog falls"], src: "/images/india/jog-falls.jpg", alt: "Jog Falls in Karnataka" },
  { keywords: ["mysore", "mysuru", "somnathpur", "keshav temple"], src: "/images/india/mysore-palace.jpg", alt: "Mysore Palace in Karnataka" },
  { keywords: ["badami", "pattadakal", "aihole"], src: "/images/india/badami-caves.jpg", alt: "Badami Cave Temples in Karnataka" },
  { keywords: ["bengaluru", "bangalore", "vidhana", "tipu sultan palace"], src: "/images/india/bengaluru.jpg", alt: "Bengaluru heritage landmark in Karnataka" },
  { keywords: ["amber fort", "amer fort"], src: "/images/india/amber-fort.jpg", alt: "Amber Fort in Jaipur, Rajasthan" },
  { keywords: ["hawa mahal"], src: "/images/india/hawa-mahal.jpg", alt: "Hawa Mahal in Jaipur, Rajasthan" },
  { keywords: ["jantar mantar", "pink city", "जंतर मंतर", "गुलाबी नगरी"], src: "/images/india/jantar-mantar-jaipur.jpg", alt: "Jantar Mantar and Pink City heritage in Jaipur" },
  { keywords: ["taj mahal"], src: "/images/india/taj-mahal.jpg", alt: "Taj Mahal in Agra, India" },
  { keywords: ["agra fort"], src: "/images/india/agra-fort.jpg", alt: "Agra Fort in Agra, India" },
  { keywords: ["red fort", "lal qila"], src: "/images/india/red-fort.jpg", alt: "Red Fort in New Delhi, India" },
  { keywords: ["qutub", "qutb"], src: "/images/india/qutub-minar.jpg", alt: "Qutub Minar in New Delhi, India" },
  { keywords: ["gateway of india", "mumbai"], src: "/images/india/gateway-of-india.jpg", alt: "Gateway of India in Mumbai" },
  { keywords: ["varanasi", "ghat"], src: "/images/india/varanasi.jpg", alt: "Dashashwamedh Ghat in Varanasi" },
  { keywords: ["konark", "sun temple"], src: "/images/india/konark.jpg", alt: "Konark Sun Temple in Odisha" },
];

export function resolveVenueMedia(venue) {
  if (!venue) return null;
  if (VENUE_MEDIA_MAP[venue.id]) {
    return VENUE_MEDIA_MAP[venue.id];
  }
  const haystack = `${venue.name || ""} ${venue.location || ""}`.toLowerCase();
  const match = INDIA_PHOTO_MATCHERS.find((item) =>
    item.keywords.some((kw) => haystack.includes(kw))
  );
  if (match) {
    return { src: match.src, alt: match.alt, caption: `${venue.name} · Wikimedia Commons` };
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
      floatTag: "Pink City · Jaipur, Rajasthan",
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
        title: "Hawa Mahal",
        subtitle: "Palace of Winds · 953 jharokhas",
        image: "/images/india/hawa-mahal.jpg",
        alt: "East facade of Hawa Mahal in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "heritage, palace",
      },
      medallion: {
        title: "Jantar Mantar",
        subtitle: "UNESCO astronomical observatory",
        image: "/images/india/jantar-mantar-jaipur.jpg",
        alt: "Jantar Mantar sundial instruments in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
    };
  }

  if (loc.includes("agra")) {
    return {
      floatTag: "Yamuna Bank · Agra, Uttar Pradesh",
      stampTitle: "AGRA",
      stampSub: "UNESCO",
      lead: {
        title: "Taj Mahal",
        subtitle: "Ivory-white marble mausoleum",
        tag: "Agra Landmark",
        image: "/images/india/taj-mahal.jpg",
        alt: "Taj Mahal in Agra",
        locationOverride: "Agra",
        category: "Nature & Tourist Places",
        interestsText: "heritage, monument",
      },
      arch: {
        title: "Agra Fort",
        subtitle: "16th-century red sandstone fort",
        image: "/images/india/agra-fort.jpg",
        alt: "Agra Fort ramparts in Agra",
        locationOverride: "Agra",
        category: "Nature & Tourist Places",
        interestsText: "fort, heritage",
      },
      medallion: {
        title: "Amber Fort",
        subtitle: "Rajasthan heritage circuit",
        image: "/images/india/amber-fort.jpg",
        alt: "Amber Fort in Jaipur",
        locationOverride: "Jaipur",
        category: "Nature & Tourist Places",
        interestsText: "fort, heritage",
      },
    };
  }

  if (loc.includes("delhi")) {
    return {
      floatTag: "Historic Capital · New Delhi",
      stampTitle: "DELHI",
      stampSub: "Heritage",
      lead: {
        title: "Red Fort",
        subtitle: "17th-century Mughal walled complex",
        tag: "Old Delhi",
        image: "/images/india/red-fort.jpg",
        alt: "Red Fort in Delhi",
        locationOverride: "New Delhi",
        category: "Nature & Tourist Places",
        interestsText: "fort, heritage",
      },
      arch: {
        title: "Qutub Minar",
        subtitle: "73m UNESCO victory tower",
        image: "/images/india/qutub-minar.jpg",
        alt: "Qutub Minar in Delhi",
        locationOverride: "New Delhi",
        category: "Nature & Tourist Places",
        interestsText: "heritage",
      },
      medallion: {
        title: "Taj Mahal",
        subtitle: "Golden Triangle · Agra",
        image: "/images/india/taj-mahal.jpg",
        alt: "Taj Mahal in Agra",
        locationOverride: "Agra",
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

  // Default All-India showcase for any other Indian city (Mumbai, Varanasi, Udaipur, etc.)
  const cityTitle = locationText.trim();
  return {
    floatTag: `All-India Atlas · ${cityTitle}`,
    stampTitle: "INDIA",
    stampSub: "Atlas",
    lead: {
      title: loc.includes("mumbai")
        ? "Gateway of India"
        : loc.includes("varanasi")
        ? "Varanasi Ghats"
        : loc.includes("konark")
        ? "Konark Sun Temple"
        : "Taj Mahal, India",
      subtitle: `Explore attractions & crowd map for ${cityTitle}`,
      tag: cityTitle,
      image: loc.includes("mumbai")
        ? "/images/india/gateway-of-india.jpg"
        : loc.includes("varanasi")
        ? "/images/india/varanasi.jpg"
        : loc.includes("konark")
        ? "/images/india/konark.jpg"
        : "/images/india/taj-mahal.jpg",
      alt: `Famous Indian landmark for ${cityTitle}`,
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
          id: "story-ka-bengaluru",
          kicker: "Civic Landmark · Bengaluru",
          title: "Bengaluru Heritage & Parks",
          summary: "Explore Tipu Sultan Palace, Cubbon Park, and city cafés.",
          image: "/images/india/bengaluru.jpg",
          alt: "Vidhana Soudha in Bengaluru, Karnataka",
          locationOverride: "Bengaluru",
          category: "Nature & Tourist Places",
          interestsText: "",
        },
      ],
    };
  }

  if (loc.includes("jaipur")) {
    return {
      archiveKicker: "FIELD NOTES · JAIPUR ARCHIVE",
      archiveAside:
        "Curated across Rajput hill forts, sandstone palaces, and UNESCO astronomical landmarks across Jaipur.",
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
          id: "story-jpr-hawa",
          kicker: "Pink City Facade · Jaipur",
          title: "Hawa Mahal",
          summary:
            "Five-storey honeycombed sandstone palace designed for cool summer breezes in old Jaipur.",
          image: "/images/india/hawa-mahal.jpg",
          alt: "Hawa Mahal facade in Jaipur",
          locationOverride: "Jaipur",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
        {
          id: "story-jpr-jantar",
          kicker: "UNESCO Observatory · Jaipur",
          title: "Jantar Mantar",
          summary: "18th-century monumental stone astronomical instruments.",
          image: "/images/india/jantar-mantar-jaipur.jpg",
          alt: "Jantar Mantar in Jaipur",
          locationOverride: "Jaipur",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
      ],
    };
  }

  if (loc.includes("agra")) {
    return {
      archiveKicker: "FIELD NOTES · AGRA ARCHIVE",
      archiveAside:
        "Curated across Mughal marble monuments, riverfront gardens, and sandstone fortresses in Agra.",
      middleLinkLabel: "Explore place & crowd →",
      stories: [
        {
          id: "story-agra-taj",
          kicker: "UNESCO Landmark · Agra",
          title: "Taj Mahal",
          summary: "Ivory-white marble mausoleum on the southern bank of the Yamuna River.",
          image: "/images/india/taj-mahal.jpg",
          alt: "Taj Mahal in Agra",
          locationOverride: "Agra",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
        {
          id: "story-agra-fort",
          kicker: "Red Sandstone Citadel · Agra",
          title: "Agra Fort",
          summary: "Imperial Mughal fortress with palaces, audience halls, and river views.",
          image: "/images/india/agra-fort.jpg",
          alt: "Agra Fort in Agra",
          locationOverride: "Agra",
          category: "Nature & Tourist Places",
          interestsText: "fort, heritage",
        },
        {
          id: "story-agra-delhi",
          kicker: "Capital Circuit · Delhi",
          title: "Red Fort, Delhi",
          summary: "Continue along the Golden Triangle heritage route.",
          image: "/images/india/red-fort.jpg",
          alt: "Red Fort in Delhi",
          locationOverride: "New Delhi",
          category: "Nature & Tourist Places",
          interestsText: "fort",
        },
      ],
    };
  }

  if (loc.includes("delhi")) {
    return {
      archiveKicker: "FIELD NOTES · DELHI ARCHIVE",
      archiveAside:
        "Curated across Mughal citadels, medieval stone towers, gardens, and cultural museums in New Delhi.",
      middleLinkLabel: "Explore place & crowd →",
      stories: [
        {
          id: "story-del-red",
          kicker: "Old Delhi · UNESCO",
          title: "Red Fort",
          summary: "17th-century red sandstone fort complex built by Shah Jahan.",
          image: "/images/india/red-fort.jpg",
          alt: "Red Fort in New Delhi",
          locationOverride: "New Delhi",
          category: "Nature & Tourist Places",
          interestsText: "fort, heritage",
        },
        {
          id: "story-del-qutub",
          kicker: "Mehrauli · UNESCO",
          title: "Qutub Minar",
          summary: "73-metre fluted sandstone victory tower and surrounding historic complex.",
          image: "/images/india/qutub-minar.jpg",
          alt: "Qutub Minar in New Delhi",
          locationOverride: "New Delhi",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
        {
          id: "story-del-agra",
          kicker: "Yamuna Corridor · Agra",
          title: "Taj Mahal",
          summary: "Explore India's flagship heritage circuit.",
          image: "/images/india/taj-mahal.jpg",
          alt: "Taj Mahal in Agra",
          locationOverride: "Agra",
          category: "Nature & Tourist Places",
          interestsText: "heritage",
        },
      ],
    };
  }

  const cityTitle = locationText.trim();
  const leadImage = loc.includes("mumbai")
    ? "/images/india/gateway-of-india.jpg"
    : loc.includes("varanasi")
    ? "/images/india/varanasi.jpg"
    : loc.includes("konark")
    ? "/images/india/konark.jpg"
    : "/images/india/taj-mahal.jpg";

  return {
    archiveKicker: `FIELD NOTES · ${cityTitle.toUpperCase()} & INDIA ARCHIVE`,
    archiveAside: `Curated landmarks, nature spots, and crowd intelligence across ${cityTitle} and India.`,
    middleLinkLabel: "Explore place & crowd →",
    stories: [
      {
        id: "story-in-lead",
        kicker: `Featured Destination · ${cityTitle}`,
        title: loc.includes("mumbai")
          ? "Gateway of India & Waterfront"
          : loc.includes("varanasi")
          ? "Varanasi Riverfront Ghats"
          : loc.includes("konark")
          ? "Konark Sun Temple"
          : `${cityTitle} Highlights`,
        summary: `Discover tourist attractions, dining spots, and crowd heatmaps around ${cityTitle}.`,
        image: leadImage,
        alt: `Landmark view for ${cityTitle}`,
        locationOverride: cityTitle,
        category: "Nature & Tourist Places",
        interestsText: "",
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
