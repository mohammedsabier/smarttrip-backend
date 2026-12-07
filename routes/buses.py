"""
SmartTrip - Bus Search Routes (routes/buses.py)
Reads bus options from Firebase Firestore (`buses` collection) and computes passenger fares.
"""

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client
from services.booking_service import validate_bus_search

buses_bp = Blueprint("buses", __name__)


@buses_bp.post("/api/buses/search")
def search_buses():
    """Validate bus search payload and return bus options from Firestore."""
    db = get_firestore_client()
    if db is None:
        return jsonify({
            "success": False,
            "error": "Firestore is not connected yet. Check serviceAccountKey.json.",
        }), 503

    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"success": False, "error": "Invalid or missing JSON request body."}), 400

    search_data, errors = validate_bus_search(payload)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    requested_type = search_data["busType"]
    passengers = search_data["passengers"]

    matched_buses = []
    for doc in db.collection("buses").stream():
        bus = doc.to_dict() or {}
        bus.setdefault("id", doc.id)
        if requested_type == "All" or bus.get("busType", "").lower() == requested_type.lower():
            bus["from"] = search_data["from"]
            bus["to"] = search_data["to"]
            bus["travelDate"] = search_data["date"]
            bus["passengers"] = passengers
            bus["totalIllustrativeFare"] = int(bus.get("illustrativeFare", 0)) * passengers
            matched_buses.append(bus)

    return jsonify({
        "success": True,
        "source": "firestore",
        "searchDetails": search_data,
        "count": len(matched_buses),
        "buses": matched_buses,
    }), 200
