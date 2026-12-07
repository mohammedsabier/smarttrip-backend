"""
SmartTrip - Protected Admin Panel Routes (routes/admin.py)

Provides full Firestore management for:
- Overview stats & booking revenue
- All user bookings (list, update status, delete)
- Catalog CRUD (destinations, packages, buses, cars)
"""

import re

from flask import Blueprint, jsonify, request

from config.firebase_config import get_firestore_client, require_admin

admin_bp = Blueprint("admin", __name__)

ALLOWED_CATALOG_COLLECTIONS = {"destinations", "packages", "buses", "cars"}
ALLOWED_BOOKING_STATUSES = {"Confirmed", "Cancelled"}


def _slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower()).strip("-")
    return slug or "item"


def _validate_catalog_payload(collection_name, payload):
    """Validate and normalize fields for each Firestore catalog collection."""
    if not isinstance(payload, dict):
        return None, "Request body must be valid JSON."

    if collection_name == "destinations":
        name = str(payload.get("name", "")).strip()
        state = str(payload.get("state", "")).strip()
        category = str(payload.get("category", "Hill Station")).strip()
        best_time = str(payload.get("bestTime", "Oct – Mar")).strip()
        description = str(payload.get("description", "")).strip()
        image = str(payload.get("image", "images/placeholder-travel.svg")).strip() or "images/placeholder-travel.svg"
        try:
            start_price = int(payload.get("sampleStartPrice", 0))
        except (TypeError, ValueError):
            return None, "sampleStartPrice must be a valid integer."
        if len(name) < 2 or len(state) < 2 or start_price < 100:
            return None, "Destination name, state, and sampleStartPrice (>= 100) are required."
        highlights = payload.get("highlights")
        if isinstance(highlights, str):
            highlights = [h.strip() for h in highlights.split(",") if h.strip()]
        elif not isinstance(highlights, list):
            highlights = []
        doc_id = str(payload.get("id") or name).strip()
        return {
            "id": doc_id,
            "name": name,
            "state": state,
            "category": category,
            "bestTime": best_time,
            "sampleStartPrice": start_price,
            "image": image,
            "highlights": highlights,
            "description": description or f"Explore scenic {name} in {state}.",
            "isDemoData": True,
        }, None

    if collection_name == "packages":
        title = str(payload.get("title", "")).strip()
        tier = str(payload.get("tier", "Standard Package")).strip()
        destination = str(payload.get("destination", "")).strip()
        description = str(payload.get("description", "")).strip()
        image = str(payload.get("image", "images/placeholder-travel.svg")).strip() or "images/placeholder-travel.svg"
        try:
            duration_days = int(payload.get("durationDays", 3))
            price = int(payload.get("pricePerPerson", 0))
        except (TypeError, ValueError):
            return None, "durationDays and pricePerPerson must be integers."
        if len(title) < 3 or len(destination) < 2 or duration_days < 1 or price < 100:
            return None, "Package title, destination, durationDays (>= 1), and pricePerPerson (>= 100) are required."
        facilities = payload.get("facilities")
        if isinstance(facilities, str):
            facilities = [f.strip() for f in facilities.split(",") if f.strip()]
        elif not isinstance(facilities, list):
            facilities = []
        nights = max(0, duration_days - 1)
        duration_label = str(payload.get("durationLabel") or f"{duration_days} Days / {nights} Night{'s' if nights != 1 else ''}").strip()
        doc_id = str(payload.get("id") or _slugify(title)).strip()
        return {
            "id": doc_id,
            "title": title,
            "tier": tier,
            "destination": destination,
            "durationDays": duration_days,
            "durationLabel": duration_label,
            "pricePerPerson": price,
            "image": image,
            "facilities": facilities,
            "description": description or f"Curated {duration_label} tour in {destination}.",
            "isDemoData": True,
        }, None

    if collection_name == "buses":
        operator_name = str(payload.get("operatorName", "")).strip()
        bus_type = str(payload.get("busType", "AC Sleeper")).strip()
        departure = str(payload.get("departureTime", "")).strip()
        arrival = str(payload.get("arrivalTime", "")).strip()
        duration = str(payload.get("duration", "10h 00m (Est.)")).strip()
        time_slot = str(payload.get("timeSlot", "Night")).strip()
        image = str(payload.get("image", "images/bus-ac-sleeper.jpg")).strip() or "images/bus-ac-sleeper.jpg"
        try:
            fare = int(payload.get("illustrativeFare", 0))
        except (TypeError, ValueError):
            return None, "illustrativeFare must be an integer."
        if len(operator_name) < 3 or not departure or not arrival or fare < 100:
            return None, "operatorName, departureTime, arrivalTime, and illustrativeFare (>= 100) are required."
        doc_id = str(payload.get("id") or _slugify(f"{operator_name}-{bus_type}")).strip()
        return {
            "id": doc_id,
            "operatorName": operator_name,
            "busType": bus_type,
            "departureTime": departure,
            "arrivalTime": arrival,
            "duration": duration,
            "timeSlot": time_slot,
            "illustrativeFare": fare,
            "image": image,
            "isDemoData": True,
        }, None

    # cars
    name = str(payload.get("name", "")).strip()
    category = str(payload.get("category", "Sedan")).strip()
    image = str(payload.get("image", "images/car-sedan.jpg")).strip() or "images/car-sedan.jpg"
    try:
        capacity = int(payload.get("capacity", 4))
        fare = int(payload.get("baseDemoFare", 0))
    except (TypeError, ValueError):
        return None, "capacity and baseDemoFare must be integers."
    if len(name) < 2 or capacity < 1 or fare < 500:
        return None, "Car name, capacity (>= 1), and baseDemoFare (>= 500) are required."
    features = payload.get("features")
    if isinstance(features, str):
        features = [f.strip() for f in features.split(",") if f.strip()]
    elif not isinstance(features, list):
        features = [f"Up to {capacity} Passengers", "AC"]
    doc_id = str(payload.get("id") or _slugify(f"car-{category}-{name}")).strip()
    return {
        "id": doc_id,
        "name": name,
        "category": category,
        "capacity": capacity,
        "baseDemoFare": fare,
        "image": image,
        "features": features,
        "isDemoData": True,
    }, None


@admin_bp.get("/api/admin/summary")
@admin_bp.get("/api/admin/overview")
@require_admin
def get_admin_overview():
    """Return full Firestore statistics for the Admin Dashboard."""
    db = get_firestore_client()

    dest_count = len(list(db.collection("destinations").stream()))
    pkg_count = len(list(db.collection("packages").stream()))
    bus_count = len(list(db.collection("buses").stream()))
    car_count = len(list(db.collection("cars").stream()))

    all_bookings = [doc.to_dict() or {} for doc in db.collection("bookings").stream()]
    confirmed = [b for b in all_bookings if b.get("status") != "Cancelled"]
    cancelled = [b for b in all_bookings if b.get("status") == "Cancelled"]
    total_revenue = sum(
        int((b.get("calculatedFare") or {}).get("totalEstimatedFare", 0))
        for b in confirmed
    )

    return jsonify({
        "success": True,
        "adminEmail": request.firebase_user.get("email"),
        "catalogCounts": {
            "destinations": dest_count,
            "packages": pkg_count,
            "buses": bus_count,
            "cars": car_count,
            "totalCatalog": dest_count + pkg_count + bus_count + car_count,
        },
        "bookingStats": {
            "total": len(all_bookings),
            "confirmed": len(confirmed),
            "cancelled": len(cancelled),
            "estimatedRevenue": total_revenue,
        },
    }), 200


@admin_bp.get("/api/admin/bookings")
@require_admin
def admin_list_all_bookings():
    """List all Firestore bookings across all users for admin management."""
    db = get_firestore_client()
    service_filter = request.args.get("serviceType", "All").strip()
    status_filter = request.args.get("status", "All").strip()

    items = []
    for doc in db.collection("bookings").stream():
        b = doc.to_dict() or {}
        b.setdefault("booking_id", doc.id)
        match_srv = service_filter == "All" or b.get("serviceType") == service_filter
        match_status = status_filter == "All" or b.get("status") == status_filter
        if match_srv and match_status:
            items.append(b)

    items.sort(key=lambda b: b.get("createdAt", ""), reverse=True)
    return jsonify({
        "success": True,
        "count": len(items),
        "bookings": items,
    }), 200


@admin_bp.patch("/api/admin/bookings/<booking_id>/status")
@require_admin
def admin_update_booking_status(booking_id):
    """Update a booking's status (`Confirmed` or `Cancelled`) in Firestore."""
    db = get_firestore_client()
    payload = request.get_json(silent=True) or {}
    new_status = str(payload.get("status", "")).strip()
    if new_status not in ALLOWED_BOOKING_STATUSES:
        return jsonify({
            "success": False,
            "error": "status must be 'Confirmed' or 'Cancelled'.",
        }), 400

    doc_ref = db.collection("bookings").document(booking_id.strip())
    doc = doc_ref.get()
    if not doc.exists:
        return jsonify({"success": False, "error": f"Booking '{booking_id}' not found."}), 404

    doc_ref.update({"status": new_status, "confirmed": new_status == "Confirmed"})
    updated = doc.to_dict() or {}
    updated["status"] = new_status
    return jsonify({"success": True, "booking": updated}), 200


@admin_bp.delete("/api/admin/bookings/<booking_id>")
@require_admin
def admin_delete_booking(booking_id):
    """Delete a booking document from Firestore."""
    db = get_firestore_client()
    doc_ref = db.collection("bookings").document(booking_id.strip())
    if not doc_ref.get().exists:
        return jsonify({"success": False, "error": f"Booking '{booking_id}' not found."}), 404

    doc_ref.delete()
    return jsonify({"success": True, "deletedId": booking_id}), 200


@admin_bp.get("/api/admin/catalog/<collection_name>")
@require_admin
def admin_list_catalog(collection_name):
    """List all items in a Firestore catalog collection."""
    if collection_name not in ALLOWED_CATALOG_COLLECTIONS:
        return jsonify({"success": False, "error": "Invalid catalog collection."}), 400

    db = get_firestore_client()
    items = []
    for doc in db.collection(collection_name).stream():
        data = doc.to_dict() or {}
        data.setdefault("id", doc.id)
        items.append(data)

    return jsonify({"success": True, "collection": collection_name, "count": len(items), "items": items}), 200


@admin_bp.post("/api/admin/catalog/<collection_name>")
@require_admin
def admin_create_catalog_item(collection_name):
    """Create a new item in Firestore (`destinations`, `packages`, `buses`, or `cars`)."""
    if collection_name not in ALLOWED_CATALOG_COLLECTIONS:
        return jsonify({"success": False, "error": "Invalid catalog collection."}), 400

    payload = request.get_json(silent=True)
    item, err = _validate_catalog_payload(collection_name, payload)
    if err:
        return jsonify({"success": False, "error": err}), 400

    db = get_firestore_client()
    doc_ref = db.collection(collection_name).document(item["id"])
    if doc_ref.get().exists:
        return jsonify({"success": False, "error": f"Item with ID '{item['id']}' already exists."}), 409

    doc_ref.set(item)
    return jsonify({"success": True, "item": item}), 201


@admin_bp.put("/api/admin/catalog/<collection_name>/<item_id>")
@require_admin
def admin_update_catalog_item(collection_name, item_id):
    """Update an existing Firestore catalog item."""
    if collection_name not in ALLOWED_CATALOG_COLLECTIONS:
        return jsonify({"success": False, "error": "Invalid catalog collection."}), 400

    db = get_firestore_client()
    doc_ref = db.collection(collection_name).document(item_id.strip())
    if not doc_ref.get().exists:
        return jsonify({"success": False, "error": f"Item '{item_id}' not found."}), 404

    payload = request.get_json(silent=True) or {}
    payload["id"] = item_id.strip()
    item, err = _validate_catalog_payload(collection_name, payload)
    if err:
        return jsonify({"success": False, "error": err}), 400

    doc_ref.set(item)
    return jsonify({"success": True, "item": item}), 200


@admin_bp.delete("/api/admin/catalog/<collection_name>/<item_id>")
@require_admin
def admin_delete_catalog_item(collection_name, item_id):
    """Delete a catalog item from Firestore."""
    if collection_name not in ALLOWED_CATALOG_COLLECTIONS:
        return jsonify({"success": False, "error": "Invalid catalog collection."}), 400

    db = get_firestore_client()
    doc_ref = db.collection(collection_name).document(item_id.strip())
    if not doc_ref.get().exists:
        return jsonify({"success": False, "error": f"Item '{item_id}' not found."}), 404

    doc_ref.delete()
    return jsonify({"success": True, "deletedId": item_id}), 200
