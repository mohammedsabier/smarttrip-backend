"""
SmartTrip - Destinations Routes (routes/destinations.py)
Reads destinations from Firebase Firestore (`destinations` collection).
"""

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client

destinations_bp = Blueprint("destinations", __name__)


@destinations_bp.get("/api/destinations")
def list_destinations():
    """Return destinations from Firestore, filtered by category or search query."""
    db = get_firestore_client()
    if db is None:
        return jsonify({
            "success": False,
            "error": "Firestore is not connected yet. Check serviceAccountKey.json.",
        }), 503

    category = request.args.get("category", "All").strip()
    query = request.args.get("q", "").strip().lower()

    results = []
    for doc in db.collection("destinations").stream():
        dest = doc.to_dict() or {}
        dest.setdefault("id", doc.id)
        match_cat = category == "All" or dest.get("category", "").lower() == category.lower()
        match_query = (
            not query
            or query in dest.get("name", "").lower()
            or query in dest.get("state", "").lower()
            or query in dest.get("description", "").lower()
        )
        if match_cat and match_query:
            results.append(dest)

    return jsonify({
        "success": True,
        "source": "firestore",
        "count": len(results),
        "destinations": results,
    }), 200
