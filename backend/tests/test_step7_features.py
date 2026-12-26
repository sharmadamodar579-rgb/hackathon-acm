from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import create_app
from database import init_db
from models import FreightRequest, Trip, User, Vehicle
from seed import seed_database


@pytest.fixture()
def step7_context(tmp_path):
    db_file = tmp_path / "test_step7.db"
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


def test_phone_otp_login_and_driver_kyc_badge_in_matches(step7_context):
    _, Session, client = step7_context

    # Request OTP
    otp_req = client.post("/api/auth/request-otp", json={"phone": "+919900112233"})
    assert otp_req.status_code == 200
    assert otp_req.get_json()["demo_otp"] == "1234"

    # Reject wrong OTP
    bad_verify = client.post(
        "/api/auth/verify-otp",
        json={"phone": "+919900112233", "otp": "9999", "role": "driver"},
    )
    assert bad_verify.status_code == 403

    # Verify new driver -> starts unverified with a starter vehicle
    ok_verify = client.post(
        "/api/auth/verify-otp",
        json={
            "phone": "+919900112233",
            "otp": "1234",
            "role": "driver",
            "name": "Mahesh Yadav",
        },
    )
    assert ok_verify.status_code == 200
    data = ok_verify.get_json()
    driver_id = data["user"]["id"]
    vehicle_id = data["vehicles"][0]["id"]
    assert data["user"]["is_verified"] is False

    # Publish a trip from the unverified driver
    dep = (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()
    trip_resp = client.post(
        "/api/trips",
        json={
            "vehicle_id": vehicle_id,
            "origin_name": "Bhopal Krishi Upaj Mandi",
            "origin_lat": 23.2599,
            "origin_lng": 77.4126,
            "dest_name": "Indore Choithram Mandi",
            "dest_lat": 22.7196,
            "dest_lng": 75.8577,
            "departure_time": dep,
            "base_trip_cost": 3100.0,
        },
    )
    assert trip_resp.status_code == 201
    new_trip_id = trip_resp.get_json()["id"]
    assert trip_resp.get_json()["driver_is_verified"] is False

    # Before KYC: match shows driver_is_verified == False
    with Session() as s:
        load = (
            s.query(FreightRequest)
            .filter(FreightRequest.pickup_name.contains("Sehore"))
            .first()
        )
        load_id = load.id

    matches_before = client.get(f"/api/loads/{load_id}/matches").get_json()["matches"]
    m_before = next(m for m in matches_before if m["trip"]["id"] == new_trip_id)
    assert m_before["trip"]["driver_is_verified"] is False

    # Submit Driver KYC -> marks driver verified
    kyc_resp = client.post(
        f"/api/drivers/{driver_id}/kyc",
        json={
            "licence_number": "MP04-2021-009911",
            "vehicle_rc_number": "MP04-LA-4455",
        },
    )
    assert kyc_resp.status_code == 200
    assert kyc_resp.get_json()["user"]["is_verified"] is True
    assert kyc_resp.get_json()["user"]["kyc"]["vehicle_rc_number"] == "MP04-LA-4455"

    # After KYC: match results display driver_is_verified == True
    matches_after = client.get(f"/api/loads/{load_id}/matches").get_json()["matches"]
    m_after = next(m for m in matches_after if m["trip"]["id"] == new_trip_id)
    assert m_after["trip"]["driver_is_verified"] is True


def test_cancel_restores_capacity_and_auto_rematches_pending_load(step7_context):
    _, Session, client = step7_context

    with Session() as s:
        vehicle = s.query(Vehicle).first()
        farmers = s.query(User).filter(User.role == "farmer").all()
        now = datetime.now(timezone.utc)

        # Trip with 500kg free capacity
        trip = Trip(
            vehicle_id=vehicle.id,
            origin_name="Bhopal Krishi Upaj Mandi",
            origin_lat=23.2599,
            origin_lng=77.4126,
            dest_name="Indore Choithram Mandi",
            dest_lat=22.7196,
            dest_lng=75.8577,
            departure_time=now + timedelta(hours=5),
            free_weight_kg=500.0,
            free_volume_m3=3.5,
            base_trip_cost=3000.0,
            status="active",
            is_return_trip=False,
        )
        load_a = FreightRequest(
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
            deadline=now + timedelta(hours=24),
            status="pending",
        )
        load_b = FreightRequest(
            customer_id=farmers[1].id,
            pickup_name="Ashta Bypass Chowk",
            pickup_lat=23.0218,
            pickup_lng=76.7219,
            drop_name="Indore Choithram Mandi",
            drop_lat=22.7196,
            drop_lng=75.8577,
            goods_type="grain",
            weight_kg=350.0,
            volume_m3=1.8,
            deadline=now + timedelta(hours=24),
            status="pending",
        )
        s.add_all([trip, load_a, load_b])
        s.commit()
        trip_id, load_a_id, load_b_id = trip.id, load_a.id, load_b.id

    # Book load_a -> trip drops to 100kg / 1.5m3 (too small for load_b 350kg)
    book_a = client.post(
        "/api/bookings", json={"trip_id": trip_id, "request_id": load_a_id}
    )
    assert book_a.status_code == 201
    booking_id = book_a.get_json()["booking"]["id"]
    assert book_a.get_json()["trip_remaining"]["free_weight_kg"] == pytest.approx(100.0)

    # Confirm load_b cannot book while load_a occupies space
    conflict = client.post(
        "/api/bookings", json={"trip_id": trip_id, "request_id": load_b_id}
    )
    assert conflict.status_code == 409

    # Cancel booking -> capacity restores to 500kg / 3.5m3 and load_b is auto-suggested
    cancel_resp = client.post(f"/api/bookings/{booking_id}/cancel")
    assert cancel_resp.status_code == 200
    cancel_data = cancel_resp.get_json()
    assert cancel_data["booking"]["status"] == "cancelled"
    assert cancel_data["trip_remaining"]["free_weight_kg"] == pytest.approx(500.0)
    assert cancel_data["trip_remaining"]["free_volume_m3"] == pytest.approx(3.5)

    suggested_ids = [item["load"]["id"] for item in cancel_data["suggested_loads"]]
    assert load_b_id in suggested_ids
    assert load_a_id not in suggested_ids


def test_post_delivery_rating_updates_driver_score_in_matching(step7_context):
    _, Session, client = step7_context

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
        other_load = FreightRequest(
            customer_id=load.customer_id,
            pickup_name="Sehore Mandi Gate",
            pickup_lat=23.2032,
            pickup_lng=77.0844,
            drop_name="Indore Choithram Mandi",
            drop_lat=22.7196,
            drop_lng=75.8577,
            goods_type="grain",
            weight_kg=150.0,
            volume_m3=0.9,
            deadline=datetime.now(timezone.utc) + timedelta(hours=24),
            status="pending",
        )
        s.add(other_load)
        s.commit()
        trip_id = trip.id
        load_id = load.id
        other_load_id = other_load.id

    # Baseline match score before rating (default driver rating = 4.0)
    before_matches = client.get(f"/api/loads/{other_load_id}/matches").get_json()["matches"]
    before_entry = next(m for m in before_matches if m["trip"]["id"] == trip_id)
    assert before_entry["driver_rating"] == 4.0
    score_before = before_entry["score"]

    # Book and deliver first load
    book_resp = client.post(
        "/api/bookings", json={"trip_id": trip_id, "request_id": load_id}
    )
    booking_id = book_resp.get_json()["booking"]["id"]
    otp = book_resp.get_json()["booking"]["delivery_otp"]

    # Rating blocked before delivery
    early_rate = client.post(
        f"/api/bookings/{booking_id}/rating",
        json={"score": 5, "comment": "Too early"},
    )
    assert early_rate.status_code == 409

    client.patch(f"/api/bookings/{booking_id}/status", json={"status": "Picked up"})
    client.patch(f"/api/bookings/{booking_id}/status", json={"status": "In transit"})
    client.patch(
        f"/api/bookings/{booking_id}/status",
        json={"status": "Delivered", "delivery_otp": otp},
    )

    # Submit 5-star rating -> driver average becomes 5.0
    rate_resp = client.post(
        f"/api/bookings/{booking_id}/rating",
        json={"score": 5, "comment": "Smooth delivery"},
    )
    assert rate_resp.status_code == 201
    assert rate_resp.get_json()["driver_rating"]["average_score"] == 5.0

    # Duplicate rating blocked
    dup_rate = client.post(
        f"/api/bookings/{booking_id}/rating",
        json={"score": 4},
    )
    assert dup_rate.status_code == 409

    # Subsequent match score reflects updated 5.0 rating
    after_matches = client.get(f"/api/loads/{other_load_id}/matches").get_json()["matches"]
    after_entry = next(m for m in after_matches if m["trip"]["id"] == trip_id)
    assert after_entry["driver_rating"] == 5.0
    assert after_entry["score"] > score_before
