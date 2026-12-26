import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from database import SessionLocal, engine, init_db
from models import Booking, FreightRequest, Rating, Trip, User, Vehicle

CORRIDOR_POINTS = {
    "bhopal": ("Bhopal Krishi Upaj Mandi", 23.2599, 77.4126),
    "sehore": ("Sehore Mandi Gate", 23.2032, 77.0844),
    "ashta": ("Ashta Bypass Chowk", 23.0218, 76.7219),
    "dewas": ("Dewas Industrial Area", 22.9676, 76.0534),
    "indore": ("Indore Choithram Mandi", 22.7196, 75.8577),
}


def seed_database(session: Session | None = None, reset: bool = False) -> dict[str, int]:
    """Populate demo data along the Bhopal-Indore corridor."""
    owns_session = session is None
    if owns_session:
        init_db(engine)
        session = SessionLocal()

    try:
        if reset:
            session.query(Rating).delete()
            session.query(Booking).delete()
            session.query(FreightRequest).delete()
            session.query(Trip).delete()
            session.query(Vehicle).delete()
            session.query(User).delete()
            session.commit()
        elif session.query(User).count() > 0:
            return {
                "users": session.query(User).count(),
                "vehicles": session.query(Vehicle).count(),
                "trips": session.query(Trip).count(),
                "freight_requests": session.query(FreightRequest).count(),
                "skipped": 1,
            }

        now = datetime.now(timezone.utc)

        # 5 Users: 2 farmers, 1 small business, 2 verified drivers
        farmer_sehore = User(
            name="Ramesh Patidar",
            phone="+919826011101",
            role="farmer",
            language="hi",
            is_verified=True,
        )
        farmer_ashta = User(
            name="Harish Parmar",
            phone="+919826055505",
            role="farmer",
            language="hi",
            is_verified=True,
        )
        business_ashta = User(
            name="Malwa Kirana & Seeds",
            phone="+919826022202",
            role="business",
            language="hi",
            is_verified=True,
        )
        driver_suresh = User(
            name="Suresh Verma",
            phone="+919826033303",
            role="driver",
            language="hi",
            is_verified=True,
        )
        driver_vikram = User(
            name="Vikram Rajput",
            phone="+919826044404",
            role="driver",
            language="hi",
            is_verified=True,
        )

        users = [
            farmer_sehore,
            farmer_ashta,
            business_ashta,
            driver_suresh,
            driver_vikram,
        ]
        session.add_all(users)
        session.flush()

        # 3 Vehicles operated by verified drivers
        tata_ace = Vehicle(
            driver_id=driver_suresh.id,
            vehicle_type="Tata Ace Gold",
            max_weight_kg=750.0,
            max_volume_m3=4.5,
            allowed_goods_types=["vegetables", "grain", "dairy", "packaged"],
        )
        bolero_pickup = Vehicle(
            driver_id=driver_vikram.id,
            vehicle_type="Mahindra Bolero Pik-Up",
            max_weight_kg=1500.0,
            max_volume_m3=7.5,
            allowed_goods_types=["grain", "vegetables", "fertilizer", "packaged"],
        )
        eicher_mini = Vehicle(
            driver_id=driver_suresh.id,
            vehicle_type="Eicher Pro 2049",
            max_weight_kg=2500.0,
            max_volume_m3=14.0,
            allowed_goods_types=["grain", "fertilizer", "packaged", "agri_inputs"],
        )

        vehicles = [tata_ace, bolero_pickup, eicher_mini]
        session.add_all(vehicles)
        session.flush()

        bhopal = CORRIDOR_POINTS["bhopal"]
        sehore = CORRIDOR_POINTS["sehore"]
        ashta = CORRIDOR_POINTS["ashta"]
        dewas = CORRIDOR_POINTS["dewas"]
        indore = CORRIDOR_POINTS["indore"]

        # 4 Active Trips (including 1 return trip from Indore to Bhopal)
        trips = [
            Trip(
                vehicle_id=tata_ace.id,
                origin_name=bhopal[0],
                origin_lat=bhopal[1],
                origin_lng=bhopal[2],
                dest_name=indore[0],
                dest_lat=indore[1],
                dest_lng=indore[2],
                departure_time=now + timedelta(hours=6),
                free_weight_kg=600.0,
                free_volume_m3=3.8,
                base_trip_cost=3200.0,
                status="active",
                is_return_trip=False,
            ),
            Trip(
                vehicle_id=bolero_pickup.id,
                origin_name=bhopal[0],
                origin_lat=bhopal[1],
                origin_lng=bhopal[2],
                dest_name=dewas[0],
                dest_lat=dewas[1],
                dest_lng=dewas[2],
                departure_time=now + timedelta(hours=8),
                free_weight_kg=1200.0,
                free_volume_m3=6.0,
                base_trip_cost=2800.0,
                status="active",
                is_return_trip=False,
            ),
            Trip(
                vehicle_id=eicher_mini.id,
                origin_name=sehore[0],
                origin_lat=sehore[1],
                origin_lng=sehore[2],
                dest_name=indore[0],
                dest_lat=indore[1],
                dest_lng=indore[2],
                departure_time=now + timedelta(hours=14),
                free_weight_kg=2000.0,
                free_volume_m3=11.0,
                base_trip_cost=3600.0,
                status="active",
                is_return_trip=False,
            ),
            Trip(
                vehicle_id=bolero_pickup.id,
                origin_name=indore[0],
                origin_lat=indore[1],
                origin_lng=indore[2],
                dest_name=bhopal[0],
                dest_lat=bhopal[1],
                dest_lng=bhopal[2],
                departure_time=now + timedelta(hours=20),
                free_weight_kg=1400.0,
                free_volume_m3=7.0,
                base_trip_cost=2600.0,
                status="active",
                is_return_trip=True,
            ),
        ]
        session.add_all(trips)
        session.flush()

        # 5 Freight Requests of varying weights and deadlines
        requests = [
            FreightRequest(
                customer_id=farmer_sehore.id,
                pickup_name=sehore[0],
                pickup_lat=sehore[1],
                pickup_lng=sehore[2],
                drop_name=indore[0],
                drop_lat=indore[1],
                drop_lng=indore[2],
                goods_type="vegetables",
                weight_kg=180.0,
                volume_m3=1.1,
                deadline=now + timedelta(hours=12),
                status="pending",
            ),
            FreightRequest(
                customer_id=farmer_ashta.id,
                pickup_name=ashta[0],
                pickup_lat=ashta[1],
                pickup_lng=ashta[2],
                drop_name=indore[0],
                drop_lat=indore[1],
                drop_lng=indore[2],
                goods_type="grain",
                weight_kg=450.0,
                volume_m3=1.8,
                deadline=now + timedelta(hours=24),
                status="pending",
            ),
            FreightRequest(
                customer_id=business_ashta.id,
                pickup_name=bhopal[0],
                pickup_lat=bhopal[1],
                pickup_lng=bhopal[2],
                drop_name=ashta[0],
                drop_lat=ashta[1],
                drop_lng=ashta[2],
                goods_type="fertilizer",
                weight_kg=650.0,
                volume_m3=2.2,
                deadline=now + timedelta(hours=30),
                status="pending",
            ),
            FreightRequest(
                customer_id=business_ashta.id,
                pickup_name=indore[0],
                pickup_lat=indore[1],
                pickup_lng=indore[2],
                drop_name=bhopal[0],
                drop_lat=bhopal[1],
                drop_lng=bhopal[2],
                goods_type="packaged",
                weight_kg=320.0,
                volume_m3=1.6,
                deadline=now + timedelta(hours=36),
                status="pending",
            ),
            FreightRequest(
                customer_id=farmer_sehore.id,
                pickup_name=sehore[0],
                pickup_lat=sehore[1],
                pickup_lng=sehore[2],
                drop_name=dewas[0],
                drop_lat=dewas[1],
                drop_lng=dewas[2],
                goods_type="grain",
                weight_kg=950.0,
                volume_m3=3.2,
                deadline=now + timedelta(hours=48),
                status="pending",
            ),
        ]
        session.add_all(requests)
        session.commit()

        return {
            "users": len(users),
            "vehicles": len(vehicles),
            "trips": len(trips),
            "freight_requests": len(requests),
            "skipped": 0,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Bhopal-Indore corridor demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing rows before inserting demo data.",
    )
    args = parser.parse_args()
    summary = seed_database(reset=args.reset)
    print(f"Seed complete: {summary}")
