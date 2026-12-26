from __future__ import annotations

import os
from typing import Any

from flask import Flask, jsonify
from flask_cors import CORS

from database import SessionLocal, init_db
from routes import register_routes
from seed import seed_database


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    CORS(app)

    app.config["SESSION_FACTORY"] = SessionLocal
    app.config["USE_OSRM"] = True

    if test_config:
        app.config.update(test_config)
    else:
        init_db()
        if os.getenv("AUTO_SEED", "true").strip().lower() != "false":
            seed_database()

    register_routes(app)

    @app.get("/")
    def root_index():
        return (
            jsonify(
                {
                    "service": "rural-freight-backend",
                    "status": "ok",
                    "endpoints": ["/health", "/api/trips", "/api/loads", "/api/bookings"],
                }
            ),
            200,
        )

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok", "service": "rural-freight-backend"}), 200

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0" if os.getenv("PORT") else "127.0.0.1", port=port, debug=False)
