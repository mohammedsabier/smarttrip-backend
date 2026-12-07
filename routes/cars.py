"""
SmartTrip - Car Rental Routes (routes/cars.py)
Reads vehicle options from Firebase Firestore (`cars` collection).
"""

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client
from services.booking_service import ALLOWED_TRIP_TYPES, validate_passenger_count

cars_bp = Blueprint("cars", __name__)


@cars_bp.get("/api/cars")
def list_cars():
    """Return vehicle options from Firestore with capacity checks and sample fare."""
    db = get_firestore_client()
    if db is None:
        return jsonify({
            "success": False,
            "error": "Firestore is not connected yet. Check serviceAccountKey.json.",
        }), 503

    trip_type = request.args.get("tripType", "One Way").strip() or "One Way"
    if trip_type not in ALLOWED_TRIP_TYPES:
        return jsonify({"success": False, "error": "tripType must be 'One Way' or 'Round Trip'."}), 400

    pax_raw = request.args.get("passengers")
    pax_count = None
    if pax_raw is not None and pax_raw != "":
        pax_count, pax_err = validate_passenger_count(pax_raw, max_allowed=12)
        if pax_err:
            return jsonify({"success": False, "error": pax_err}), 400

    cars_list = []
    for doc in db.collection("cars").stream():
        car = doc.to_dict() or {}
        car.setdefault("id", doc.id)
        base_fare = int(car.get("baseDemoFare", 0))
        adjustment = round(base_fare * 0.5) if trip_type == "Round Trip" else 0
        car["tripType"] = trip_type
        car["sampleEstimatedFare"] = base_fare + adjustment
        car["isCompatible"] = True if pax_count is None else pax_count <= int(car.get("capacity", 4))
        cars_list.append(car)

    return jsonify({
        "success": True,
        "source": "firestore",
        "count": len(cars_list),
        "cars": cars_list,
    }), 200
