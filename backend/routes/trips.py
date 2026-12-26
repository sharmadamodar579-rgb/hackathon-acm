from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy.orm import joinedload

from models import Trip, Vehicle
from routes.common import (
    error_response,
    get_session,
    parse_bool_query,
    parse_iso_datetime,
    serialize_trip,
)

trips_bp = Blueprint("trips", __name__, url_prefix="/api/trips")


@trips_bp.post("")
def create_trip():
    payload = request.get_json(silent=True) or {}
    required = (
        "vehicle_id",
        "origin_name",
        "origin_lat",
        "origin_lng",
        "dest_name",
        "dest_lat",
        "dest_lng",
        "departure_time",
        "base_trip_cost",
    )
    missing = [field for field in required if payload.get(field) is None]
    if missing:
        return error_response(f"Missing required fields: {', '.join(missing)}", 400)

    try:
        departure_time = parse_iso_datetime(payload["departure_time"], "departure_time")
        vehicle_id = int(payload["vehicle_id"])
        origin_lat = float(payload["origin_lat"])
        origin_lng = float(payload["origin_lng"])
        dest_lat = float(payload["dest_lat"])
        dest_lng = float(payload["dest_lng"])
        base_trip_cost = float(payload["base_trip_cost"])
    except (TypeError, ValueError) as exc:
        return error_response(str(exc), 400)

    if base_trip_cost < 0:
        return error_response("'base_trip_cost' must be non-negative", 400)

    session = get_session()
    try:
        vehicle = session.get(Vehicle, vehicle_id)
        if vehicle is None:
            return error_response(f"Vehicle {vehicle_id} not found", 404)

        free_weight = (
            float(payload["free_weight_kg"])
            if payload.get("free_weight_kg") is not None
            else float(vehicle.max_weight_kg)
        )
        free_volume = (
            float(payload["free_volume_m3"])
            if payload.get("free_volume_m3") is not None
            else float(vehicle.max_volume_m3)
        )

        if free_weight <= 0 or free_weight > vehicle.max_weight_kg:
            return error_response(
                "'free_weight_kg' must be > 0 and <= vehicle max_weight_kg", 400
            )
        if free_volume <= 0 or free_volume > vehicle.max_volume_m3:
            return error_response(
                "'free_volume_m3' must be > 0 and <= vehicle max_volume_m3", 400
            )

        trip = Trip(
            vehicle_id=vehicle.id,
            origin_name=str(payload["origin_name"]).strip(),
            origin_lat=origin_lat,
            origin_lng=origin_lng,
            dest_name=str(payload["dest_name"]).strip(),
            dest_lat=dest_lat,
            dest_lng=dest_lng,
            departure_time=departure_time,
            free_weight_kg=free_weight,
            free_volume_m3=free_volume,
            base_trip_cost=base_trip_cost,
            status=str(payload.get("status") or "active").strip().lower(),
            is_return_trip=bool(payload.get("is_return_trip", False)),
        )
        session.add(trip)
        session.commit()
        session.refresh(trip)
        trip_obj = (
            session.query(Trip)
            .options(joinedload(Trip.vehicle).joinedload(Vehicle.driver))
            .filter(Trip.id == trip.id)
            .one()
        )
        return jsonify(serialize_trip(trip_obj)), 201
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@trips_bp.get("")
def list_trips():
    try:
        is_return_filter = parse_bool_query(request.args.get("is_return_trip"))
    except ValueError as exc:
        return error_response(str(exc), 400)

    status_filter = request.args.get("status")

    session = get_session()
    try:
        query = session.query(Trip).options(
            joinedload(Trip.vehicle).joinedload(Vehicle.driver)
        )
        if is_return_filter is not None:
            query = query.filter(Trip.is_return_trip.is_(is_return_filter))
        if status_filter:
            query = query.filter(Trip.status == status_filter.strip().lower())

        trips = query.order_by(Trip.departure_time.asc(), Trip.id.asc()).all()
        return jsonify({"trips": [serialize_trip(t) for t in trips]}), 200
    finally:
        session.close()
