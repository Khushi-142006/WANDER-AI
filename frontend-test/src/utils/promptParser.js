// Deterministic rule-based parser for the "What can I do right now?" quick prompt.
// Translates plain-English phrases strictly into existing backend request fields
// (interests, location, experience_preference, available_time_minutes, max_distance_km).

const LOCALITY_PATTERNS = [
  { regex: /\btilakwadi\b/i, location: "Tilakwadi, Belagavi" },
  { regex: /\bhindwadi\b/i, location: "Hindwadi, Belagavi" },
  { regex: /\bsadashiv(?:a)?\s*nagar\b/i, location: "Sadashiva Nagar, Belagavi" },
  { regex: /\bkhade\s*bazar\b/i, location: "Khade Bazar, Belagavi" },
  { regex: /\bgokak\b/i, location: "Gokak, Belagavi" },
  { regex: /\bkittur\b/i, location: "Kittur, Belagavi" },
  { regex: /\b(?:saundatti|savadatti)\b/i, location: "Saundatti, Belagavi" },
  { regex: /\bkhanapur\b/i, location: "Khanapur, Belagavi" },
  { regex: /\bbelagavi\s*fort\b/i, location: "Belagavi Fort" },
  { regex: /\bkarnataka\b/i, location: "Karnataka" },
  { regex: /\bindia\b/i, location: "India" },
  { regex: /\bhampi\b/i, location: "Hampi" },
  { regex: /\bvijayapura\b|\bbijapur\b/i, location: "Vijayapura" },
  { regex: /\bbadami\b/i, location: "Badami" },
  { regex: /\b(?:bengaluru|bangalore)\b/i, location: "Bengaluru" },
  { regex: /\b(?:mysuru|mysore)\b/i, location: "Mysuru" },
  { regex: /\bjaipur\b/i, location: "Jaipur" },
  { regex: /\bagra\b/i, location: "Agra" },
  { regex: /\bdelhi\b/i, location: "New Delhi" },
  { regex: /\bmumbai\b/i, location: "Mumbai" },
  { regex: /\bvaranasi\b/i, location: "Varanasi" },
  { regex: /\budaipur\b/i, location: "Udaipur" },
];

const INTEREST_KEYWORDS = [
  { regex: /\bwater[\s-]?falls?\b|\bfalls\b/i, tag: "waterfall" },
  { regex: /\bforts?\b/i, tag: "fort" },
  { regex: /\bheritage\b|\bhistory\b|\bhistoric\b/i, tag: "heritage" },
  { regex: /\btemples?\b/i, tag: "temple" },
  { regex: /\bdams?\b|\breservoirs?\b/i, tag: "dam" },
  { regex: /\bwildlife\b|\bsanctuar(?:y|ies)\b|\bforests?\b/i, tag: "wildlife" },
  { regex: /\bcoffee\b/i, tag: "coffee" },
  { regex: /\bcaf[eé]s?\b/i, tag: "cafe" },
  { regex: /\bfood\b|\bdining\b|\brestaurants?\b/i, tag: "food" },
  { regex: /\bbiryani\b/i, tag: "biryani" },
  { regex: /\bgaming\b|\bgames?\b/i, tag: "gaming" },
  { regex: /\bps5\b/i, tag: "ps5" },
  { regex: /\bsim[\s_-]?racing\b|\bracing\b/i, tag: "sim_racing" },
  { regex: /\bpool\b|\bbilliards\b/i, tag: "pool" },
  { regex: /\bwi[\s-]?fi\b/i, tag: "wifi" },
  { regex: /\bnature\b/i, tag: "nature" },
];

const EXPERIENCE_KEYWORDS = [
  { regex: /\bcalm\b|\bpeaceful\b|\bquiet\b|\brelaxing\b/i, value: "Calm and peaceful" },
  { regex: /\badventur(?:e|ous)\b|\benergetic\b/i, value: "Adventure" },
  { regex: /\bcultural\b/i, value: "Cultural" },
];

export function parseQuickDiscoveryPrompt(rawPrompt) {
  const text = (rawPrompt || "").trim();
  if (!text) return {};

  const parsed = {};

  for (const loc of LOCALITY_PATTERNS) {
    if (loc.regex.test(text)) {
      parsed.location = loc.location;
      break;
    }
  }

  const matchedTags = [];
  for (const item of INTEREST_KEYWORDS) {
    if (item.regex.test(text) && !matchedTags.includes(item.tag)) {
      matchedTags.push(item.tag);
    }
  }
  if (matchedTags.length > 0) {
    parsed.interests = matchedTags.join(", ");
    // Waterfalls outside city need a district radius if user mentions waterfall without explicit km
    if (matchedTags.includes("waterfall") && !/\b\d+\s*km\b/i.test(text)) {
      parsed.maxDistance = "80";
    }
  } else {
    // Pass single/comma keywords directly when user types a short custom word
    const tokens = text
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    if (tokens.length > 0 && tokens.every((t) => t.split(/\s+/).length <= 2)) {
      parsed.interests = tokens.join(", ");
    }
  }

  for (const exp of EXPERIENCE_KEYWORDS) {
    if (exp.regex.test(text)) {
      parsed.experiencePreference = exp.value;
      break;
    }
  }

  const hrMatch = text.match(/\b(\d+)\s*(?:hr|hrs|hour|hours)\b/i);
  const minMatch = text.match(/\b(\d+)\s*(?:m|min|mins|minutes)\b/i);
  if (hrMatch) {
    const mins = Math.min(1440, Math.max(1, Number(hrMatch[1]) * 60));
    parsed.availableTime = String(mins);
  } else if (minMatch) {
    const mins = Math.min(1440, Math.max(1, Number(minMatch[1])));
    parsed.availableTime = String(mins);
  }

  const kmMatch = text.match(/\b(\d+(?:\.\d+)?)\s*km\b/i);
  if (kmMatch) {
    const km = Math.min(200, Math.max(0.5, Number(kmMatch[1])));
    parsed.maxDistance = String(km);
  }

  return parsed;
}
