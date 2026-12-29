import React, { useLayoutEffect, useRef, useState } from "react";

const FEATURES_LIST = [
  {
    num: "01",
    title: "Explore Destinations",
    summary:
      "Search any city or district to browse curated landmarks, scenic spots, and essential place details without friction.",
  },
  {
    num: "02",
    title: "Real-Time Context-Based Recommendations",
    summary:
      "Tailored outing suggestions aligned to your starting location, departure time, available hours, budget, group size, and interests.",
  },
  {
    num: "03",
    title: "Tourist Crowd Insights",
    summary:
      "Official Karnataka & Belagavi visitor benchmarks paired with peak-season crowd forecasting so you can plan calmer visits.",
  },
  {
    num: "04",
    title: "Interactive Destination Maps",
    summary:
      "Visual route context, verified coordinates, and spatial crowd heatmaps integrated directly with every discovery.",
  },
];

export default function LandingHome({
  scrollProgress = 0,
  onOpenExploreModal,
  onOpenPlannerModal,
  onOpenFullAbout,
}) {
  const titleRef = useRef(null);
  const [metrics, setMetrics] = useState({
    vw: typeof window !== "undefined" ? window.innerWidth : 1280,
    vh: typeof window !== "undefined" ? window.innerHeight : 800,
    width: 680,
    height: 110,
  });

  useLayoutEffect(() => {
    function measure() {
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      if (titleRef.current) {
        const w = titleRef.current.offsetWidth || 680;
        const h = titleRef.current.offsetHeight || 110;
        setMetrics({ vw, vh, width: w, height: h });
      }
    }
    measure();
    window.addEventListener("resize", measure);
    if (document.fonts?.ready) {
      document.fonts.ready.then(measure).catch(() => {});
    }
    return () => window.removeEventListener("resize", measure);
  }, []);

  const p = Math.max(0, Math.min(1, scrollProgress));
  // Smooth ease-out curve for natural deceleration into the navbar corner
  const eased = 1 - Math.pow(1 - p, 2.15);

  const isMobile = metrics.vw <= 720;
  const startTopFrac = isMobile ? 0.285 : 0.232;
  const startCenterX = metrics.vw / 2;
  const startCenterY = metrics.vh * startTopFrac + metrics.height / 2;

  const targetCompactHeight = isMobile ? 19 : 21;
  const targetScale = Math.min(
    0.42,
    Math.max(0.15, targetCompactHeight / Math.max(1, metrics.height))
  );
  const navPadLeft = isMobile
    ? 20
    : Math.max(28, (metrics.vw - 1280) / 2 + 28);
  const endCenterX = navPadLeft + (metrics.width * targetScale) / 2;
  const endCenterY = isMobile ? 31 : 34;

  const curCenterX = startCenterX + (endCenterX - startCenterX) * eased;
  const curCenterY = startCenterY + (endCenterY - startCenterY) * eased;
  const curScale = 1 + (targetScale - 1) * eased;

  // Color transition from Cloud White (#FCFDFF) over twilight sky to Midnight Blue (#0A1680) inside frosted navbar
  const colorT = Math.max(0, Math.min(1, (p - 0.45) / 0.42));
  const r = Math.round(252 + (10 - 252) * colorT);
  const g = Math.round(253 + (22 - 253) * colorT);
  const b = Math.round(255 + (128 - 255) * colorT);

  // Lift above mountain foreground once title clears the ridge in the transparent sky zone
  const titleZIndex = p < 0.22 ? 2 : 620;

  return (
    <div className="landing-scroll-page">
      {/* FULL-SCREEN CINEMATIC HERO */}
      <section className="cinematic-hero" aria-label="WANDER-AI Hero">
        {/* Layer 1: Full-screen natural mountain & river background photograph */}
        <img
          src="/images/hero-wander.jpg"
          alt="Misty mountain valley, winding river, and waterfall in natural twilight"
          className="cinematic-hero-img cinematic-hero-bg-layer"
          aria-hidden="true"
        />

        {/* Layer 2 -> Morphing Title: Starts tucked behind mountain ridge, shrinks smoothly into top-left navbar */}
        <h1
          ref={titleRef}
          className="cinematic-hero-title morph-wander-title"
          style={{
            zIndex: titleZIndex,
            color: `rgb(${r}, ${g}, ${b})`,
            textShadow:
              colorT > 0.6
                ? "none"
                : `0 4px 24px rgba(0, 0, 0, ${(0.24 * (1 - colorT)).toFixed(3)})`,
            transform: `translate3d(${(curCenterX - metrics.width / 2).toFixed(2)}px, ${(
              curCenterY -
              metrics.height / 2
            ).toFixed(2)}px, 0) scale(${curScale.toFixed(4)})`,
            pointerEvents: p > 0.72 ? "auto" : "none",
            cursor: p > 0.72 ? "pointer" : "default",
          }}
          onClick={() => {
            if (p > 0.72) {
              window.scrollTo({ top: 0, behavior: "smooth" });
            }
          }}
        >
          WANDER-AI
        </h1>

        {/* Layer 3: Pixel-aligned mountain ridge foreground mask */}
        <img
          src="/images/hero-wander-foreground.png"
          alt=""
          className="cinematic-hero-img cinematic-hero-fg-layer"
          aria-hidden="true"
        />

        {/* Layer 4: Tagline & two separate primary actions */}
        <div
          className="cinematic-hero-content"
          style={
            p > 0.02
              ? { opacity: Math.max(0, 1 - p * 1.35) }
              : undefined
          }
        >
          <p className="cinematic-hero-tagline">
            Don&apos;t just travel. Discover what the world has waiting for you.
          </p>

          <div className="cinematic-hero-actions">
            <button
              type="button"
              className="hero-btn-explore"
              onClick={onOpenExploreModal}
            >
              <span>Explore Destinations</span>
              <svg
                viewBox="0 0 20 20"
                width="18"
                height="18"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M4.5 10h11m0 0-4-4m4 4-4 4"
                  stroke="currentColor"
                  strokeWidth="1.85"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            <button
              type="button"
              className="hero-btn-now"
              onClick={onOpenPlannerModal}
            >
              <span>What Can I Do Right Now?</span>
              <svg
                viewBox="0 0 20 20"
                width="18"
                height="18"
                fill="none"
                aria-hidden="true"
              >
                <circle
                  cx="10"
                  cy="10"
                  r="7.25"
                  stroke="currentColor"
                  strokeWidth="1.65"
                />
                <path
                  d="M10 6.2v4l2.6 1.5"
                  stroke="currentColor"
                  strokeWidth="1.65"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </div>
        </div>
      </section>

      {/* SECTION 1 BELOW HERO: ABOUT WANDER-AI */}
      <section
        id="about-wander-ai"
        className="home-editorial-section home-about-section"
        aria-labelledby="about-heading"
      >
        <div className="home-section-inner home-about-grid">
          <div className="home-about-kicker-col">
            <span className="home-section-eyebrow">About WANDER-AI</span>
            <div className="home-hairline-accent" aria-hidden="true" />
          </div>
          <div className="home-about-copy-col">
            <h2 id="about-heading" className="home-section-title">
              Thoughtful travel discovery shaped around your moment.
            </h2>
            <p className="home-section-lead">
              WANDER-AI helps travellers discover memorable destinations and plan
              meaningful experiences based on their interests, available time,
              budget, and travel preferences—combining verified local knowledge
              with honest route and crowd intelligence.
            </p>
            {onOpenFullAbout && (
              <button
                type="button"
                className="home-text-link"
                onClick={onOpenFullAbout}
              >
                Explore platform provenance &amp; API workspace →
              </button>
            )}
          </div>
        </div>
      </section>

      {/* SECTION 2 BELOW HERO: FEATURES */}
      <section
        id="features-wander-ai"
        className="home-editorial-section home-features-section"
        aria-labelledby="features-heading"
      >
        <div className="home-section-inner">
          <div className="home-features-header">
            <span className="home-section-eyebrow">Features</span>
            <h2 id="features-heading" className="home-section-title">
              Built for effortless exploration.
            </h2>
          </div>

          <ol className="home-features-list">
            {FEATURES_LIST.map((feat) => (
              <li key={feat.num} className="home-feature-row">
                <span className="home-feature-num">{feat.num}</span>
                <div className="home-feature-text">
                  <h3>{feat.title}</h3>
                  <p>{feat.summary}</p>
                </div>
              </li>
            ))}
          </ol>

          <div className="home-bottom-cta-strip">
            <button
              type="button"
              className="wander-btn-gold"
              onClick={onOpenExploreModal}
            >
              Explore Destinations
            </button>
            <button
              type="button"
              className="wander-btn-midnight"
              onClick={onOpenPlannerModal}
            >
              What Can I Do Right Now?
            </button>
          </div>
        </div>
      </section>

      <footer className="home-minimal-footer">
        <div className="home-section-inner home-footer-flex">
          <span>WANDER-AI · Discover What the World Has Waiting For You</span>
          <span>Belagavi · Karnataka · All India</span>
        </div>
      </footer>
    </div>
  );
}
