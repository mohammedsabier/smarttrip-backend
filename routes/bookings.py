"""
SmartTrip - Protected Bookings Routes (routes/bookings.py)
All booking endpoints verify the Firebase ID token (`@require_auth`)
and persist data in Firebase Firestore (`bookings` collection).
"""

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client, require_auth
from services.booking_service import (
    cancel_user_booking,
    create_booking_in_firestore,
    get_user_booking,
    list_user_bookings,
)

bookings_bp = Blueprint("bookings", __name__)


@bookings_bp.post("/api/bookings")
@require_auth
def create_booking():
    """Create a validated booking in Firestore for the logged-in user."""
    db = get_firestore_client()
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"success": False, "error": "Invalid or missing JSON request body."}), 400

    record, status_code, errors = create_booking_in_firestore(
        db=db,
        payload=payload,
        firebase_user=request.firebase_user,
    )
    if errors:
        return jsonify({"success": False, "errors": errors}), status_code

    return jsonify({"success": True, "booking": record}), status_code


@bookings_bp.get("/api/bookings")
@require_auth
def list_bookings():
    """Return all bookings belonging to the authenticated user."""
    db = get_firestore_client()
    uid = request.firebase_user.get("uid")
    items = list_user_bookings(db, uid)
    return jsonify({
        "success": True,
        "count": len(items),
        "bookings": items,
    }), 200


@bookings_bp.get("/api/bookings/<booking_id>")
@require_auth
def fetch_booking(booking_id):
    """Fetch a single booking from Firestore if owned by the logged-in user."""
    db = get_firestore_client()
    uid = request.firebase_user.get("uid")
    record, status_code = get_user_booking(db, booking_id.strip(), uid)
    if status_code == 404:
        return jsonify({"success": False, "error": f"Booking '{booking_id}' not found."}), 404
    if status_code == 403:
        return jsonify({"success": False, "error": "Access denied for this booking."}), 403
    return jsonify({"success": True, "booking": record}), 200


@bookings_bp.patch("/api/bookings/<booking_id>/cancel")
@require_auth
def cancel_booking(booking_id):
    """Cancel a booking owned by the authenticated user in Firestore."""
    db = get_firestore_client()
    uid = request.firebase_user.get("uid")
    record, status_code = cancel_user_booking(db, booking_id.strip(), uid)
    if status_code == 404:
        return jsonify({"success": False, "error": f"Booking '{booking_id}' not found."}), 404
    if status_code == 403:
        return jsonify({"success": False, "error": "Access denied for this booking."}), 403
    return jsonify({"success": True, "booking": record}), 200
