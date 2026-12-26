from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from services.matching import haversine_km


@dataclass(frozen=True)
class LoadCostShare:
    """Cost-sharing breakdown for a single freight request in a pooled trip."""

    request_id: int
    distance_km: float
    binding_dimension: str
    usage_units: float
    base_share: float
    detour_share: float
    total_cost_share: float


@dataclass(frozen=True)
class TripPricingSummary:
    """Complete cost allocation across all loads pooled onto a trip."""

    base_trip_cost: float
    detour_cost: float
    total_cost: float
    binding_dimension: str
    shares: tuple[LoadCostShare, ...]


def determine_binding_dimension(
    loads: Sequence[Any],
    vehicle_max_weight_kg: float | None = None,
    vehicle_max_volume_m3: float | None = None,
) -> str:
    """Determine whether volume or weight is the binding capacity constraint."""
    if not loads:
        return "weight"

    if (
        vehicle_max_weight_kg is not None
        and vehicle_max_weight_kg > 0
        and vehicle_max_volume_m3 is not None
        and vehicle_max_volume_m3 > 0
    ):
        total_weight = sum(float(getattr(load, "weight_kg", 0.0)) for load in loads)
        total_volume = sum(float(getattr(load, "volume_m3", 0.0)) for load in loads)
        weight_util = total_weight / vehicle_max_weight_kg
        volume_util = total_volume / vehicle_max_volume_m3
        if volume_util > weight_util:
            return "volume"
        return "weight"

    return "weight"


def _request_distance_km(load: Any, override_distance_km: float | None = None) -> float:
    if override_distance_km is not None:
        return max(0.0, float(override_distance_km))
    return haversine_km(
        float(load.pickup_lat),
        float(load.pickup_lng),
        float(load.drop_lat),
        float(load.drop_lng),
    )


def calculate_detour_cost(
    base_trip_cost: float,
    direct_distance_km: float,
    detour_distance_km: float,
    detour_cost_per_km: float | None = None,
) -> float:
    """Compute extra cost caused by route detour."""
    if detour_distance_km <= 0:
        return 0.0
    if detour_cost_per_km is not None:
        return max(0.0, float(detour_distance_km) * float(detour_cost_per_km))
    if direct_distance_km <= 0:
        return 0.0
    rate_per_km = float(base_trip_cost) / float(direct_distance_km)
    return max(0.0, float(detour_distance_km) * rate_per_km)


def split_trip_costs(
    base_trip_cost: float,
    loads: Sequence[Any],
    direct_distance_km: float,
    detour_distance_km: float = 0.0,
    load_distances_km: dict[int, float] | None = None,
    vehicle_max_weight_kg: float | None = None,
    vehicle_max_volume_m3: float | None = None,
    detour_cost_per_km: float | None = None,
    force_binding_dimension: str | None = None,
) -> TripPricingSummary:
    """Split trip base cost proportionally to (weight|volume * distance) plus equal detour share."""
    base_cost = float(base_trip_cost)
    if base_cost < 0:
        raise ValueError("base_trip_cost cannot be negative")

    if not loads:
        return TripPricingSummary(
            base_trip_cost=round(base_cost, 2),
            detour_cost=0.0,
            total_cost=round(base_cost, 2),
            binding_dimension=force_binding_dimension or "weight",
            shares=(),
        )

    binding = force_binding_dimension or determine_binding_dimension(
        loads,
        vehicle_max_weight_kg=vehicle_max_weight_kg,
        vehicle_max_volume_m3=vehicle_max_volume_m3,
    )
    if binding not in ("weight", "volume"):
        raise ValueError("binding_dimension must be 'weight' or 'volume'")

    detour_cost = calculate_detour_cost(
        base_trip_cost=base_cost,
        direct_distance_km=direct_distance_km,
        detour_distance_km=detour_distance_km,
        detour_cost_per_km=detour_cost_per_km,
    )

    distances = load_distances_km or {}
    usages: list[tuple[int, float, float]] = []
    for idx, load in enumerate(loads):
        req_id = int(getattr(load, "id", idx + 1) or (idx + 1))
        dist_km = _request_distance_km(load, distances.get(req_id))
        qty = (
            float(getattr(load, "volume_m3", 0.0))
            if binding == "volume"
            else float(getattr(load, "weight_kg", 0.0))
        )
        usage_units = max(0.0, qty * dist_km)
        usages.append((req_id, dist_km, usage_units))

    total_usage = sum(item[2] for item in usages)
    n_loads = len(loads)
    equal_detour_share = detour_cost / n_loads

    shares: list[LoadCostShare] = []
    for req_id, dist_km, usage_units in usages:
        if total_usage > 0:
            proportion = usage_units / total_usage
        else:
            proportion = 1.0 / n_loads

        base_share = base_cost * proportion
        total_share = base_share + equal_detour_share
        shares.append(
            LoadCostShare(
                request_id=req_id,
                distance_km=round(dist_km, 3),
                binding_dimension=binding,
                usage_units=round(usage_units, 3),
                base_share=round(base_share, 2),
                detour_share=round(equal_detour_share, 2),
                total_cost_share=round(total_share, 2),
            )
        )

    return TripPricingSummary(
        base_trip_cost=round(base_cost, 2),
        detour_cost=round(detour_cost, 2),
        total_cost=round(base_cost + detour_cost, 2),
        binding_dimension=binding,
        shares=tuple(shares),
    )
