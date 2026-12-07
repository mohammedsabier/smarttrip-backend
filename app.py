"""
SmartTrip - Main Flask Application Entry Point (app.py)

Run locally on Windows:
    .\\venv\\Scripts\\python.exe app.py
"""

from datetime import datetime
import os

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS

from config.firebase_config import get_firebase_status, init_firebase
from routes.admin import admin_bp
from routes.bookings import bookings_bp
from routes.buses import buses_bp
from routes.cars import cars_bp
from routes.destinations import destinations_bp
from routes.packages import packages_bp

# Load environment variables from .env into os.environ
load_dotenv()


def create_app():
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    # Initialize Firebase Admin SDK (reads GOOGLE_APPLICATION_CREDENTIALS from .env)
    init_firebase()

    # Configure CORS for local frontend development origins with Authorization header support
    raw_origins = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:8095,http://localhost:8095",
    )
    allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    CORS(
        app,
        resources={r"/api/*": {"origins": allowed_origins}},
        allow_headers=["Content-Type", "Authorization"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )

    # Register modular Blueprints
    app.register_blueprint(destinations_bp)
    app.register_blueprint(packages_bp)
    app.register_blueprint(buses_bp)
    app.register_blueprint(cars_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(admin_bp)

    @app.get("/")
    def root_index():
        """Root status route for cloud hosts like Render."""
        return jsonify({
            "status": "ok",
            "service": "SmartTrip – Tour, Bus and Car Booking API",
            "health": "/api/health",
        }), 200

    @app.get("/api/health")
    def health_check():
        """Browser-testable health check endpoint."""
        fb_status = get_firebase_status()
        return jsonify({
            "status": "ok",
            "service": "SmartTrip – Tour, Bus and Car Booking API",
            "phase": fb_status["phase"],
            "firestore_connected": fb_status["firestore_connected"],
            "firebase_error": fb_status["error"],
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }), 200

    # Consistent JSON error handlers
    @app.errorhandler(400)
    def bad_request(_err):
        return jsonify({"success": False, "error": "Bad request."}), 400

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"success": False, "error": "Endpoint or resource not found."}), 404

    @app.errorhandler(405)
    def method_not_allowed(_err):
        return jsonify({"success": False, "error": "HTTP method not allowed."}), 405

    @app.errorhandler(500)
    def server_error(_err):
        return jsonify({"success": False, "error": "Internal server error."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug_mode = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    app.run(host="127.0.0.1", port=port, debug=debug_mode)
