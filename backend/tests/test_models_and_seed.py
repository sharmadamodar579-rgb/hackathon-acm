from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from database import Base, init_db
from models import Booking, FreightRequest, Rating, Trip, User, Vehicle
from seed import seed_database


@pytest.fixture()
def db_session():
    test_engine = create_engine("sqlite:///:memory:")
    init_db(test_engine)
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def test_seed_populates_expected_corridor_counts(db_session):
    result = seed_database(session=db_session)

    assert result["skipped"] == 0
    assert db_session.query(User).count() == 5
    assert db_session.query(Vehicle).count() == 3
    assert db_session.query(Trip).count() == 4
    assert db_session.query(FreightRequest).count() == 5

    return_trips = db_session.query(Trip).filter(Trip.is_return_trip.is_(True)).all()
    assert len(return_trips) == 1
    assert "Indore" in return_trips[0].origin_name
    assert "Bhopal" in return_trips[0].dest_name

    # Idempotent re-run should not fail or duplicate rows
    second = seed_database(session=db_session)
    assert second["skipped"] == 1
    assert db_session.query(User).count() == 5


def test_booking_and_rating_relationships_and_constraints(db_session):
    seed_database(session=db_session)
    trip = db_session.query(Trip).first()
    req = db_session.query(FreightRequest).first()
    driver = trip.vehicle.driver
    customer = req.customer

    booking = Booking(
        trip_id=trip.id,
        request_id=req.id,
        allocated_weight_kg=req.weight_kg,
        allocated_volume_m3=req.volume_m3,
        cost_share=750.0,
        delivery_otp="4829",
        status="confirmed",
    )
    db_session.add(booking)
    db_session.flush()

    rating = Rating(
        booking_id=booking.id,
        rater_id=customer.id,
        rated_user_id=driver.id,
        score=5,
        comment="On-time pickup at Sehore Mandi",
    )
    db_session.add(rating)
    db_session.commit()

    assert booking.trip.id == trip.id
    assert booking.freight_request.id == req.id
    assert len(booking.ratings) == 1
    assert driver.ratings_received[0].score == 5


def test_invalid_user_role_rejected(db_session):
    bad_user = User(
        name="Invalid Role",
        phone="+919999900000",
        role="admin",
        language="en",
        is_verified=False,
    )
    db_session.add(bad_user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invalid_rating_score_rejected(db_session):
    seed_database(session=db_session)
    trip = db_session.query(Trip).first()
    req = db_session.query(FreightRequest).first()

    booking = Booking(
        trip_id=trip.id,
        request_id=req.id,
        allocated_weight_kg=100.0,
        allocated_volume_m3=0.5,
        cost_share=400.0,
        delivery_otp="1234",
        status="confirmed",
    )
    db_session.add(booking)
    db_session.flush()

    bad_rating = Rating(
        booking_id=booking.id,
        rater_id=req.customer_id,
        rated_user_id=trip.vehicle.driver_id,
        score=6,
        comment="Out of range",
    )
    db_session.add(bad_rating)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
