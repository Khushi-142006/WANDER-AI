"""
Published opening-hours parser and arrival-time compatibility evaluator (Asia/Kolkata).

Compares an estimated arrival timestamp against published opening schedules without
inventing missing schedules or claiming live operational status.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from models.schemas import VerificationStatus

IST = ZoneInfo("Asia/Kolkata")

PublishedHoursStatus = Literal[
    "within_published_hours",
    "within_daylight_guidance",
    "outside_daylight_guidance",
    "before_opening",
    "during_closed_interval",
    "after_closing",
    "closed_on_day",
    "unknown_or_indeterminate",
]

_DAYLIGHT_SCHEDULE_RE = re.compile(
    r"\b(daylight|before sunset|sunrise|dawn to dusk|dusk)\b",
    re.IGNORECASE,
)

_WEEKDAY_ALIASES: dict[str, int] = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
    "sundays": 6,
    "mondays": 0,
    "tuesdays": 1,
    "wednesdays": 2,
    "thursdays": 3,
    "fridays": 4,
    "saturdays": 5,
}

_TIME_RANGE_RE = re.compile(
    r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?\s*[-–to]+\s*(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _ParsedDayRule:
    active_days: set[int]
    intervals: list[tuple[int, int]]  # (start_min_of_day, end_min_of_day); end < start => overnight


@dataclass(frozen=True)
class OpeningHoursEvaluation:
    """Result of comparing estimated arrival time against published opening hours."""

    status: PublishedHoursStatus
    warning: Optional[str]
    note: str


def _to_minutes_of_day(hour: int, minute: int, meridiem: Optional[str]) -> Optional[int]:
    """Convert parsed hour/minute/(AM|PM) into minutes from 00:00, or None if invalid."""
    if minute < 0 or minute > 59:
        return None
    if meridiem is not None:
        if hour < 1 or hour > 12:
            return None
        mer = meridiem.upper()
        if mer == "AM":
            hour24 = 0 if hour == 12 else hour
        else:
            hour24 = 12 if hour == 12 else hour + 12
        return hour24 * 60 + minute
    if hour < 0 or hour > 23:
        return None
    return hour * 60 + minute


def _expand_day_range(start_day: int, end_day: int) -> set[int]:
    """Expand inclusive weekday indices wrapping around Sunday->Monday if needed."""
    result: set[int] = set()
    cur = start_day
    for _ in range(7):
        result.add(cur)
        if cur == end_day:
            break
        cur = (cur + 1) % 7
    return result


def _parse_active_weekdays(text_lower: str) -> tuple[Optional[set[int]], set[int]]:
    """
    Extract explicitly included and explicitly closed weekdays from schedule text.

    Returns (included_days_or_None_for_daily, closed_days).
    """
    closed_days: set[int] = set()
    for closed_match in re.finditer(r"closed\s+(?:on\s+)?([a-z,\s\-&]+)", text_lower):
        segment = closed_match.group(1)
        for token in re.findall(r"[a-z]+", segment):
            if token in _WEEKDAY_ALIASES:
                closed_days.add(_WEEKDAY_ALIASES[token])

    cleaned_for_open = re.sub(r"closed\s+(?:on\s+)?[a-z,\s\-&]+", " ", text_lower)

    if "weekdays" in cleaned_for_open:
        return {0, 1, 2, 3, 4} - closed_days, closed_days
    if "weekends" in cleaned_for_open:
        return {5, 6} - closed_days, closed_days

    range_match = re.search(
        r"\b(mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b"
        r"\s*(?:to|-|–)\s*"
        r"\b(mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b",
        cleaned_for_open,
    )
    if range_match:
        d1 = _WEEKDAY_ALIASES[range_match.group(1)]
        d2 = _WEEKDAY_ALIASES[range_match.group(2)]
        return _expand_day_range(d1, d2) - closed_days, closed_days

    explicit_days = {
        _WEEKDAY_ALIASES[tok]
        for tok in re.findall(r"[a-z]+", cleaned_for_open)
        if tok in _WEEKDAY_ALIASES
    }
    if explicit_days:
        return explicit_days - closed_days, closed_days

    if "daily" in cleaned_for_open or not closed_days:
        return set(range(7)) - closed_days, closed_days

    return set(range(7)) - closed_days, closed_days


def _parse_single_segment_rule(segment: str) -> Optional[_ParsedDayRule]:
    """Parse one day/interval clause (e.g. '05:30 AM - 12:00 PM & 04:00 PM - 08:00 PM (Mon-Sat)')."""
    intervals: list[tuple[int, int]] = []
    for match in _TIME_RANGE_RE.finditer(segment):
        h1_s, m1_s, mer1, h2_s, m2_s, mer2 = match.groups()
        # Require at least ':' or AM/PM on both endpoints to avoid matching plain prose numbers
        if (m1_s is None and mer1 is None) or (m2_s is None and mer2 is None):
            continue
        h1 = int(h1_s)
        m1 = int(m1_s) if m1_s is not None else 0
        h2 = int(h2_s)
        m2 = int(m2_s) if m2_s is not None else 0
        # Handle optional AM/PM omission cleanly (e.g. '1:00 - 5:30 PM' vs '9:30 - 5:30 PM')
        eff_mer1 = mer1
        if eff_mer1 is None and mer2 is not None and h1 <= 12:
            if h1 < h2 or h1 == 12:
                eff_mer1 = mer2
            elif mer2.upper() == "PM" and h1 < 12:
                eff_mer1 = "AM"
        start_min = _to_minutes_of_day(h1, m1, eff_mer1)
        end_min = _to_minutes_of_day(h2, m2, mer2)
        if start_min is None or end_min is None or start_min == end_min:
            return None
        intervals.append((start_min, end_min))

    if not intervals:
        return None

    active_days, _ = _parse_active_weekdays(segment.lower())
    if active_days is None:
        return None
    return _ParsedDayRule(active_days=active_days, intervals=intervals)


def _parse_schedule_rules(schedule_text: str) -> Optional[list[_ParsedDayRule]]:
    """
    Parse structured opening-hours text into weekday interval rules.

    Returns None when the schedule is qualitative, incomplete, or invalid.
    """
    cleaned = schedule_text.strip()
    if not cleaned:
        return None

    # Split multi-clause weekday/weekend schedules separated by ';' or '|' while keeping
    # '; Closed on ...' attached to its preceding rule when that segment has no time ranges.
    raw_clauses = [part.strip() for part in re.split(r"[;|]+", cleaned) if part.strip()]
    merged_clauses: list[str] = []
    for clause in raw_clauses:
        if (
            merged_clauses
            and not _TIME_RANGE_RE.search(clause)
            and re.search(r"\bclosed\b", clause, re.IGNORECASE)
        ):
            merged_clauses[-1] = f"{merged_clauses[-1]}; {clause}"
        else:
            merged_clauses.append(clause)

    rules: list[_ParsedDayRule] = []
    for clause in merged_clauses:
        # Reject standalone 'Closed on ...' without any timed clause if nothing else parsed
        parsed = _parse_single_segment_rule(clause)
        if parsed is None:
            return None
        rules.append(parsed)

    return rules or None


def _evaluate_daylight_guidance(
    schedule_text: str,
    expected_arrival_at_ist: Optional[datetime],
) -> Optional[OpeningHoursEvaluation]:
    """
    Evaluate descriptive daylight-only visiting guidance without inventing sunset times
    or claiming official closure at a specific clock hour.
    """
    if not _DAYLIGHT_SCHEDULE_RE.search(schedule_text):
        return None

    if expected_arrival_at_ist is None:
        return OpeningHoursEvaluation(
            status="unknown_or_indeterminate",
            warning=None,
            note=(
                f"Published daylight visiting guidance is '{schedule_text}', but estimated arrival "
                "time is unavailable; daytime suitability could not be checked and live status is unverified."
            ),
        )

    arrival_ist = (
        expected_arrival_at_ist.replace(tzinfo=IST)
        if expected_arrival_at_ist.tzinfo is None
        else expected_arrival_at_ist.astimezone(IST)
    )
    arrival_min = arrival_ist.hour * 60 + arrival_ist.minute
    arrival_label = arrival_ist.strftime("%I:%M %p IST")

    # Clearly outside daylight hours across India year-round (< 06:00 IST or >= 19:00 IST)
    if arrival_min < 6 * 60 or arrival_min >= 19 * 60:
        return OpeningHoursEvaluation(
            status="outside_daylight_guidance",
            warning="Estimated arrival is outside the published daylight visiting guidance. Visiting suitability cannot be confirmed.",
            note=(
                f"Published guidance is '{schedule_text}'. Estimated arrival ({arrival_label}) "
                "is at night (no exact sunset or official closing time is invented; live status unverified)."
            ),
        )

    # Clear daytime hours (07:00 IST - 17:29 IST) without claiming exact sunset cutoff
    if 7 * 60 <= arrival_min < 17 * 60 + 30:
        return OpeningHoursEvaluation(
            status="within_daylight_guidance",
            warning=None,
            note=(
                f"Estimated arrival ({arrival_label}) falls during daytime hours under published "
                f"daylight visiting guidance ('{schedule_text}'); exact closing time and live status remain unverified."
            ),
        )

    # Dawn/dusk transition (06:00-06:59 IST or 17:30-18:59 IST): sunset/sunrise varies seasonally
    return OpeningHoursEvaluation(
        status="unknown_or_indeterminate",
        warning="Estimated arrival is near dawn/sunset relative to published daylight visiting guidance. Visiting suitability cannot be confirmed.",
        note=(
            f"Published guidance is '{schedule_text}'. Estimated arrival ({arrival_label}) is near "
            "sunrise/sunset transition where seasonal daylight varies (exact sunset time not invented; live status unverified)."
        ),
    )


def evaluate_published_opening_hours(
    schedule_text: Optional[str],
    expected_arrival_at_ist: Optional[datetime],
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN,
) -> OpeningHoursEvaluation:
    """
    Compare expected arrival time (Asia/Kolkata) against published opening hours.

    Never claims live operational status and never guesses qualitative/invalid schedules.
    """
    if not schedule_text or not schedule_text.strip():
        return OpeningHoursEvaluation(
            status="unknown_or_indeterminate",
            warning=None,
            note="Published opening hours are unknown; live open/closed status is unverified.",
        )

    rules = _parse_schedule_rules(schedule_text)
    if rules is None:
        daylight_eval = _evaluate_daylight_guidance(schedule_text, expected_arrival_at_ist)
        if daylight_eval is not None:
            return daylight_eval
        prefix = (
            "Published opening hours"
            if verification_status == VerificationStatus.VERIFIED
            else "Opening hours"
        )
        return OpeningHoursEvaluation(
            status="unknown_or_indeterminate",
            warning=None,
            note=(
                f"{prefix} ('{schedule_text}') could not be parsed into exact numeric clock "
                "intervals; arrival-time compatibility is indeterminate and live open/closed status is unverified."
            ),
        )

    if expected_arrival_at_ist is None:
        return OpeningHoursEvaluation(
            status="unknown_or_indeterminate",
            warning=None,
            note=(
                f"Published schedule is '{schedule_text}', but estimated arrival time is unavailable "
                "(no verified road route); schedule compatibility could not be checked and live status is unverified."
            ),
        )

    arrival_ist = (
        expected_arrival_at_ist.replace(tzinfo=IST)
        if expected_arrival_at_ist.tzinfo is None
        else expected_arrival_at_ist.astimezone(IST)
    )
    today_idx = arrival_ist.weekday()
    yesterday_idx = (arrival_ist - timedelta(days=1)).weekday()
    arrival_min = arrival_ist.hour * 60 + arrival_ist.minute

    # 1. Check yesterday's overnight spillover (e.g., 20:00 - 02:00 covering 00:30 AM today)
    for rule in rules:
        if yesterday_idx in rule.active_days:
            for start_min, end_min in rule.intervals:
                if end_min < start_min and arrival_min < end_min:
                    return OpeningHoursEvaluation(
                        status="within_published_hours",
                        warning=None,
                        note=(
                            f"Estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) falls within "
                            f"published overnight hours ({schedule_text}); live operational status remains unverified."
                        ),
                    )

    # 2. Gather today's intervals
    today_intervals: list[tuple[int, int]] = []
    for rule in rules:
        if today_idx in rule.active_days:
            today_intervals.extend(rule.intervals)

    if not today_intervals:
        return OpeningHoursEvaluation(
            status="closed_on_day",
            warning="Published opening hours indicate the venue is closed on the day of arrival (live operational status unverified).",
            note=(
                f"Published schedule ('{schedule_text}') indicates closed on {arrival_ist.strftime('%A')}; "
                "live operational status remains unverified."
            ),
        )

    # Sort intervals by start time
    sorted_intervals = sorted(today_intervals, key=lambda pair: pair[0])

    for start_min, end_min in sorted_intervals:
        if end_min < start_min:
            # Overnight interval starting today (e.g., 18:00 - 02:00)
            if arrival_min >= start_min:
                return OpeningHoursEvaluation(
                    status="within_published_hours",
                    warning=None,
                    note=(
                        f"Estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) falls within "
                        f"published hours ({schedule_text}); live operational status remains unverified."
                    ),
                )
        elif start_min <= arrival_min < end_min:
            return OpeningHoursEvaluation(
                status="within_published_hours",
                warning=None,
                note=(
                    f"Estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) falls within "
                    f"published hours ({schedule_text}); live operational status remains unverified."
                ),
            )

    first_start = sorted_intervals[0][0]
    if arrival_min < first_start:
        return OpeningHoursEvaluation(
            status="before_opening",
            warning="Published opening hours indicate estimated arrival is before opening time (live operational status unverified).",
            note=(
                f"Estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) is before published "
                f"opening time ({schedule_text}); live operational status remains unverified."
            ),
        )

    for idx in range(len(sorted_intervals) - 1):
        prev_end = sorted_intervals[idx][1]
        next_start = sorted_intervals[idx + 1][0]
        if prev_end <= arrival_min < next_start:
            return OpeningHoursEvaluation(
                status="during_closed_interval",
                warning="Published opening hours indicate estimated arrival falls during a midday closed interval (live operational status unverified).",
                note=(
                    f"Estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) is during a closed "
                    f"interval in published hours ({schedule_text}); live operational status remains unverified."
                ),
            )

    return OpeningHoursEvaluation(
        status="after_closing",
        warning="Published opening hours indicate estimated arrival is after closing time.",
        note=(
            f"Published opening hours indicate estimated arrival ({arrival_ist.strftime('%I:%M %p IST')}) "
            f"is after closing time ({schedule_text}); live operational status remains unverified."
        ),
    )
