from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('farmer', 'business', 'driver')",
            name="ck_users_role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="hi")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    vehicles: Mapped[list["Vehicle"]] = relationship(
        "Vehicle", back_populates="driver", cascade="all, delete-orphan"
    )
    freight_requests: Mapped[list["FreightRequest"]] = relationship(
        "FreightRequest", back_populates="customer", cascade="all, delete-orphan"
    )
    ratings_given: Mapped[list["Rating"]] = relationship(
        "Rating", foreign_keys="Rating.rater_id", back_populates="rater"
    )
    ratings_received: Mapped[list["Rating"]] = relationship(
        "Rating", foreign_keys="Rating.rated_user_id", back_populates="rated_user"
    )
    kyc: Mapped["DriverKYC | None"] = relationship(
        "DriverKYC", back_populates="driver", uselist=False, cascade="all, delete-orphan"
    )


class DriverKYC(Base):
    __tablename__ = "driver_kyc"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    licence_number: Mapped[str] = mapped_column(String(60), nullable=False)
    vehicle_rc_number: Mapped[str] = mapped_column(String(60), nullable=False)
    verified_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    driver: Mapped["User"] = relationship("User", back_populates="kyc")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    driver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_type: Mapped[str] = mapped_column(String(80), nullable=False)
    max_weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    max_volume_m3: Mapped[float] = mapped_column(Float, nullable=False)
    allowed_goods_types: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )

    driver: Mapped["User"] = relationship("User", back_populates="vehicles")
    trips: Mapped[list["Trip"]] = relationship(
        "Trip", back_populates="vehicle", cascade="all, delete-orphan"
    )


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False
    )
    origin_name: Mapped[str] = mapped_column(String(120), nullable=False)
    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lng: Mapped[float] = mapped_column(Float, nullable=False)
    dest_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dest_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lng: Mapped[float] = mapped_column(Float, nullable=False)
    departure_time: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    free_weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    free_volume_m3: Mapped[float] = mapped_column(Float, nullable=False)
    base_trip_cost: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    is_return_trip: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    vehicle: Mapped["Vehicle"] = relationship("Vehicle", back_populates="trips")
    bookings: Mapped[list["Booking"]] = relationship(
        "Booking", back_populates="trip", cascade="all, delete-orphan"
    )


class FreightRequest(Base):
    __tablename__ = "freight_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    pickup_name: Mapped[str] = mapped_column(String(120), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False)
    drop_name: Mapped[str] = mapped_column(String(120), nullable=False)
    drop_lat: Mapped[float] = mapped_column(Float, nullable=False)
    drop_lng: Mapped[float] = mapped_column(Float, nullable=False)
    goods_type: Mapped[str] = mapped_column(String(60), nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    volume_m3: Mapped[float] = mapped_column(Float, nullable=False)
    deadline: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")

    customer: Mapped["User"] = relationship("User", back_populates="freight_requests")
    bookings: Mapped[list["Booking"]] = relationship(
        "Booking", back_populates="freight_request", cascade="all, delete-orphan"
    )


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    trip_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("freight_requests.id", ondelete="CASCADE"), nullable=False
    )
    allocated_weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    allocated_volume_m3: Mapped[float] = mapped_column(Float, nullable=False)
    cost_share: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_otp: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="confirmed")

    trip: Mapped["Trip"] = relationship("Trip", back_populates="bookings")
    freight_request: Mapped["FreightRequest"] = relationship(
        "FreightRequest", back_populates="bookings"
    )
    ratings: Mapped[list["Rating"]] = relationship(
        "Rating", back_populates="booking", cascade="all, delete-orphan"
    )


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("score >= 1 AND score <= 5", name="ck_ratings_score_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    booking_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False
    )
    rater_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    rated_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    booking: Mapped["Booking"] = relationship("Booking", back_populates="ratings")
    rater: Mapped["User"] = relationship(
        "User", foreign_keys=[rater_id], back_populates="ratings_given"
    )
    rated_user: Mapped["User"] = relationship(
        "User", foreign_keys=[rated_user_id], back_populates="ratings_received"
    )
