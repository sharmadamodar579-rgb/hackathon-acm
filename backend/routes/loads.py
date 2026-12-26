from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from models import Booking, FreightRequest, Rating, Trip, User, Vehicle
from routes.common import (
    error_response,
    get_session,
    parse_iso_datetime,
    serialize_load,
    serialize_trip,
)
from services.matching import DEFAULT_DRIVER_RATING, find_matches_for_request
from services.pricing import split_trip_costs

loads_bp = Blueprint("loads", __name__, url_prefix="/api/loads")


@loads_bp.post("")
def create_load():
    payload = request.get_json(silent=True) or {}
    required = (
        "customer_id",
        "pickup_name",
        "pickup_lat",
        "pickup_lng",
        "drop_name",
        "drop_lat",
        "drop_lng",
        "goods_type",
        "weight_kg",
        "volume_m3",
        "deadline",
    )
    missing = [field for field in required if payload.get(field) is None]
    if missing:
        return error_response(f"Missing required fields: {', '.join(missing)}", 400)

    try:
        customer_id = int(payload["customer_id"])
        pickup_lat = float(payload["pickup_lat"])
        pickup_lng = float(payload["pickup_lng"])
        drop_lat = float(payload["drop_lat"])
        drop_lng = float(payload["drop_lng"])
        weight_kg = float(payload["weight_kg"])
        volume_m3 = float(payload["volume_m3"])
        deadline = parse_iso_datetime(payload["deadline"], "deadline")
    except (TypeError, ValueError) as exc:
        return error_response(str(exc), 400)

    if weight_kg <= 0 or volume_m3 <= 0:
        return error_response("'weight_kg' and 'volume_m3' must be > 0", 400)

    session = get_session()
    try:
        customer = session.get(User, customer_id)
        if customer is None:
            return error_response(f"Customer {customer_id} not found", 404)

        freight_request = FreightRequest(
            customer_id=customer.id,
            pickup_name=str(payload["pickup_name"]).strip(),
            pickup_lat=pickup_lat,
            pickup_lng=pickup_lng,
            drop_name=str(payload["drop_name"]).strip(),
            drop_lat=drop_lat,
            drop_lng=drop_lng,
            goods_type=str(payload["goods_type"]).strip().lower(),
            weight_kg=weight_kg,
            volume_m3=volume_m3,
            deadline=deadline,
            status="pending",
        )
        session.add(freight_request)
        session.commit()
        session.refresh(freight_request)

        created = (
            session.query(FreightRequest)
            .options(joinedload(FreightRequest.customer))
            .filter(FreightRequest.id == freight_request.id)
            .one()
        )
        return jsonify(serialize_load(created)), 201
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@loads_bp.get("")
def list_loads():
    status_filter = request.args.get("status")
    customer_id_raw = request.args.get("customer_id")

    session = get_session()
    try:
        query = session.query(FreightRequest).options(joinedload(FreightRequest.customer))
        if status_filter:
            query = query.filter(FreightRequest.status == status_filter.strip().lower())
        if customer_id_raw is not None:
            try:
                customer_id = int(customer_id_raw)
            except ValueError:
                return error_response("'customer_id' must be an integer", 400)
            query = query.filter(FreightRequest.customer_id == customer_id)

        loads = query.order_by(FreightRequest.deadline.asc(), FreightRequest.id.asc()).all()
        return jsonify({"loads": [serialize_load(item) for item in loads]}), 200
    finally:
        session.close()


@loads_bp.get("/<int:load_id>/matches")
def match_trips_for_load(load_id: int):
    session = get_session()
    try:
        freight_request = (
            session.query(FreightRequest)
            .options(joinedload(FreightRequest.customer))
            .filter(FreightRequest.id == load_id)
            .first()
        )
        if freight_request is None:
            return error_response(f"Freight request {load_id} not found", 404)

        active_trips = (
            session.query(Trip)
            .options(
                joinedload(Trip.vehicle).joinedload(Vehicle.driver),
                joinedload(Trip.bookings).joinedload(Booking.freight_request),
            )
            .filter(Trip.status == "active")
            .all()
        )

        rating_rows = (
            session.query(Rating.rated_user_id, func.avg(Rating.score))
            .group_by(Rating.rated_user_id)
            .all()
        )
        driver_ratings = {
            int(user_id): float(avg_score) for user_id, avg_score in rating_rows
        }

        trip_map = {trip.id: trip for trip in active_trips}
        trips_with_vehicles = [(trip, trip.vehicle) for trip in active_trips if trip.vehicle]
        use_osrm = bool(current_app.config.get("USE_OSRM", True))

        evaluations = find_matches_for_request(
            freight_request=freight_request,
            trips_with_vehicles=trips_with_vehicles,
            driver_ratings=driver_ratings,
            use_osrm=use_osrm,
        )

        results = []
        for ev in evaluations:
            trip = trip_map[ev.trip_id]
            vehicle = trip.vehicle
            existing_loads = [
                booking.freight_request
                for booking in trip.bookings
                if booking.status != "cancelled" and booking.freight_request is not None
            ]
            loads_for_pricing = [*existing_loads, freight_request]
            pricing = split_trip_costs(
                base_trip_cost=trip.base_trip_cost,
                loads=loads_for_pricing,
                direct_distance_km=ev.direct_distance_km,
                detour_distance_km=ev.detour_km,
                vehicle_max_weight_kg=vehicle.max_weight_kg,
                vehicle_max_volume_m3=vehicle.max_volume_m3,
            )
            load_share = next(
                (s for s in pricing.shares if s.request_id == freight_request.id),
                None,
            )

            results.append(
                {
                    "trip": serialize_trip(trip),
                    "score": round(ev.score, 4),
                    "direct_distance_km": round(ev.direct_distance_km, 2),
                    "pooled_distance_km": round(ev.pooled_distance_km, 2),
                    "detour_km": round(ev.detour_km, 2),
                    "detour_ratio": round(ev.detour_ratio, 4),
                    "driver_rating": round(
                        driver_ratings.get(vehicle.driver_id, DEFAULT_DRIVER_RATING), 2
                    ),
                    "estimated_arrival": (
                        ev.estimated_arrival.isoformat() if ev.estimated_arrival else None
                    ),
                    "distance_source": ev.distance_source,
                    "estimated_cost_share": (
                        load_share.total_cost_share if load_share else None
                    ),
                    "pricing_breakdown": {
                        "binding_dimension": pricing.binding_dimension,
                        "base_share": load_share.base_share if load_share else 0.0,
                        "detour_share": load_share.detour_share if load_share else 0.0,
                        "total_cost_share": (
                            load_share.total_cost_share if load_share else 0.0
                        ),
                    },
                }
            )

        return (
            jsonify(
                {
                    "load": serialize_load(freight_request),
                    "matches": results,
                }
            ),
            200,
        )
    finally:
        session.close()
