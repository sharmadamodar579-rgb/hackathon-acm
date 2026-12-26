from __future__ import annotations

from routes.auth import auth_bp
from routes.bookings import bookings_bp
from routes.loads import loads_bp
from routes.metrics import metrics_bp
from routes.trips import trips_bp


def register_routes(app) -> None:
    """Register all REST API blueprints on the Flask application."""
    app.register_blueprint(auth_bp)
    app.register_blueprint(trips_bp)
    app.register_blueprint(loads_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(metrics_bp)
