from __future__ import annotations

import secrets

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import update
from sqlalchemy.orm import joinedload

from models import Booking, FreightRequest, Trip, Vehicle
from routes.common import error_response, get_session, serialize_booking
from services.matching import calculate_detour
from services.pricing import split_trip_costs

bookings_bp = Blueprint("bookings", __name__, url_prefix="/api/bookings")

VALID_STATUS_TRANSITIONS = {
    "booked": "picked_up",
    "picked_up": "in_transit",
    "in_transit": "delivered",
}

STATUS_ALIASES = {
    "booked": "booked",
    "picked up": "picked_up",
    "picked_up": "picked_up",
    "in transit": "in_transit",
    "in_transit": "in_transit",
    "delivered": "delivered",
}

REQUEST_STATUS_BY_BOOKING_STATUS = {
    "booked": "matched",
    "picked_up": "in_transit",
    "in_transit": "in_transit",
    "delivered": "delivered",
}


def _normalize_booking_status(raw_status: str | None) -> str | None:
    if not isinstance(raw_status, str):
        return None
    return STATUS_ALIASES.get(raw_status.strip().lower().replace("-", " "))


@bookings_bp.post("")
def create_booking():
    payload = request.get_json(silent=True) or {}
    if payload.get("trip_id") is None or payload.get("request_id") is None:
        return error_response("Missing required fields: trip_id, request_id", 400)

    try:
        trip_id = int(payload["trip_id"])
        request_id = int(payload["request_id"])
    except (TypeError, ValueError):
        return error_response("'trip_id' and 'request_id' must be integers", 400)

    use_osrm = bool(current_app.config.get("USE_OSRM", True))
    session = get_session()
    try:
        dialect_name = session.get_bind().dialect.name
        if dialect_name == "sqlite" and not session.in_transaction():
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")

        # Row-level lock on PostgreSQL (`SELECT ... FOR UPDATE`), serialized by
        # `BEGIN IMMEDIATE` + guarded atomic UPDATE on SQLite.
        trip_query = (
            session.query(Trip)
            .options(joinedload(Trip.vehicle))
            .filter(Trip.id == trip_id)
        )
        req_query = session.query(FreightRequest).filter(FreightRequest.id == request_id)
        if dialect_name != "sqlite":
            trip_query = trip_query.with_for_update()
            req_query = req_query.with_for_update()

        trip = trip_query.first()
        if trip is None:
            session.rollback()
            return error_response(f"Trip {trip_id} not found", 404)

        freight_request = req_query.first()
        if freight_request is None:
            session.rollback()
            return error_response(f"Freight request {request_id} not found", 404)

        if trip.status != "active":
            session.rollback()
            return error_response("Trip is not active", 409)

        if freight_request.status != "pending":
            session.rollback()
            return error_response("Freight request is no longer pending", 409)

        vehicle = trip.vehicle or session.get(Vehicle, trip.vehicle_id)
        allowed_goods = {
            str(item).strip().lower() for item in (vehicle.allowed_goods_types or [])
        }
        if freight_request.goods_type.strip().lower() not in allowed_goods:
            session.rollback()
            return error_response("Goods type is not allowed on this vehicle", 400)

        req_weight = float(freight_request.weight_kg)
        req_volume = float(freight_request.volume_m3)

        # Atomic conditional update ensures two concurrent requests cannot oversubscribe
        # remaining weight/volume capacity even across separate DB connections.
        trip_deduct = session.execute(
            update(Trip)
            .where(
                Trip.id == trip.id,
                Trip.status == "active",
                Trip.free_weight_kg >= req_weight,
                Trip.free_volume_m3 >= req_volume,
            )
            .values(
                free_weight_kg=Trip.free_weight_kg - req_weight,
                free_volume_m3=Trip.free_volume_m3 - req_volume,
            )
        )
        if trip_deduct.rowcount != 1:
            session.rollback()
            return error_response(
                "Insufficient remaining trip capacity for this booking", 409
            )

        req_claim = session.execute(
            update(FreightRequest)
            .where(
                FreightRequest.id == freight_request.id,
                FreightRequest.status == "pending",
            )
            .values(status="matched")
        )
        if req_claim.rowcount != 1:
            session.rollback()
            return error_response("Freight request is already booked", 409)

        if payload.get("cost_share") is not None:
            cost_share = float(payload["cost_share"])
        else:
            existing_loads = [
                b.freight_request
                for b in session.query(Booking)
                .options(joinedload(Booking.freight_request))
                .filter(Booking.trip_id == trip.id, Booking.status != "cancelled")
                .all()
                if b.freight_request is not None
            ]
            detour_info = calculate_detour(trip, freight_request, use_osrm=use_osrm)
            pricing = split_trip_costs(
                base_trip_cost=trip.base_trip_cost,
                loads=[*existing_loads, freight_request],
                direct_distance_km=detour_info["direct_distance_km"],
                detour_distance_km=detour_info["detour_km"],
                vehicle_max_weight_kg=vehicle.max_weight_kg,
                vehicle_max_volume_m3=vehicle.max_volume_m3,
            )
            load_share = next(
                (s for s in pricing.shares if s.request_id == freight_request.id),
                None,
            )
            cost_share = load_share.total_cost_share if load_share else trip.base_trip_cost

        delivery_otp = f"{secrets.randbelow(9000) + 1000}"
        booking = Booking(
            trip_id=trip.id,
            request_id=freight_request.id,
            allocated_weight_kg=req_weight,
            allocated_volume_m3=req_volume,
            cost_share=round(cost_share, 2),
            delivery_otp=delivery_otp,
            status="booked",
        )
        session.add(booking)
        session.commit()
        session.refresh(booking)
        session.refresh(trip)

        return (
            jsonify(
                {
                    "booking": serialize_booking(booking, include_otp=True),
                    "trip_remaining": {
                        "trip_id": trip.id,
                        "free_weight_kg": round(float(trip.free_weight_kg), 2),
                        "free_volume_m3": round(float(trip.free_volume_m3), 2),
                    },
                }
            ),
            201,
        )
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@bookings_bp.patch("/<int:booking_id>/status")
def update_booking_status(booking_id: int):
    payload = request.get_json(silent=True) or {}
    next_status = _normalize_booking_status(payload.get("status"))
    if next_status is None:
        return error_response(
            "Valid 'status' is required: Booked -> Picked up -> In transit -> Delivered",
            400,
        )

    session = get_session()
    try:
        booking = (
            session.query(Booking)
            .options(joinedload(Booking.freight_request))
            .filter(Booking.id == booking_id)
            .first()
        )
        if booking is None:
            return error_response(f"Booking {booking_id} not found", 404)

        current_status = _normalize_booking_status(booking.status) or booking.status
        expected_next = VALID_STATUS_TRANSITIONS.get(current_status)
        if expected_next != next_status:
            return error_response(
                f"Invalid status transition from '{booking.status}' to '{next_status}'",
                400,
            )

        if next_status == "delivered":
            provided_otp = payload.get("delivery_otp")
            if provided_otp is None or str(provided_otp).strip() == "":
                return error_response(
                    "'delivery_otp' is required to mark booking as Delivered", 400
                )
            if str(provided_otp).strip() != str(booking.delivery_otp).strip():
                return error_response("Invalid delivery OTP", 403)

        booking.status = next_status
        if booking.freight_request is not None:
            booking.freight_request.status = REQUEST_STATUS_BY_BOOKING_STATUS[next_status]

        session.commit()
        session.refresh(booking)
        return jsonify({"booking": serialize_booking(booking, include_otp=False)}), 200
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
