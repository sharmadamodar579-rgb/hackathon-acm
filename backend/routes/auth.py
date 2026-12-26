from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from models import DriverKYC, Rating, User, Vehicle
from routes.common import error_response, get_session, serialize_user

auth_bp = Blueprint("auth", __name__, url_prefix="/api")

DEMO_OTP = "1234"
VALID_ROLES = {"farmer", "business", "driver"}


@auth_bp.post("/auth/request-otp")
def request_otp():
    payload = request.get_json(silent=True) or {}
    phone = str(payload.get("phone") or "").strip()
    if len(phone) < 6:
        return error_response("Valid 'phone' number is required", 400)

    return (
        jsonify(
            {
                "message": "OTP sent",
                "phone": phone,
                "demo_otp": DEMO_OTP,
            }
        ),
        200,
    )


@auth_bp.post("/auth/verify-otp")
def verify_otp():
    payload = request.get_json(silent=True) or {}
    phone = str(payload.get("phone") or "").strip()
    otp = str(payload.get("otp") or "").strip()
    role = str(payload.get("role") or "farmer").strip().lower()
    name = str(payload.get("name") or "").strip()
    language = str(payload.get("language") or "hi").strip().lower()

    if len(phone) < 6:
        return error_response("Valid 'phone' number is required", 400)
    if otp != DEMO_OTP:
        return error_response("Invalid OTP (use 1234 for demo)", 403)
    if role not in VALID_ROLES:
        return error_response("'role' must be farmer, business, or driver", 400)

    session = get_session()
    try:
        user = (
            session.query(User)
            .options(joinedload(User.kyc), joinedload(User.vehicles))
            .filter(User.phone == phone)
            .first()
        )
        if user is None:
            default_name = name or (
                f"Driver {phone[-4:]}" if role == "driver" else f"User {phone[-4:]}"
            )
            user = User(
                name=default_name,
                phone=phone,
                role=role,
                language=language or "hi",
                is_verified=(role != "driver"),
            )
            session.add(user)
            session.flush()

            if role == "driver":
                starter_vehicle = Vehicle(
                    driver_id=user.id,
                    vehicle_type="Tata Ace Gold",
                    max_weight_kg=750.0,
                    max_volume_m3=4.5,
                    allowed_goods_types=["vegetables", "grain", "dairy", "packaged"],
                )
                session.add(starter_vehicle)

            session.commit()
            user = (
                session.query(User)
                .options(joinedload(User.kyc), joinedload(User.vehicles))
                .filter(User.id == user.id)
                .one()
            )
        else:
            if name and user.name != name:
                user.name = name
            if payload.get("role") and role != user.role:
                user.role = role
                if role == "driver" and not user.vehicles:
                    session.add(
                        Vehicle(
                            driver_id=user.id,
                            vehicle_type="Tata Ace Gold",
                            max_weight_kg=750.0,
                            max_volume_m3=4.5,
                            allowed_goods_types=[
                                "vegetables",
                                "grain",
                                "dairy",
                                "packaged",
                            ],
                        )
                    )
            session.commit()
            user = (
                session.query(User)
                .options(joinedload(User.kyc), joinedload(User.vehicles))
                .filter(User.id == user.id)
                .one()
            )

        vehicles = [
            {
                "id": v.id,
                "driver_id": v.driver_id,
                "vehicle_type": v.vehicle_type,
                "max_weight_kg": v.max_weight_kg,
                "max_volume_m3": v.max_volume_m3,
                "allowed_goods_types": v.allowed_goods_types,
            }
            for v in user.vehicles
        ]
        return jsonify({"user": serialize_user(user), "vehicles": vehicles}), 200
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@auth_bp.post("/drivers/<int:driver_id>/kyc")
def submit_driver_kyc(driver_id: int):
    payload = request.get_json(silent=True) or {}
    licence_number = str(payload.get("licence_number") or "").strip().upper()
    vehicle_rc_number = str(payload.get("vehicle_rc_number") or "").strip().upper()

    if len(licence_number) < 4 or len(vehicle_rc_number) < 4:
        return error_response(
            "Valid 'licence_number' and 'vehicle_rc_number' are required", 400
        )

    session = get_session()
    try:
        driver = (
            session.query(User)
            .options(joinedload(User.kyc))
            .filter(User.id == driver_id)
            .first()
        )
        if driver is None:
            return error_response(f"Driver {driver_id} not found", 404)
        if driver.role != "driver":
            return error_response("Only driver accounts can submit KYC", 400)

        now = datetime.now(timezone.utc)
        if driver.kyc is None:
            kyc = DriverKYC(
                user_id=driver.id,
                licence_number=licence_number,
                vehicle_rc_number=vehicle_rc_number,
                verified_at=now,
            )
            session.add(kyc)
        else:
            driver.kyc.licence_number = licence_number
            driver.kyc.vehicle_rc_number = vehicle_rc_number
            driver.kyc.verified_at = now

        driver.is_verified = True
        session.commit()
        driver = (
            session.query(User)
            .options(joinedload(User.kyc))
            .filter(User.id == driver_id)
            .one()
        )
        return jsonify({"user": serialize_user(driver)}), 200
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@auth_bp.get("/drivers/<int:driver_id>/rating")
def get_driver_rating(driver_id: int):
    session = get_session()
    try:
        driver = session.get(User, driver_id)
        if driver is None:
            return error_response(f"Driver {driver_id} not found", 404)

        avg_score, total = (
            session.query(func.avg(Rating.score), func.count(Rating.id))
            .filter(Rating.rated_user_id == driver_id)
            .one()
        )
        return (
            jsonify(
                {
                    "driver_id": driver.id,
                    "driver_name": driver.name,
                    "is_verified": bool(driver.is_verified),
                    "average_score": round(float(avg_score), 2) if avg_score else None,
                    "total_ratings": int(total or 0),
                }
            ),
            200,
        )
    finally:
        session.close()
