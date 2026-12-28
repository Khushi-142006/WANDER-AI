import React, { useEffect, useRef, useState } from "react";

export default function BookmarkButton({
  isSaved = false,
  onClick,
  labelSave = "Save",
  labelSaved = "Saved",
  className = "",
  ariaLabel,
}) {
  const [animating, setAnimating] = useState(false);
  const prevSavedRef = useRef(isSaved);

  useEffect(() => {
    if (!prevSavedRef.current && isSaved) {
      setAnimating(true);
      const timer = setTimeout(() => setAnimating(false), 420);
      prevSavedRef.current = isSaved;
      return () => clearTimeout(timer);
    }
    prevSavedRef.current = isSaved;
    return undefined;
  }, [isSaved]);

  return (
    <button
      type="button"
      className={`atlas-bookmark-btn ${isSaved ? "saved" : ""} ${
        animating ? "just-saved" : ""
      } ${className}`.trim()}
      onClick={onClick}
      aria-pressed={isSaved}
      aria-label={ariaLabel || (isSaved ? labelSaved : labelSave)}
    >
      <svg
        className="bookmark-ribbon-svg"
        viewBox="0 0 24 24"
        width="15"
        height="15"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M6 4.75C6 3.784 6.784 3 7.75 3h8.5C17.216 3 18 3.784 18 4.75v16.19a.75.75 0 0 1-1.219.585L12 17.65l-4.781 3.875A.75.75 0 0 1 6 20.94V4.75Z"
          fill={isSaved ? "currentColor" : "none"}
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        {isSaved && (
          <circle cx="12" cy="9.25" r="2" fill="#F2BD55" />
        )}
      </svg>
      <span>{isSaved ? labelSaved : labelSave}</span>
    </button>
  );
}
