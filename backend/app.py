from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from database import SessionLocal, init_db
from routes import register_routes
from seed import seed_database

DEFAULT_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    CORS(app)

    app.config["SESSION_FACTORY"] = SessionLocal
    app.config["USE_OSRM"] = True
    app.config["FRONTEND_DIST_DIR"] = str(DEFAULT_FRONTEND_DIST)

    if test_config:
        app.config.update(test_config)
    else:
        init_db()
        if os.getenv("AUTO_SEED", "true").strip().lower() != "false":
            seed_database()

    register_routes(app)

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok", "service": "rural-freight-backend"}), 200

    @app.get("/")
    @app.get("/<path:asset_path>")
    def serve_frontend(asset_path: str = ""):
        if asset_path.startswith("api/"):
            return jsonify({"error": "Not found"}), 404

        dist_dir = Path(app.config["FRONTEND_DIST_DIR"])
        index_file = dist_dir / "index.html"
        if not index_file.is_file():
            if asset_path:
                return jsonify({"error": "Not found"}), 404
            return (
                jsonify(
                    {
                        "service": "rural-freight-backend",
                        "status": "ok",
                        "endpoints": [
                            "/health",
                            "/api/trips",
                            "/api/loads",
                            "/api/bookings",
                        ],
                    }
                ),
                200,
            )

        if asset_path:
            target = (dist_dir / asset_path).resolve()
            if dist_dir.resolve() in target.parents and target.is_file():
                return send_from_directory(dist_dir, asset_path)

        return send_from_directory(dist_dir, "index.html")

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0" if os.getenv("PORT") else "127.0.0.1", port=port, debug=False)
