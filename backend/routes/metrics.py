from __future__ import annotations

import math

from flask import Blueprint, jsonify
from sqlalchemy.orm import joinedload

from models import Booking, Trip
from routes.common import get_session

metrics_bp = Blueprint("metrics", __name__, url_prefix="/api/metrics")

BASELINE_UTILIZATION_PCT = 35.0
FUEL_LITERS_PER_KM = 0.12
CO2_KG_PER_LITER_DIESEL = 2.68


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat1_r, lng1_r = math.radians(lat1), math.radians(lng1)
    lat2_r, lng2_r = math.radians(lat2), math.radians(lng2)
    dlat = lat2_r - lat1_r
    dlng = lng2_r - lng1_r
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlng / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return 6371.0 * c


@metrics_bp.get("")
def get_impact_metrics():
    """Compute live capacity, cost-savings, return-trip, and CO2 metrics from DB."""
    session = get_session()
    try:
        trips = (
            session.query(Trip)
            .options(
                joinedload(Trip.vehicle),
                joinedload(Trip.bookings).joinedload(Booking.freight_request),
            )
            .filter(Trip.status == "active")
            .order_by(Trip.id.asc())
            .all()
        )

        pooled_utilizations: list[float] = []
        fleet_utilizations: list[float] = []
        return_trips = [t for t in trips if t.is_return_trip]
        loaded_return_trips = 0

        solo_truck_total = 0.0
        pooled_total = 0.0
        avoided_distance_km = 0.0
        consolidated_bookings_count = 0
        per_trip_comparison = []

        for trip in trips:
            vehicle = trip.vehicle
            max_w = float(vehicle.max_weight_kg) if vehicle and vehicle.max_weight_kg else 0.0
            max_v = float(vehicle.max_volume_m3) if vehicle and vehicle.max_volume_m3 else 0.0

            weight_util = (
                max(0.0, min(1.0, (max_w - float(trip.free_weight_kg)) / max_w))
                if max_w > 0
                else 0.0
            )
            vol_util = (
                max(0.0, min(1.0, (max_v - float(trip.free_volume_m3)) / max_v))
                if max_v > 0
                else 0.0
            )
            trip_util_pct = max(weight_util, vol_util) * 100.0
            fleet_utilizations.append(trip_util_pct)

            active_bookings = [
                b for b in trip.bookings if b.status != "cancelled"
            ]
            if not active_bookings:
                continue

            pooled_utilizations.append(trip_util_pct)
            if trip.is_return_trip:
                loaded_return_trips += 1

            trip_solo_cost = float(trip.base_trip_cost) * len(active_bookings)
            trip_pooled_cost = sum(float(b.cost_share) for b in active_bookings)
            solo_truck_total += trip_solo_cost
            pooled_total += trip_pooled_cost

            for booking in active_bookings:
                consolidated_bookings_count += 1
                req = booking.freight_request
                if req is not None:
                    avoided_distance_km += _haversine_km(
                        float(req.pickup_lat),
                        float(req.pickup_lng),
                        float(req.drop_lat),
                        float(req.drop_lng),
                    )

            per_trip_comparison.append(
                {
                    "trip_id": trip.id,
                    "route": f"{trip.origin_name} -> {trip.dest_name}",
                    "is_return_trip": bool(trip.is_return_trip),
                    "bookings_count": len(active_bookings),
                    "utilization_pct": round(trip_util_pct, 1),
                    "solo_cost": round(trip_solo_cost, 2),
                    "pooled_cost": round(trip_pooled_cost, 2),
                }
            )

        avg_capacity_utilization_pct = (
            sum(pooled_utilizations) / len(pooled_utilizations)
            if pooled_utilizations
            else 0.0
        )
        fleet_avg_utilization_pct = (
            sum(fleet_utilizations) / len(fleet_utilizations)
            if fleet_utilizations
            else 0.0
        )
        total_cost_saved = max(0.0, solo_truck_total - pooled_total)
        cost_savings_pct = (
            (total_cost_saved / solo_truck_total) * 100.0
            if solo_truck_total > 0
            else 0.0
        )
        return_trip_utilization_pct = (
            (loaded_return_trips / len(return_trips)) * 100.0
            if return_trips
            else 0.0
        )
        estimated_fuel_saved_liters = avoided_distance_km * FUEL_LITERS_PER_KM
        estimated_co2_saved_kg = estimated_fuel_saved_liters * CO2_KG_PER_LITER_DIESEL

        return (
            jsonify(
                {
                    "avg_capacity_utilization_pct": round(avg_capacity_utilization_pct, 1),
                    "fleet_utilization_pct": round(fleet_avg_utilization_pct, 1),
                    "baseline_utilization_pct": BASELINE_UTILIZATION_PCT,
                    "pooled_trips_count": len(pooled_utilizations),
                    "total_active_trips": len(trips),
                    "total_customer_cost_saved": round(total_cost_saved, 2),
                    "solo_truck_cost": round(solo_truck_total, 2),
                    "pooled_cost": round(pooled_total, 2),
                    "cost_savings_pct": round(cost_savings_pct, 1),
                    "return_trip_utilization_pct": round(return_trip_utilization_pct, 1),
                    "total_return_trips": len(return_trips),
                    "loaded_return_trips": loaded_return_trips,
                    "estimated_fuel_saved_liters": round(estimated_fuel_saved_liters, 1),
                    "estimated_co2_saved_kg": round(estimated_co2_saved_kg, 1),
                    "avoided_distance_km": round(avoided_distance_km, 1),
                    "consolidated_bookings_count": consolidated_bookings_count,
                    "per_trip_comparison": per_trip_comparison,
                }
            ),
            200,
        )
    finally:
        session.close()
