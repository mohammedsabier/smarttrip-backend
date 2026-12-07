"""
SmartTrip - Tour Packages Routes (routes/packages.py)
Reads tour packages from Firebase Firestore (`packages` collection).
"""

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client

packages_bp = Blueprint("packages", __name__)


@packages_bp.get("/api/packages")
def list_packages():
    """Return filtered tour packages from Firestore."""
    db = get_firestore_client()
    if db is None:
        return jsonify({
            "success": False,
            "error": "Firestore is not connected yet. Check serviceAccountKey.json.",
        }), 503

    destination = request.args.get("destination", "All").strip()
    tier = request.args.get("tier", "All").strip()
    duration_raw = request.args.get("durationDays", "").strip()
    budget_raw = request.args.get("maxBudget", "").strip()

    duration_days = None
    if duration_raw and duration_raw.lower() != "all":
        try:
            duration_days = int(duration_raw)
        except ValueError:
            return jsonify({"success": False, "error": "durationDays must be an integer."}), 400

    max_budget = None
    if budget_raw and budget_raw != "0":
        try:
            max_budget = int(budget_raw)
        except ValueError:
            return jsonify({"success": False, "error": "maxBudget must be an integer."}), 400

    results = []
    for doc in db.collection("packages").stream():
        pkg = doc.to_dict() or {}
        pkg.setdefault("id", doc.id)
        match_dest = destination == "All" or pkg.get("destination", "").lower() == destination.lower()
        match_tier = tier == "All" or pkg.get("tier", "").lower() == tier.lower()
        match_dur = duration_days is None or pkg.get("durationDays") == duration_days
        match_budget = max_budget is None or int(pkg.get("pricePerPerson", 0)) <= max_budget

        if match_dest and match_tier and match_dur and match_budget:
            results.append(pkg)

    return jsonify({
        "success": True,
        "source": "firestore",
        "count": len(results),
        "packages": results,
    }), 200
