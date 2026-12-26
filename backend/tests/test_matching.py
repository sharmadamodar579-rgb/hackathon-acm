from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.error import URLError

import pytest

from services.matching import (
    MatchWeights,
    compute_match_score,
    evaluate_match,
    find_matches_for_request,
    get_route_distance_km,
    haversine_km,
    pool_loads_for_trip,
)
from services.pricing import split_trip_costs


@dataclass
class FakeVehicle:
    id: int
    driver_id: int
    vehicle_type: str = "Mahindra Bolero Pik-Up"
    max_weight_kg: float = 1500.0
    max_volume_m3: float = 7.5
    allowed_goods_types: list[str] = field(
        default_factory=lambda: ["vegetables", "grain", "fertilizer", "packaged"]
    )


@dataclass
class FakeTrip:
    id: int
    vehicle_id: int
    origin_name: str
    origin_lat: float
    origin_lng: float
    dest_name: str
    dest_lat: float
    dest_lng: float
    departure_time: datetime
    free_weight_kg: float
    free_volume_m3: float
    base_trip_cost: float = 3200.0
    status: str = "active"
    is_return_trip: bool = False


@dataclass
class FakeRequest:
    id: int
    customer_id: int
    pickup_name: str
    pickup_lat: float
    pickup_lng: float
    drop_name: str
    drop_lat: float
    drop_lng: float
    goods_type: str
    weight_kg: float
    volume_m3: float
    deadline: datetime
    status: str = "pending"


BHOPAL = ("Bhopal", 23.2599, 77.4126)
SEHORE = ("Sehore", 23.2032, 77.0844)
ASHTA = ("Ashta", 23.0218, 76.7219)
DEWAS = ("Dewas", 22.9676, 76.0534)
INDORE = ("Indore", 22.7196, 75.8577)
ITARSI = ("Itarsi (Off-Corridor)", 22.6149, 77.7629)


def _make_bhopal_indore_trip(
    free_weight_kg: float = 1000.0,
    free_volume_m3: float = 6.0,
    departure_offset_hours: float = 2.0,
) -> tuple[FakeTrip, FakeVehicle]:
    now = datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc)
    vehicle = FakeVehicle(id=1, driver_id=10)
    trip = FakeTrip(
        id=1,
        vehicle_id=1,
        origin_name=BHOPAL[0],
        origin_lat=BHOPAL[1],
        origin_lng=BHOPAL[2],
        dest_name=INDORE[0],
        dest_lat=INDORE[1],
        dest_lng=INDORE[2],
        departure_time=now + timedelta(hours=departure_offset_hours),
        free_weight_kg=free_weight_kg,
        free_volume_m3=free_volume_m3,
        base_trip_cost=3200.0,
    )
    return trip, vehicle


def test_valid_corridor_match_and_scoring_formula():
    trip, vehicle = _make_bhopal_indore_trip(free_weight_kg=1000.0, free_volume_m3=6.0)
    req = FakeRequest(
        id=101,
        customer_id=20,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="vegetables",
        weight_kg=500.0,
        volume_m3=3.0,
        deadline=trip.departure_time + timedelta(hours=12),
    )

    weights = MatchWeights(w1_detour=0.35, w2_capacity=0.30, w3_rating=0.20, w4_slack=0.15)
    ev = evaluate_match(
        trip=trip,
        vehicle=vehicle,
        freight_request=req,
        driver_rating=4.5,
        weights=weights,
        use_osrm=False,
    )

    assert ev.is_match is True
    assert ev.rejection_reasons == ()
    assert ev.detour_ratio <= 0.10
    assert ev.capacity_fit == pytest.approx(0.5, rel=1e-4)
    assert ev.driver_rating_norm == pytest.approx(0.9, rel=1e-4)
    assert ev.distance_source == "haversine"

    expected_slack_hours = (req.deadline - ev.estimated_arrival).total_seconds() / 3600.0
    expected_score, _, _ = compute_match_score(
        detour_ratio=ev.detour_ratio,
        capacity_fit=ev.capacity_fit,
        driver_rating=4.5,
        time_slack_hours=expected_slack_hours,
        weights=weights,
    )
    assert ev.score == pytest.approx(expected_score, rel=1e-6)


def test_find_matches_ranks_higher_score_first():
    trip_good, veh_good = _make_bhopal_indore_trip(free_weight_kg=500.0, free_volume_m3=3.0)
    trip_good.id = 1
    veh_good.driver_id = 11

    trip_loose, veh_loose = _make_bhopal_indore_trip(free_weight_kg=2500.0, free_volume_m3=12.0)
    trip_loose.id = 2
    veh_loose.id = 2
    veh_loose.driver_id = 12

    req = FakeRequest(
        id=102,
        customer_id=20,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=450.0,
        volume_m3=2.5,
        deadline=trip_good.departure_time + timedelta(hours=10),
    )

    matches = find_matches_for_request(
        freight_request=req,
        trips_with_vehicles=[(trip_loose, veh_loose), (trip_good, veh_good)],
        driver_ratings={11: 4.8, 12: 3.5},
        use_osrm=False,
    )

    assert [m.trip_id for m in matches] == [1, 2]
    assert matches[0].score > matches[1].score


def test_rejects_overloaded_weight_and_volume():
    trip, vehicle = _make_bhopal_indore_trip(free_weight_kg=400.0, free_volume_m3=2.0)
    heavy_req = FakeRequest(
        id=103,
        customer_id=21,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=450.0,
        volume_m3=2.5,
        deadline=trip.departure_time + timedelta(hours=12),
    )

    ev = evaluate_match(trip, vehicle, heavy_req, use_osrm=False)

    assert ev.is_match is False
    assert "insufficient_weight_capacity" in ev.rejection_reasons
    assert "insufficient_volume_capacity" in ev.rejection_reasons
    assert ev.score == 0.0


def test_rejects_disallowed_goods_and_missed_deadline():
    trip, vehicle = _make_bhopal_indore_trip(free_weight_kg=1000.0, free_volume_m3=6.0)
    vehicle.allowed_goods_types = ["grain", "packaged"]

    bad_req = FakeRequest(
        id=104,
        customer_id=22,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="livestock",
        weight_kg=200.0,
        volume_m3=1.5,
        deadline=trip.departure_time + timedelta(hours=1),
    )

    ev = evaluate_match(trip, vehicle, bad_req, use_osrm=False)

    assert ev.is_match is False
    assert "goods_type_not_allowed" in ev.rejection_reasons
    assert "arrival_after_deadline" in ev.rejection_reasons


def test_rejects_excessive_detour_over_10_percent():
    trip, vehicle = _make_bhopal_indore_trip(free_weight_kg=1000.0, free_volume_m3=6.0)
    detour_req = FakeRequest(
        id=105,
        customer_id=23,
        pickup_name=ITARSI[0],
        pickup_lat=ITARSI[1],
        pickup_lng=ITARSI[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=250.0,
        volume_m3=1.2,
        deadline=trip.departure_time + timedelta(hours=24),
    )

    ev = evaluate_match(trip, vehicle, detour_req, use_osrm=False)

    assert ev.is_match is False
    assert ev.detour_ratio > 0.10
    assert "detour_exceeds_limit" in ev.rejection_reasons


def test_osrm_fallback_to_haversine_when_offline():
    waypoints = [(BHOPAL[1], BHOPAL[2]), (INDORE[1], INDORE[2])]

    def failing_fetcher(_coords):
        raise URLError("offline")

    dist_km, source = get_route_distance_km(
        waypoints, use_osrm=True, route_fetcher=failing_fetcher
    )
    expected_haversine = haversine_km(BHOPAL[1], BHOPAL[2], INDORE[1], INDORE[2])

    assert source == "haversine"
    assert dist_km == pytest.approx(expected_haversine, rel=1e-6)

    mocked_km, mocked_source = get_route_distance_km(
        waypoints, use_osrm=True, route_fetcher=lambda _coords: 192.5
    )
    assert mocked_source == "osrm"
    assert mocked_km == pytest.approx(192.5)


def test_pool_loads_packs_compatible_requests_within_capacity_and_deadlines():
    trip, vehicle = _make_bhopal_indore_trip(free_weight_kg=700.0, free_volume_m3=4.0)
    dep = trip.departure_time

    r1 = FakeRequest(
        id=1,
        customer_id=30,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=INDORE[0],
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="vegetables",
        weight_kg=300.0,
        volume_m3=1.5,
        deadline=dep + timedelta(hours=10),
    )
    r2 = FakeRequest(
        id=2,
        customer_id=31,
        pickup_name=ASHTA[0],
        pickup_lat=ASHTA[1],
        pickup_lng=ASHTA[2],
        drop_name=DEWAS[0],
        drop_lat=DEWAS[1],
        drop_lng=DEWAS[2],
        goods_type="grain",
        weight_kg=350.0,
        volume_m3=1.8,
        deadline=dep + timedelta(hours=12),
    )
    r3_over_pool = FakeRequest(
        id=3,
        customer_id=32,
        pickup_name=SEHORE[0],
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name=DEWAS[0],
        drop_lat=DEWAS[1],
        drop_lng=DEWAS[2],
        goods_type="packaged",
        weight_kg=250.0,
        volume_m3=1.5,
        deadline=dep + timedelta(hours=12),
    )

    plan = pool_loads_for_trip(
        trip=trip,
        vehicle=vehicle,
        freight_requests=[r1, r2, r3_over_pool],
        driver_rating=4.5,
        use_osrm=False,
    )

    selected_ids = {m.request_id for m in plan.selected_matches}
    assert len(selected_ids) == 2
    assert plan.total_allocated_weight_kg <= trip.free_weight_kg
    assert plan.total_allocated_volume_m3 <= trip.free_volume_m3
    assert plan.total_detour_ratio <= 0.10
    assert len(plan.rejected_matches) == 1


def test_cost_splitting_weight_distance_plus_equal_detour():
    dep = datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc)
    load_a = FakeRequest(
        id=1,
        customer_id=40,
        pickup_name="Sehore",
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name="Indore",
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=200.0,
        volume_m3=1.0,
        deadline=dep,
    )
    load_b = FakeRequest(
        id=2,
        customer_id=41,
        pickup_name="Ashta",
        pickup_lat=ASHTA[1],
        pickup_lng=ASHTA[2],
        drop_name="Indore",
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=400.0,
        volume_m3=1.5,
        deadline=dep,
    )

    summary = split_trip_costs(
        base_trip_cost=3000.0,
        loads=[load_a, load_b],
        direct_distance_km=200.0,
        detour_distance_km=10.0,
        load_distances_km={1: 100.0, 2: 100.0},
        vehicle_max_weight_kg=1000.0,
        vehicle_max_volume_m3=10.0,
    )

    # weight_util = 0.6 > volume_util = 0.25 -> weight is binding
    assert summary.binding_dimension == "weight"
    # detour_cost = 10 * (3000 / 200) = 150 -> 75 each
    assert summary.detour_cost == pytest.approx(150.0)
    assert summary.total_cost == pytest.approx(3150.0)

    share_a, share_b = summary.shares
    # Load A usage = 200*100 = 20,000 (1/3 of 3000 = 1000) + 75 detour = 1075
    # Load B usage = 400*100 = 40,000 (2/3 of 3000 = 2000) + 75 detour = 2075
    assert share_a.base_share == pytest.approx(1000.0)
    assert share_a.detour_share == pytest.approx(75.0)
    assert share_a.total_cost_share == pytest.approx(1075.0)

    assert share_b.base_share == pytest.approx(2000.0)
    assert share_b.detour_share == pytest.approx(75.0)
    assert share_b.total_cost_share == pytest.approx(2075.0)


def test_cost_splitting_switches_to_volume_when_binding():
    dep = datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc)
    light_bulky = FakeRequest(
        id=1,
        customer_id=50,
        pickup_name="Sehore",
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name="Indore",
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="packaged",
        weight_kg=100.0,
        volume_m3=4.0,
        deadline=dep,
    )
    dense_small = FakeRequest(
        id=2,
        customer_id=51,
        pickup_name="Sehore",
        pickup_lat=SEHORE[1],
        pickup_lng=SEHORE[2],
        drop_name="Indore",
        drop_lat=INDORE[1],
        drop_lng=INDORE[2],
        goods_type="grain",
        weight_kg=300.0,
        volume_m3=1.0,
        deadline=dep,
    )

    summary = split_trip_costs(
        base_trip_cost=2500.0,
        loads=[light_bulky, dense_small],
        direct_distance_km=150.0,
        detour_distance_km=0.0,
        load_distances_km={1: 100.0, 2: 100.0},
        vehicle_max_weight_kg=1500.0,
        vehicle_max_volume_m3=6.0,
    )

    # weight_util = 400/1500 = 0.267; volume_util = 5/6 = 0.833 -> volume is binding
    assert summary.binding_dimension == "volume"
    share_bulky, share_dense = summary.shares
    assert share_bulky.base_share == pytest.approx(2000.0)
    assert share_dense.base_share == pytest.approx(500.0)
