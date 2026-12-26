from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from flask import current_app, jsonify


def get_session():
    """Create a database session from the configured Flask session factory."""
    session_factory = current_app.config["SESSION_FACTORY"]
    return session_factory()


def parse_iso_datetime(value: Any, field_name: str) -> datetime:
    """Parse an ISO-8601 datetime string into a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field_name}' must be an ISO-8601 datetime string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_bool_query(value: str | None) -> bool | None:
    """Parse optional boolean query parameters ('true'/'false', '1'/'0')."""
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError(f"Invalid boolean value: {value}")


def error_response(message: str, status_code: int):
    return jsonify({"error": message}), status_code


def serialize_trip(trip) -> dict[str, Any]:
    vehicle = getattr(trip, "vehicle", None)
    driver = getattr(vehicle, "driver", None) if vehicle else None
    return {
        "id": trip.id,
        "vehicle_id": trip.vehicle_id,
        "vehicle_type": vehicle.vehicle_type if vehicle else None,
        "allowed_goods_types": vehicle.allowed_goods_types if vehicle else [],
        "driver_id": driver.id if driver else (vehicle.driver_id if vehicle else None),
        "driver_name": driver.name if driver else None,
        "driver_is_verified": bool(driver.is_verified) if driver else False,
        "origin_name": trip.origin_name,
        "origin_lat": trip.origin_lat,
        "origin_lng": trip.origin_lng,
        "dest_name": trip.dest_name,
        "dest_lat": trip.dest_lat,
        "dest_lng": trip.dest_lng,
        "departure_time": trip.departure_time.isoformat() if trip.departure_time else None,
        "free_weight_kg": round(float(trip.free_weight_kg), 2),
        "free_volume_m3": round(float(trip.free_volume_m3), 2),
        "base_trip_cost": trip.base_trip_cost,
        "status": trip.status,
        "is_return_trip": trip.is_return_trip,
    }


def serialize_load(load) -> dict[str, Any]:
    customer = getattr(load, "customer", None)
    return {
        "id": load.id,
        "customer_id": load.customer_id,
        "customer_name": customer.name if customer else None,
        "pickup_name": load.pickup_name,
        "pickup_lat": load.pickup_lat,
        "pickup_lng": load.pickup_lng,
        "drop_name": load.drop_name,
        "drop_lat": load.drop_lat,
        "drop_lng": load.drop_lng,
        "goods_type": load.goods_type,
        "weight_kg": load.weight_kg,
        "volume_m3": load.volume_m3,
        "deadline": load.deadline.isoformat() if load.deadline else None,
        "status": load.status,
    }


def serialize_booking(booking, include_otp: bool = True) -> dict[str, Any]:
    ratings = getattr(booking, "ratings", None) or []
    latest_rating = ratings[0] if ratings else None
    data = {
        "id": booking.id,
        "trip_id": booking.trip_id,
        "request_id": booking.request_id,
        "allocated_weight_kg": booking.allocated_weight_kg,
        "allocated_volume_m3": booking.allocated_volume_m3,
        "cost_share": booking.cost_share,
        "status": booking.status,
        "rating": (
            {
                "id": latest_rating.id,
                "score": latest_rating.score,
                "comment": latest_rating.comment,
            }
            if latest_rating is not None
            else None
        ),
    }
    if include_otp:
        data["delivery_otp"] = booking.delivery_otp
    return data


def serialize_user(user) -> dict[str, Any]:
    kyc = getattr(user, "kyc", None)
    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "role": user.role,
        "language": user.language,
        "is_verified": bool(user.is_verified),
        "kyc": (
            {
                "licence_number": kyc.licence_number,
                "vehicle_rc_number": kyc.vehicle_rc_number,
                "verified_at": kyc.verified_at.isoformat() if kyc.verified_at else None,
            }
            if kyc is not None
            else None
        ),
    }
