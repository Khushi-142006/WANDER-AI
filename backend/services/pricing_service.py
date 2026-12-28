"""
Decimal pricing engine for WANDER-AI Stage 8C Venue + Offering recommendations.

Handles all seven PricingUnit types using exact Decimal arithmetic without
intermediate rounding. Rounding (ROUND_HALF_UP to 2 decimal places) is applied
only to display fields, while budget comparisons use exact unrounded totals.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Optional

from models.schemas import (
    CostBreakdown,
    Offering,
    PriceInfo,
    PricingUnit,
    RecommendedOffering,
    Venue,
)

PENNY = Decimal("0.01")


def round_money(value: Decimal) -> Decimal:
    """Round a Decimal monetary value to 2 decimal places for display."""
    return value.quantize(PENNY, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class PriceEvaluation:
    """Exact and display monetary calculation for a single venue entry or offering."""

    is_known: bool
    exact_group_cost: Optional[Decimal]
    exact_per_person_cost: Optional[Decimal]
    display_group_cost: Optional[Decimal]
    display_per_person_cost: Optional[Decimal]
    units_required: int
    billable_hours: Optional[int]
    note: Optional[str]


def _resolve_unit_count(
    group_size: int,
    unit_capacity: Optional[int],
) -> int:
    """Return number of shared units needed via ceiling division."""
    if unit_capacity is None:
        return 1
    return math.ceil(group_size / unit_capacity)


def evaluate_price_info(
    price_info: PriceInfo,
    group_size: int,
    duration_minutes: Optional[int] = None,
) -> PriceEvaluation:
    """
    Calculate exact unrounded and display rounded Decimal costs for a PriceInfo.

    Never converts PricingUnit.UNKNOWN into zero.
    """
    unit = price_info.pricing_unit

    if unit == PricingUnit.UNKNOWN:
        return PriceEvaluation(
            is_known=False,
            exact_group_cost=None,
            exact_per_person_cost=None,
            display_group_cost=None,
            display_per_person_cost=None,
            units_required=1,
            billable_hours=None,
            note="Price is unknown (not treated as free or zero).",
        )

    if unit == PricingUnit.FREE:
        zero = Decimal("0.00")
        return PriceEvaluation(
            is_known=True,
            exact_group_cost=Decimal("0"),
            exact_per_person_cost=Decimal("0"),
            display_group_cost=zero,
            display_per_person_cost=zero,
            units_required=1,
            billable_hours=None,
            note=None,
        )

    assert price_info.amount is not None
    amount = price_info.amount
    group_decimal = Decimal(group_size)

    if unit == PricingUnit.PER_PERSON:
        exact_group = amount * group_decimal
        exact_pp = amount
        units_required = group_size
        billable_hours = None
        note = None
    elif unit == PricingUnit.PER_GROUP:
        units_required = _resolve_unit_count(group_size, price_info.unit_capacity)
        exact_group = amount * Decimal(units_required)
        exact_pp = exact_group / group_decimal
        billable_hours = None
        note = (
            f"Shared per-group pricing ({units_required} group unit(s) for {group_size} people)."
            if price_info.unit_capacity is not None
            else None
        )
    elif unit == PricingUnit.PER_TABLE:
        units_required = _resolve_unit_count(group_size, price_info.unit_capacity)
        exact_group = amount * Decimal(units_required)
        exact_pp = exact_group / group_decimal
        billable_hours = None
        note = (
            f"Per-table pricing ({units_required} table(s) for {group_size} people; "
            f"up to {price_info.unit_capacity} per table)."
        )
    elif unit == PricingUnit.FLAT_FEE:
        units_required = 1
        exact_group = amount
        exact_pp = exact_group / group_decimal
        billable_hours = None
        note = f"Flat fee split across {group_size} people."
    elif unit == PricingUnit.PER_HOUR:
        if duration_minutes is None or duration_minutes <= 0:
            raise ValueError("duration_minutes > 0 is required for per_hour pricing.")

        if price_info.hourly_rounding == "ceil_hour":
            billable_hours = math.ceil(duration_minutes / 60)
            hours_multiplier = Decimal(billable_hours)
            rounding_desc = f"{billable_hours} billed hour(s) rounded up"
        else:
            billable_hours = None
            hours_multiplier = Decimal(duration_minutes) / Decimal(60)
            rounding_desc = f"{duration_minutes}/60 exact pro-rata hours"

        scope = price_info.hourly_scope
        if scope == "per_person":
            units_required = group_size
        elif scope == "per_group":
            units_required = _resolve_unit_count(group_size, price_info.unit_capacity)
        else:
            units_required = _resolve_unit_count(group_size, price_info.unit_capacity)

        exact_group = amount * hours_multiplier * Decimal(units_required)
        exact_pp = exact_group / group_decimal
        note = f"Hourly ({scope}, {rounding_desc})."
    else:
        raise ValueError(f"Unsupported pricing unit: {unit}")

    return PriceEvaluation(
        is_known=True,
        exact_group_cost=exact_group,
        exact_per_person_cost=exact_pp,
        display_group_cost=round_money(exact_group),
        display_per_person_cost=round_money(exact_pp),
        units_required=units_required,
        billable_hours=billable_hours,
        note=note,
    )


def build_evaluated_offering(
    offering: Offering,
    price_eval: PriceEvaluation,
    selection_source: str,
    match_score: float,
    suitability_reasons: list[str],
) -> RecommendedOffering:
    """Create a RecommendedOffering preserving None costs for unknown prices."""
    return RecommendedOffering(
        offering=offering,
        calculated_group_cost=price_eval.display_group_cost,
        calculated_per_person_cost=price_eval.display_per_person_cost,
        units_required=price_eval.units_required,
        billable_hours=price_eval.billable_hours,
        selection_source=selection_source,  # type: ignore[arg-type]
        match_score=match_score,
        suitability_reasons=suitability_reasons,
    )


def evaluate_visit_cost_breakdown(
    venue: Venue,
    group_size: int,
    budget: Decimal,
    include_unknown_prices: bool,
    mandatory_items: list[tuple[RecommendedOffering, PriceEvaluation]],
    selected_items: list[tuple[RecommendedOffering, PriceEvaluation]],
) -> tuple[bool, Decimal, CostBreakdown]:
    """
    Compute entry (once) + mandatory + selected offering costs in exact Decimal.

    Compares exact unrounded per-person cost against budget. Never omits mandatory
    charges, never bills optional offerings, and never represents unknown totals
    as confirmed.
    """
    entry_eval = evaluate_price_info(venue.entry_charge, group_size=group_size)
    pricing_notes: list[str] = []
    has_unknown = False

    if entry_eval.is_known and entry_eval.exact_group_cost is not None:
        entry_exact = entry_eval.exact_group_cost
        entry_display_group: Optional[Decimal] = (
            entry_eval.display_group_cost
            if entry_eval.display_group_cost is not None
            else Decimal("0.00")
        )
        entry_display_pp: Optional[Decimal] = (
            entry_eval.display_per_person_cost
            if entry_eval.display_per_person_cost is not None
            else Decimal("0.00")
        )
        venue_entry_known = True
    else:
        entry_exact = Decimal("0")
        entry_display_group = None
        entry_display_pp = None
        venue_entry_known = False
        has_unknown = True
        pricing_notes.append(
            "Venue entry price is unknown (not treated as free); unknown entry charges "
            "are excluded from the known-cost subtotal and may increase the final cost."
        )

    mandatory_exact = Decimal("0")
    mandatory_display_group = Decimal("0.00")
    selected_exact = Decimal("0")
    selected_display_group = Decimal("0.00")
    included_ids: list[str] = []

    for rec_off, p_eval in mandatory_items:
        included_ids.append(rec_off.offering.id)
        if p_eval.is_known and p_eval.exact_group_cost is not None:
            mandatory_exact += p_eval.exact_group_cost
            mandatory_display_group += p_eval.display_group_cost or Decimal("0.00")
        else:
            has_unknown = True
            pricing_notes.append(
                f"Mandatory offering '{rec_off.offering.name}' price is unknown (not treated as free)."
            )

    for rec_off, p_eval in selected_items:
        included_ids.append(rec_off.offering.id)
        if p_eval.is_known and p_eval.exact_group_cost is not None:
            selected_exact += p_eval.exact_group_cost
            selected_display_group += p_eval.display_group_cost or Decimal("0.00")
        else:
            has_unknown = True
            pricing_notes.append(
                f"Selected offering '{rec_off.offering.name}' price is unknown (not treated as free)."
            )

    exact_total_group = entry_exact + mandatory_exact + selected_exact
    exact_per_person = exact_total_group / Decimal(group_size)

    display_total_group = (
        (entry_display_group if entry_display_group is not None else Decimal("0.00"))
        + mandatory_display_group
        + selected_display_group
    )
    display_total_per_person = round_money(exact_per_person)
    max_group_budget = round_money(budget * Decimal(group_size))

    if exact_total_group != display_total_group:
        pricing_notes.append(
            f"Budget comparison uses exact unrounded per-person cost "
            f"({exact_per_person.quantize(Decimal('0.0001'))} {venue.entry_charge.currency})."
        )

    known_fits_budget = exact_per_person <= budget
    if has_unknown and not include_unknown_prices:
        fits_budget = False
        budget_fit_status = "exceeds_budget" if not known_fits_budget else "conditional_partial_known_only"
        is_final_total_confirmed = False
    elif not known_fits_budget:
        fits_budget = False
        budget_fit_status = "exceeds_budget"
        is_final_total_confirmed = False if has_unknown else True
    elif has_unknown:
        fits_budget = True
        budget_fit_status = "conditional_partial_known_only"
        is_final_total_confirmed = False
        pricing_notes.append(
            "Numeric totals reflect known-cost subtotals only; unknown price component(s) "
            "may increase the final cost."
        )
    else:
        fits_budget = True
        budget_fit_status = "confirmed_within_budget"
        is_final_total_confirmed = True

    breakdown = CostBreakdown(
        currency=venue.entry_charge.currency,
        entry_charge_applied_once=True,
        venue_entry_group_cost=entry_display_group,
        venue_entry_per_person_cost=entry_display_pp,
        mandatory_offerings_group_cost=mandatory_display_group,
        selected_offerings_group_cost=selected_display_group,
        total_group_cost=display_total_group,
        total_per_person_cost=display_total_per_person,
        max_group_budget=max_group_budget,
        included_offering_ids=included_ids,
        has_unknown_price_component=has_unknown,
        venue_entry_price_known=venue_entry_known,
        budget_fit_status=budget_fit_status,  # type: ignore[arg-type]
        is_final_total_confirmed=is_final_total_confirmed,
        pricing_notes=pricing_notes,
    )
    return fits_budget, exact_per_person, breakdown
