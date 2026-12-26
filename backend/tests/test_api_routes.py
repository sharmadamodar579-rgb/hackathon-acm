from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import create_app
from database import init_db
from models import FreightRequest, Trip, User, Vehicle
from seed import seed_database


@pytest.fixture()
def api_context(tmp_path):
    db_file = tmp_path / "test_api.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    init_db(engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSession() as session:
        seed_database(session=session)

    app = create_app(
        {
            "TESTING": True,
            "SESSION_FACTORY": TestingSession,
            "USE_OSRM": False,
        }
    )
    yield app, TestingSession, app.test_client()
    engine.dispose()


def test_create_and_list_trips_with_return_filter(api_context):
    _, Session, client = api_context
    with Session() as s:
        vehicle = s.query(Vehicle).first()
        vehicle_id = vehicle.id

    dep = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    create_resp = client.post(
        "/api/trips",
        json={
            "vehicle_id": vehicle_id,
            "origin_name": "Indore Mandi",
            "origin_lat": 22.7196,
            "origin_lng": 75.8577,
            "dest_name": "Bhopal Mandi",
            "dest_lat": 23.2599,
            "dest_lng": 77.4126,
            "departure_time": dep,
            "base_trip_cost": 2700.0,
            "is_return_trip": True,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.get_json()
    assert created["is_return_trip"] is True
    assert created["status"] == "active"

    all_trips = client.get("/api/trips").get_json()["trips"]
    assert len(all_trips) == 5

    return_trips = client.get("/api/trips?is_return_trip=true").get_json()["trips"]
    assert len(return_trips) == 2
    assert all(t["is_return_trip"] is True for t in return_trips)

    outbound_trips = client.get("/api/trips?is_return_trip=false").get_json()["trips"]
    assert len(outbound_trips) == 3
    assert all(t["is_return_trip"] is False for t in outbound_trips)


def test_create_list_loads_and_get_ranked_matches(api_context):
    _, Session, client = api_context
    with Session() as s:
        farmer = s.query(User).filter(User.role == "farmer").first()
        farmer_id = farmer.id

    deadline = (datetime.now(timezone.utc) + timedelta(hours=36)).isoformat()
    post_resp = client.post(
        "/api/loads",
        json={
            "customer_id": farmer_id,
            "pickup_name": "Sehore Mandi Gate",
            "pickup_lat": 23.2032,
            "pickup_lng": 77.0844,
            "drop_name": "Indore Choithram Mandi",
            "drop_lat": 22.7196,
            "drop_lng": 75.8577,
            "goods_type": "vegetables",
            "weight_kg": 220.0,
            "volume_m3": 1.2,
            "deadline": deadline,
        },
    )
    assert post_resp.status_code == 201
    created_load = post_resp.get_json()
    assert created_load["status"] == "pending"

    list_resp = client.get(f"/api/loads?customer_id={farmer_id}")
    assert list_resp.status_code == 200
    assert len(list_resp.get_json()["loads"]) >= 1

    match_resp = client.get(f"/api/loads/{created_load['id']}/matches")
    assert match_resp.status_code == 200
    body = match_resp.get_json()
    matches = body["matches"]
    assert len(matches) >= 1
    assert matches[0]["estimated_cost_share"] > 0
    scores = [m["score"] for m in matches]
    assert scores == sorted(scores, reverse=True)


def test_booking_and_status_lifecycle_with_otp_verification(api_context):
    _, Session, client = api_context
    with Session() as s:
        trip = (
            s.query(Trip)
            .filter(Trip.origin_name.contains("Bhopal"), Trip.dest_name.contains("Indore"))
            .first()
        )
        load = (
            s.query(FreightRequest)
            .filter(
                FreightRequest.pickup_name.contains("Sehore"),
                FreightRequest.drop_name.contains("Indore"),
            )
            .first()
        )
        orig_weight = trip.free_weight_kg
        orig_volume = trip.free_volume_m3
        load_weight = load.weight_kg
        load_volume = load.volume_m3
        trip_id = trip.id
        load_id = load.id

    book_resp = client.post(
        "/api/bookings", json={"trip_id": trip_id, "request_id": load_id}
    )
    assert book_resp.status_code == 201
    book_data = book_resp.get_json()
    booking_id = book_data["booking"]["id"]
    otp = book_data["booking"]["delivery_otp"]
    assert len(otp) == 4
    assert book_data["trip_remaining"]["free_weight_kg"] == pytest.approx(
        orig_weight - load_weight
    )
    assert book_data["trip_remaining"]["free_volume_m3"] == pytest.approx(
        orig_volume - load_volume
    )

    # Cannot skip directly to Delivered
    skip_resp = client.patch(
        f"/api/bookings/{booking_id}/status",
        json={"status": "Delivered", "delivery_otp": otp},
    )
    assert skip_resp.status_code == 400

    # Booked -> Picked up -> In transit
    r1 = client.patch(
        f"/api/bookings/{booking_id}/status", json={"status": "Picked up"}
    )
    assert r1.status_code == 200
    assert r1.get_json()["booking"]["status"] == "picked_up"

    r2 = client.patch(
        f"/api/bookings/{booking_id}/status", json={"status": "In transit"}
    )
    assert r2.status_code == 200
    assert r2.get_json()["booking"]["status"] == "in_transit"

    # Delivered requires valid OTP
    missing_otp = client.patch(
        f"/api/bookings/{booking_id}/status", json={"status": "Delivered"}
    )
    assert missing_otp.status_code == 400

    wrong_otp = client.patch(
        f"/api/bookings/{booking_id}/status",
        json={"status": "Delivered", "delivery_otp": "0000"},
    )
    assert wrong_otp.status_code == 403

    ok_delivered = client.patch(
        f"/api/bookings/{booking_id}/status",
        json={"status": "Delivered", "delivery_otp": otp},
    )
    assert ok_delivered.status_code == 200
    assert ok_delivered.get_json()["booking"]["status"] == "delivered"

    with Session() as s:
        updated_load = s.get(FreightRequest, load_id)
        assert updated_load.status == "delivered"


def test_atomic_capacity_locking_prevents_concurrent_double_booking(api_context):
    app, Session, _ = api_context

    with Session() as s:
        vehicle = s.query(Vehicle).first()
        farmers = s.query(User).filter(User.role == "farmer").all()
        now = datetime.now(timezone.utc)

        # Trip with space for ONLY ONE of two 400kg requests (max 500kg free)
        tight_trip = Trip(
            vehicle_id=vehicle.id,
            origin_name="Bhopal Krishi Upaj Mandi",
            origin_lat=23.2599,
            origin_lng=77.4126,
            dest_name="Indore Choithram Mandi",
            dest_lat=22.7196,
            dest_lng=75.8577,
            departure_time=now + timedelta(hours=5),
            free_weight_kg=500.0,
            free_volume_m3=3.0,
            base_trip_cost=3000.0,
            status="active",
            is_return_trip=False,
        )
        req_1 = FreightRequest(
            customer_id=farmers[0].id,
            pickup_name="Sehore Mandi Gate",
            pickup_lat=23.2032,
            pickup_lng=77.0844,
            drop_name="Indore Choithram Mandi",
            drop_lat=22.7196,
            drop_lng=75.8577,
            goods_type="grain",
            weight_kg=400.0,
            volume_m3=2.0,
            deadline=now + timedelta(hours=20),
            status="pending",
        )
        req_2 = FreightRequest(
            customer_id=farmers[1].id,
            pickup_name="Ashta Bypass Chowk",
            pickup_lat=23.0218,
            pickup_lng=76.7219,
            drop_name="Indore Choithram Mandi",
            drop_lat=22.7196,
            drop_lng=75.8577,
            goods_type="grain",
            weight_kg=400.0,
            volume_m3=2.0,
            deadline=now + timedelta(hours=20),
            status="pending",
        )
        s.add_all([tight_trip, req_1, req_2])
        s.commit()
        trip_id = tight_trip.id
        req_ids = [req_1.id, req_2.id]

    barrier = threading.Barrier(2)

    def attempt_booking(req_id: int) -> int:
        local_client = app.test_client()
        barrier.wait()
        resp = local_client.post(
            "/api/bookings", json={"trip_id": trip_id, "request_id": req_id}
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt_booking, req_ids))

    assert sorted(statuses) == [201, 409]

    with Session() as s:
        refreshed_trip = s.get(Trip, trip_id)
        assert refreshed_trip.free_weight_kg == pytest.approx(100.0)
        assert refreshed_trip.free_volume_m3 == pytest.approx(1.0)
