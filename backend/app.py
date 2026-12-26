from __future__ import annotations

from typing import Any

from flask import Flask, jsonify
from flask_cors import CORS

from database import SessionLocal, init_db
from routes import register_routes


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

    register_routes(app)

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok", "service": "rural-freight-backend"}), 200

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
