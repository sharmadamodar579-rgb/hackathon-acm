from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import math
from typing import Any, Callable, Iterable, Sequence
from urllib.error import URLError
from urllib.request import Request, urlopen

EARTH_RADIUS_KM = 6371.0
DEFAULT_OSRM_BASE_URL = "https://router.project-osrm.org"
DEFAULT_MAX_DETOUR_RATIO = 0.10
DEFAULT_AVG_SPEED_KMPH = 45.0
DEFAULT_HANDLING_BUFFER_MINUTES = 30.0
DEFAULT_DRIVER_RATING = 4.0
DEFAULT_MAX_SLACK_HOURS = 24.0

Coord = tuple[float, float]
RouteFetcher = Callable[[Sequence[Coord]], float]


@dataclass(frozen=True)
class MatchWeights:
    """Weights for the multi-factor match scoring formula."""

    w1_detour: float = 0.35
    w2_capacity: float = 0.30
    w3_rating: float = 0.20
    w4_slack: float = 0.15


@dataclass(frozen=True)
class MatchEvaluation:
    """Result of evaluating a single trip-request compatibility match."""

    trip_id: int
    request_id: int
    is_match: bool
    rejection_reasons: tuple[str, ...] = ()
    direct_distance_km: float = 0.0
    pooled_distance_km: float = 0.0
    delivery_distance_km: float = 0.0
    detour_km: float = 0.0
    detour_ratio: float = 0.0
    capacity_fit: float = 0.0
    driver_rating_norm: float = 0.0
    time_slack: float = 0.0
    score: float = 0.0
    estimated_arrival: datetime | None = None
    distance_source: str = "haversine"


@dataclass(frozen=True)
class PooledTripPlan:
    """Result of packing compatible freight requests onto a trip."""

    trip_id: int
    selected_matches: tuple[MatchEvaluation, ...] = field(default_factory=tuple)
    rejected_matches: tuple[MatchEvaluation, ...] = field(default_factory=tuple)
    total_allocated_weight_kg: float = 0.0
    total_allocated_volume_m3: float = 0.0
    remaining_weight_kg: float = 0.0
    remaining_volume_m3: float = 0.0
    direct_distance_km: float = 0.0
    pooled_distance_km: float = 0.0
    total_detour_km: float = 0.0
    total_detour_ratio: float = 0.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance between two (lat, lng) points in kilometers."""
    lat1_rad, lng1_rad = math.radians(lat1), math.radians(lng1)
    lat2_rad, lng2_rad = math.radians(lat2), math.radians(lng2)

    dlat = lat2_rad - lat1_rad
    dlng = lng2_rad - lng1_rad

    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def _dedupe_consecutive_coords(waypoints: Sequence[Coord]) -> list[Coord]:
    deduped: list[Coord] = []
    for lat, lng in waypoints:
        if not deduped or (
            abs(deduped[-1][0] - lat) > 1e-6 or abs(deduped[-1][1] - lng) > 1e-6
        ):
            deduped.append((float(lat), float(lng)))
    return deduped


def haversine_path_km(waypoints: Sequence[Coord]) -> float:
    """Sum Haversine distances along an ordered sequence of (lat, lng) waypoints."""
    points = _dedupe_consecutive_coords(waypoints)
    if len(points) < 2:
        return 0.0
    return sum(
        haversine_km(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
        for i in range(len(points) - 1)
    )


def osrm_route_distance_km(
    waypoints: Sequence[Coord],
    base_url: str = DEFAULT_OSRM_BASE_URL,
    timeout_sec: float = 2.5,
) -> float:
    """Query the public OSRM API for driving route distance in kilometers."""
    points = _dedupe_consecutive_coords(waypoints)
    if len(points) < 2:
        return 0.0

    coords_str = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in points)
    url = f"{base_url.rstrip('/')}/route/v1/driving/{coords_str}?overview=false"
    req = Request(url, headers={"User-Agent": "RuralFreightPooling/1.0"})

    with urlopen(req, timeout=timeout_sec) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise ValueError(f"OSRM route lookup failed: {payload.get('code')}")

    distance_meters = float(payload["routes"][0]["distance"])
    return distance_meters / 1000.0


def get_route_distance_km(
    waypoints: Sequence[Coord],
    use_osrm: bool = True,
    osrm_base_url: str = DEFAULT_OSRM_BASE_URL,
    timeout_sec: float = 2.5,
    route_fetcher: RouteFetcher | None = None,
) -> tuple[float, str]:
    """Return (distance_km, source) using OSRM with automatic Haversine fallback."""
    points = _dedupe_consecutive_coords(waypoints)
    if len(points) < 2:
        return 0.0, "haversine"

    if use_osrm:
        try:
            if route_fetcher is not None:
                return float(route_fetcher(points)), "osrm"
            return osrm_route_distance_km(
                points, base_url=osrm_base_url, timeout_sec=timeout_sec
            ), "osrm"
        except (URLError, TimeoutError, OSError, ValueError, KeyError, json.JSONDecodeError):
            pass

    return haversine_path_km(points), "haversine"


def _normalize_dt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def estimate_arrival_time(
    departure_time: datetime,
    travel_distance_km: float,
    avg_speed_kmph: float = DEFAULT_AVG_SPEED_KMPH,
    handling_buffer_minutes: float = DEFAULT_HANDLING_BUFFER_MINUTES,
) -> datetime:
    """Estimate arrival timestamp given departure time, distance, and speed."""
    if avg_speed_kmph <= 0:
        raise ValueError("avg_speed_kmph must be positive")
    travel_hours = max(0.0, travel_distance_km) / avg_speed_kmph
    dep_utc = _normalize_dt(departure_time)
    return dep_utc + timedelta(hours=travel_hours, minutes=handling_buffer_minutes)


def calculate_detour(
    trip: Any,
    freight_request: Any,
    use_osrm: bool = True,
    route_fetcher: RouteFetcher | None = None,
    osrm_base_url: str = DEFAULT_OSRM_BASE_URL,
) -> dict[str, Any]:
    """Compute direct, pooled, and delivery distances along with detour ratio."""
    origin: Coord = (float(trip.origin_lat), float(trip.origin_lng))
    dest: Coord = (float(trip.dest_lat), float(trip.dest_lng))
    pickup: Coord = (float(freight_request.pickup_lat), float(freight_request.pickup_lng))
    drop: Coord = (float(freight_request.drop_lat), float(freight_request.drop_lng))

    direct_km, src_direct = get_route_distance_km(
        [origin, dest],
        use_osrm=use_osrm,
        osrm_base_url=osrm_base_url,
        route_fetcher=route_fetcher,
    )
    pooled_km, src_pooled = get_route_distance_km(
        [origin, pickup, drop, dest],
        use_osrm=use_osrm,
        osrm_base_url=osrm_base_url,
        route_fetcher=route_fetcher,
    )
    delivery_km, _ = get_route_distance_km(
        [origin, pickup, drop],
        use_osrm=use_osrm,
        osrm_base_url=osrm_base_url,
        route_fetcher=route_fetcher,
    )

    detour_km = max(0.0, pooled_km - direct_km)
    detour_ratio = (detour_km / direct_km) if direct_km > 0 else float("inf")
    source = "osrm" if (src_direct == "osrm" and src_pooled == "osrm") else "haversine"

    return {
        "direct_distance_km": direct_km,
        "pooled_distance_km": pooled_km,
        "delivery_distance_km": delivery_km,
        "detour_km": detour_km,
        "detour_ratio": detour_ratio,
        "distance_source": source,
    }


def compute_match_score(
    detour_ratio: float,
    capacity_fit: float,
    driver_rating: float = DEFAULT_DRIVER_RATING,
    time_slack_hours: float = 0.0,
    weights: MatchWeights = MatchWeights(),
    max_slack_hours: float = DEFAULT_MAX_SLACK_HOURS,
) -> tuple[float, float, float]:
    """Compute score = w1*(1 - detour_ratio) + w2*capacity_fit + w3*driver_rating + w4*time_slack.

    Returns (score, driver_rating_norm, time_slack_norm).
    """
    detour_component = max(0.0, 1.0 - detour_ratio)
    capacity_component = max(0.0, min(1.0, capacity_fit))
    driver_rating_norm = max(0.0, min(1.0, float(driver_rating) / 5.0))
    time_slack_norm = (
        max(0.0, min(1.0, float(time_slack_hours) / max_slack_hours))
        if max_slack_hours > 0
        else 0.0
    )

    score = (
        weights.w1_detour * detour_component
        + weights.w2_capacity * capacity_component
        + weights.w3_rating * driver_rating_norm
        + weights.w4_slack * time_slack_norm
    )
    return score, driver_rating_norm, time_slack_norm


def evaluate_match(
    trip: Any,
    vehicle: Any,
    freight_request: Any,
    driver_rating: float = DEFAULT_DRIVER_RATING,
    max_detour_ratio: float = DEFAULT_MAX_DETOUR_RATIO,
    avg_speed_kmph: float = DEFAULT_AVG_SPEED_KMPH,
    handling_buffer_minutes: float = DEFAULT_HANDLING_BUFFER_MINUTES,
    weights: MatchWeights = MatchWeights(),
    use_osrm: bool = True,
    route_fetcher: RouteFetcher | None = None,
    osrm_base_url: str = DEFAULT_OSRM_BASE_URL,
) -> MatchEvaluation:
    """Apply hard filters, detour check, and scoring for a trip and freight request."""
    reasons: list[str] = []

    if getattr(trip, "status", "active") != "active":
        reasons.append("trip_not_active")
    if getattr(freight_request, "status", "pending") != "pending":
        reasons.append("request_not_pending")

    allowed_goods = {
        str(item).strip().lower()
        for item in (getattr(vehicle, "allowed_goods_types", None) or [])
    }
    goods_type = str(getattr(freight_request, "goods_type", "")).strip().lower()
    if not goods_type or goods_type not in allowed_goods:
        reasons.append("goods_type_not_allowed")

    free_weight = float(getattr(trip, "free_weight_kg", 0.0))
    free_volume = float(getattr(trip, "free_volume_m3", 0.0))
    req_weight = float(getattr(freight_request, "weight_kg", 0.0))
    req_volume = float(getattr(freight_request, "volume_m3", 0.0))

    if req_weight <= 0 or req_weight > free_weight:
        reasons.append("insufficient_weight_capacity")
    if req_volume <= 0 or req_volume > free_volume:
        reasons.append("insufficient_volume_capacity")

    detour_info = calculate_detour(
        trip,
        freight_request,
        use_osrm=use_osrm,
        route_fetcher=route_fetcher,
        osrm_base_url=osrm_base_url,
    )
    if detour_info["detour_ratio"] > max_detour_ratio:
        reasons.append("detour_exceeds_limit")

    est_arrival = estimate_arrival_time(
        departure_time=trip.departure_time,
        travel_distance_km=detour_info["delivery_distance_km"],
        avg_speed_kmph=avg_speed_kmph,
        handling_buffer_minutes=handling_buffer_minutes,
    )
    deadline_utc = _normalize_dt(freight_request.deadline)
    if est_arrival > deadline_utc:
        reasons.append("arrival_after_deadline")

    weight_fit = (req_weight / free_weight) if free_weight > 0 else 0.0
    volume_fit = (req_volume / free_volume) if free_volume > 0 else 0.0
    capacity_fit = max(0.0, min(1.0, (weight_fit + volume_fit) / 2.0))

    slack_hours = max(0.0, (deadline_utc - est_arrival).total_seconds() / 3600.0)
    score, driver_rating_norm, time_slack_norm = compute_match_score(
        detour_ratio=detour_info["detour_ratio"],
        capacity_fit=capacity_fit,
        driver_rating=driver_rating,
        time_slack_hours=slack_hours,
        weights=weights,
    )

    is_match = len(reasons) == 0
    return MatchEvaluation(
        trip_id=int(getattr(trip, "id", 0) or 0),
        request_id=int(getattr(freight_request, "id", 0) or 0),
        is_match=is_match,
        rejection_reasons=tuple(reasons),
        direct_distance_km=detour_info["direct_distance_km"],
        pooled_distance_km=detour_info["pooled_distance_km"],
        delivery_distance_km=detour_info["delivery_distance_km"],
        detour_km=detour_info["detour_km"],
        detour_ratio=detour_info["detour_ratio"],
        capacity_fit=capacity_fit,
        driver_rating_norm=driver_rating_norm,
        time_slack=time_slack_norm,
        score=score if is_match else 0.0,
        estimated_arrival=est_arrival,
        distance_source=detour_info["distance_source"],
    )


def find_matches_for_request(
    freight_request: Any,
    trips_with_vehicles: Iterable[tuple[Any, Any]],
    driver_ratings: dict[int, float] | None = None,
    **kwargs: Any,
) -> list[MatchEvaluation]:
    """Return compatible trip matches for a freight request, sorted by descending score."""
    ratings = driver_ratings or {}
    matches: list[MatchEvaluation] = []
    for trip, vehicle in trips_with_vehicles:
        driver_id = int(getattr(vehicle, "driver_id", 0) or 0)
        rating = ratings.get(driver_id, DEFAULT_DRIVER_RATING)
        evaluation = evaluate_match(
            trip=trip,
            vehicle=vehicle,
            freight_request=freight_request,
            driver_rating=rating,
            **kwargs,
        )
        if evaluation.is_match:
            matches.append(evaluation)

    matches.sort(key=lambda item: item.score, reverse=True)
    return matches


def suggest_loads_for_trip(
    trip: Any,
    vehicle: Any,
    pending_requests: Iterable[Any],
    driver_rating: float = DEFAULT_DRIVER_RATING,
    **kwargs: Any,
) -> list[MatchEvaluation]:
    """Return pending loads compatible with a trip's remaining capacity, sorted by score."""
    suggestions: list[MatchEvaluation] = []
    for req in pending_requests:
        evaluation = evaluate_match(
            trip=trip,
            vehicle=vehicle,
            freight_request=req,
            driver_rating=driver_rating,
            **kwargs,
        )
        if evaluation.is_match:
            suggestions.append(evaluation)

    suggestions.sort(key=lambda item: item.score, reverse=True)
    return suggestions


def _build_pooled_route_waypoints(
    trip: Any, selected_requests: Sequence[Any]
) -> tuple[list[Coord], dict[int, int]]:
    """Order pooled pickup/drop stops along the trip origin->dest progression."""
    origin: Coord = (float(trip.origin_lat), float(trip.origin_lng))
    dest: Coord = (float(trip.dest_lat), float(trip.dest_lng))

    stops: list[tuple[float, str, int, Coord]] = []
    for req in selected_requests:
        req_id = int(getattr(req, "id", 0) or 0)
        pickup: Coord = (float(req.pickup_lat), float(req.pickup_lng))
        drop: Coord = (float(req.drop_lat), float(req.drop_lng))
        pickup_prog = haversine_km(origin[0], origin[1], pickup[0], pickup[1])
        drop_prog = max(
            pickup_prog, haversine_km(origin[0], origin[1], drop[0], drop[1])
        )
        stops.append((pickup_prog, "pickup", req_id, pickup))
        stops.append((drop_prog, "drop", req_id, drop))

    stops.sort(key=lambda item: (item[0], 0 if item[1] == "pickup" else 1))

    waypoints: list[Coord] = [origin]
    drop_waypoint_index: dict[int, int] = {}
    for _, kind, req_id, coord in stops:
        waypoints.append(coord)
        if kind == "drop":
            drop_waypoint_index[req_id] = len(waypoints) - 1
    waypoints.append(dest)
    return waypoints, drop_waypoint_index


def pool_loads_for_trip(
    trip: Any,
    vehicle: Any,
    freight_requests: Iterable[Any],
    driver_rating: float = DEFAULT_DRIVER_RATING,
    max_detour_ratio: float = DEFAULT_MAX_DETOUR_RATIO,
    avg_speed_kmph: float = DEFAULT_AVG_SPEED_KMPH,
    handling_buffer_minutes: float = DEFAULT_HANDLING_BUFFER_MINUTES,
    weights: MatchWeights = MatchWeights(),
    use_osrm: bool = True,
    route_fetcher: RouteFetcher | None = None,
    osrm_base_url: str = DEFAULT_OSRM_BASE_URL,
) -> PooledTripPlan:
    """Greedily pack compatible loads into a trip's remaining capacity without breaking deadlines."""
    origin: Coord = (float(trip.origin_lat), float(trip.origin_lng))
    dest: Coord = (float(trip.dest_lat), float(trip.dest_lng))
    direct_km, _ = get_route_distance_km(
        [origin, dest],
        use_osrm=use_osrm,
        osrm_base_url=osrm_base_url,
        route_fetcher=route_fetcher,
    )

    candidates: list[tuple[Any, MatchEvaluation]] = []
    rejected: list[MatchEvaluation] = []

    for req in freight_requests:
        evaluation = evaluate_match(
            trip=trip,
            vehicle=vehicle,
            freight_request=req,
            driver_rating=driver_rating,
            max_detour_ratio=max_detour_ratio,
            avg_speed_kmph=avg_speed_kmph,
            handling_buffer_minutes=handling_buffer_minutes,
            weights=weights,
            use_osrm=use_osrm,
            route_fetcher=route_fetcher,
            osrm_base_url=osrm_base_url,
        )
        if evaluation.is_match:
            candidates.append((req, evaluation))
        else:
            rejected.append(evaluation)

    free_weight = float(getattr(trip, "free_weight_kg", 0.0))
    free_volume = float(getattr(trip, "free_volume_m3", 0.0))

    # Rank candidates by score-to-capacity-cost density (knapsack greedy heuristic).
    def _density(item: tuple[Any, MatchEvaluation]) -> tuple[float, float]:
        req, ev = item
        weight_frac = (float(req.weight_kg) / free_weight) if free_weight > 0 else 1.0
        vol_frac = (float(req.volume_m3) / free_volume) if free_volume > 0 else 1.0
        binding_frac = max(weight_frac, vol_frac, 1e-6)
        return (ev.score / binding_frac, ev.score)

    candidates.sort(key=_density, reverse=True)

    selected_reqs: list[Any] = []
    selected_evals: list[MatchEvaluation] = []
    rem_weight = free_weight
    rem_volume = free_volume
    current_pooled_km = direct_km

    for req, ev in candidates:
        req_w = float(req.weight_kg)
        req_v = float(req.volume_m3)
        if req_w > rem_weight or req_v > rem_volume:
            rejected.append(
                MatchEvaluation(
                    trip_id=ev.trip_id,
                    request_id=ev.request_id,
                    is_match=False,
                    rejection_reasons=("insufficient_remaining_pool_capacity",),
                    direct_distance_km=ev.direct_distance_km,
                    pooled_distance_km=ev.pooled_distance_km,
                    delivery_distance_km=ev.delivery_distance_km,
                    detour_km=ev.detour_km,
                    detour_ratio=ev.detour_ratio,
                )
            )
            continue

        trial_reqs = [*selected_reqs, req]
        waypoints, drop_idx = _build_pooled_route_waypoints(trip, trial_reqs)
        trial_pooled_km, _ = get_route_distance_km(
            waypoints,
            use_osrm=use_osrm,
            osrm_base_url=osrm_base_url,
            route_fetcher=route_fetcher,
        )
        trial_detour_km = max(0.0, trial_pooled_km - direct_km)
        trial_detour_ratio = (
            (trial_detour_km / direct_km) if direct_km > 0 else float("inf")
        )
        if trial_detour_ratio > max_detour_ratio:
            rejected.append(
                MatchEvaluation(
                    trip_id=ev.trip_id,
                    request_id=ev.request_id,
                    is_match=False,
                    rejection_reasons=("pooled_detour_exceeds_limit",),
                    direct_distance_km=direct_km,
                    pooled_distance_km=trial_pooled_km,
                    detour_km=trial_detour_km,
                    detour_ratio=trial_detour_ratio,
                )
            )
            continue

        # Ensure every already-selected and candidate request still meets its deadline.
        deadlines_ok = True
        for r in trial_reqs:
            r_id = int(getattr(r, "id", 0) or 0)
            stop_idx = drop_idx[r_id]
            leg_km, _ = get_route_distance_km(
                waypoints[: stop_idx + 1],
                use_osrm=use_osrm,
                osrm_base_url=osrm_base_url,
                route_fetcher=route_fetcher,
            )
            arr = estimate_arrival_time(
                departure_time=trip.departure_time,
                travel_distance_km=leg_km,
                avg_speed_kmph=avg_speed_kmph,
                handling_buffer_minutes=handling_buffer_minutes,
            )
            if arr > _normalize_dt(r.deadline):
                deadlines_ok = False
                break

        if not deadlines_ok:
            rejected.append(
                MatchEvaluation(
                    trip_id=ev.trip_id,
                    request_id=ev.request_id,
                    is_match=False,
                    rejection_reasons=("pooled_arrival_breaks_deadline",),
                    direct_distance_km=direct_km,
                    pooled_distance_km=trial_pooled_km,
                    detour_km=trial_detour_km,
                    detour_ratio=trial_detour_ratio,
                )
            )
            continue

        selected_reqs.append(req)
        selected_evals.append(ev)
        rem_weight -= req_w
        rem_volume -= req_v
        current_pooled_km = trial_pooled_km

    total_detour_km = max(0.0, current_pooled_km - direct_km) if selected_reqs else 0.0
    total_detour_ratio = (
        (total_detour_km / direct_km) if (selected_reqs and direct_km > 0) else 0.0
    )

    return PooledTripPlan(
        trip_id=int(getattr(trip, "id", 0) or 0),
        selected_matches=tuple(selected_evals),
        rejected_matches=tuple(rejected),
        total_allocated_weight_kg=free_weight - rem_weight,
        total_allocated_volume_m3=free_volume - rem_volume,
        remaining_weight_kg=rem_weight,
        remaining_volume_m3=rem_volume,
        direct_distance_km=direct_km,
        pooled_distance_km=current_pooled_km if selected_reqs else direct_km,
        total_detour_km=total_detour_km,
        total_detour_ratio=total_detour_ratio,
    )
