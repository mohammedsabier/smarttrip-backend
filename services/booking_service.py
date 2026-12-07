"""
SmartTrip - Booking Business Logic & Firestore Persistence (services/booking_service.py)

Responsibilities:
1. Validate incoming JSON payloads (customer info, travel dates, passengers).
2. Verify that requested services and package/bus/car IDs exist in Firestore.
3. Recalculate fares strictly on the server (never trust client-sent totals).
4. Save, list, inspect, and cancel user bookings in Firebase Firestore.
"""

from datetime import date, datetime
import random
import re

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
PHONE_REGEX = re.compile(r"^[6-9]\d{9}$")

ALLOWED_SERVICES = {"Bus", "Car", "Tour Package"}
ALLOWED_TRIP_TYPES = {"One Way", "Round Trip"}

COLLECTION_BY_SERVICE = {
    "Bus": "buses",
    "Car": "cars",
    "Tour Package": "packages",
}


def validate_travel_date(date_str):
    """Validate YYYY-MM-DD date string and reject past dates."""
    if not isinstance(date_str, str) or not date_str.strip():
        return None, "Travel date is required in YYYY-MM-DD format."

    cleaned = date_str.strip()
    try:
        parsed_date = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError:
        return None, "Invalid travel date format. Expected YYYY-MM-DD."

    if parsed_date < date.today():
        return None, "Past travel dates are not allowed. Choose today or a future date."

    return cleaned, None


def validate_passenger_count(raw_value, max_allowed=12):
    """Validate passenger count is an integer within [1, max_allowed]."""
    if isinstance(raw_value, bool) or raw_value is None:
        return None, f"Passenger count must be a whole number between 1 and {max_allowed}."

    try:
        count = int(raw_value)
    except (TypeError, ValueError):
        return None, f"Passenger count must be a whole number between 1 and {max_allowed}."

    if count < 1 or count > max_allowed:
        return None, f"Passenger count must be between 1 and {max_allowed}."

    return count, None


def validate_bus_search(payload):
    """Validate POST /api/buses/search request body."""
    if not isinstance(payload, dict):
        return None, ["Request body must be valid JSON."]

    errors = []
    origin = str(payload.get("from", "")).strip()
    destination = str(payload.get("to", "")).strip()
    bus_type = str(payload.get("busType", "All")).strip() or "All"

    if len(origin) < 2:
        errors.append("Origin ('from') must be at least 2 characters.")
    if len(destination) < 2:
        errors.append("Destination ('to') must be at least 2 characters.")
    elif origin and origin.lower() == destination.lower():
        errors.append("Destination cannot be the same as origin.")

    valid_date, date_err = validate_travel_date(payload.get("date"))
    if date_err:
        errors.append(date_err)

    pax_count, pax_err = validate_passenger_count(payload.get("passengers", 1), max_allowed=10)
    if pax_err:
        errors.append(pax_err)

    if errors:
        return None, errors

    return {
        "from": origin,
        "to": destination,
        "date": valid_date,
        "passengers": pax_count,
        "busType": bus_type,
    }, None


def find_catalog_item_in_firestore(db, service_type, item_id):
    """Verify that the requested itemId exists in Firestore."""
    collection_name = COLLECTION_BY_SERVICE.get(service_type)
    if not collection_name:
        return None
    doc = db.collection(collection_name).document(item_id).get()
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    data.setdefault("id", doc.id)
    return data


def calculate_server_fare(service_type, item, passengers, trip_type="One Way"):
    """
    Recalculate fare strictly on the server from Firestore catalog rates.
    Any price sent by the browser is completely ignored.
    """
    if service_type == "Bus":
        unit_price = int(item["illustrativeFare"])
        base_fare = unit_price * passengers
        extra_fee = 0
        estimated_tax = round(base_fare * 0.05)
        total_fare = base_fare + estimated_tax
        assumptions = (
            "Server-calculated fare: illustrative fare per passenger "
            "x passenger count + 5% estimated tax."
        )
    elif service_type == "Tour Package":
        unit_price = int(item["pricePerPerson"])
        base_fare = unit_price * passengers
        extra_fee = 0
        estimated_tax = round(base_fare * 0.05)
        total_fare = base_fare + estimated_tax
        assumptions = (
            "Server-calculated fare: package price per person "
            "x passenger count + 5% estimated tax."
        )
    else:  # Car
        unit_price = int(item["baseDemoFare"])
        base_fare = unit_price
        extra_fee = round(base_fare * 0.5) if trip_type == "Round Trip" else 0
        estimated_tax = 0
        total_fare = base_fare + extra_fee
        assumptions = (
            "Server-calculated flat per-vehicle rate (+50% for Round Trip). "
            "Tolls, parking, and state permits excluded."
        )

    return {
        "unitPrice": unit_price,
        "baseFare": base_fare,
        "extraAdjustment": extra_fee,
        "estimatedTax": estimated_tax,
        "totalEstimatedFare": total_fare,
        "currency": "INR",
        "isDemoPrice": True,
        "assumptions": assumptions,
    }


def create_booking_in_firestore(db, payload, firebase_user):
    """
    Validate a booking request, verify the Firestore catalog item exists,
    recalculate fares on the server, and save to Firestore `bookings` collection.
    Returns (record_dict, status_code, error_list).
    """
    if not isinstance(payload, dict):
        return None, 400, ["Request body must be valid JSON."]

    errors = []

    service_type = str(payload.get("serviceType", "")).strip()
    item_id = str(payload.get("itemId", "")).strip()
    customer_name = str(payload.get("customerName", "")).strip()
    customer_email = str(payload.get("customerEmail", "")).strip()
    customer_phone = str(payload.get("customerPhone", "")).replace(" ", "")
    trip_type = str(payload.get("tripType", "One Way")).strip() or "One Way"
    route_label = str(payload.get("route", "")).strip()
    notes = str(payload.get("notes", "")).strip()

    if service_type not in ALLOWED_SERVICES:
        errors.append("serviceType must be one of: 'Bus', 'Car', or 'Tour Package'.")
    if not item_id:
        errors.append("itemId is required.")

    if len(customer_name) < 3:
        errors.append("customerName must be at least 3 characters.")
    if not EMAIL_REGEX.match(customer_email):
        errors.append("customerEmail must be a valid email address.")
    if not PHONE_REGEX.match(customer_phone):
        errors.append("customerPhone must be a valid 10-digit Indian mobile number.")

    valid_date, date_err = validate_travel_date(payload.get("travelDate"))
    if date_err:
        errors.append(date_err)

    pax_count, pax_err = validate_passenger_count(payload.get("passengers"), max_allowed=12)
    if pax_err:
        errors.append(pax_err)

    if service_type == "Car" and trip_type not in ALLOWED_TRIP_TYPES:
        errors.append("tripType for Car bookings must be 'One Way' or 'Round Trip'.")

    if errors:
        return None, 400, errors

    # Verify requested item exists in Firestore
    item = find_catalog_item_in_firestore(db, service_type, item_id)
    if not item:
        return (
            None,
            404,
            [f"Requested {service_type} item '{item_id}' was not found in Firestore."],
        )

    # Enforce vehicle/bus capacity limits
    if service_type == "Car" and pax_count > int(item["capacity"]):
        return (
            None,
            400,
            [
                f"{item['category']} supports up to {item['capacity']} passengers, "
                f"cannot accommodate {pax_count} passengers."
            ],
        )
    if service_type == "Bus" and pax_count > 10:
        return None, 400, ["Bus requests are limited to 10 passengers maximum."]

    # Recalculate fare strictly on the server
    fare_breakdown = calculate_server_fare(
        service_type=service_type,
        item=item,
        passengers=pax_count,
        trip_type=trip_type,
    )

    # Generate unique Firestore booking document ID
    bookings_ref = db.collection("bookings")
    booking_id = f"ST-{date.today().year}-{random.randint(1000, 9999)}"
    while bookings_ref.document(booking_id).get().exists:
        booking_id = f"ST-{date.today().year}-{random.randint(1000, 9999)}"

    item_title = item.get("title") or item.get("operatorName") or item.get("name")
    uid = firebase_user.get("uid")

    record = {
        "booking_id": booking_id,
        "userId": uid,
        "userEmail": firebase_user.get("email", customer_email),
        "serviceType": service_type,
        "itemId": item_id,
        "itemTitle": item_title,
        "route": route_label or item.get("destination", "Custom Route"),
        "travelDate": valid_date,
        "passengers": pax_count,
        "tripType": trip_type if service_type == "Car" else None,
        "customer": {
            "name": customer_name,
            "email": customer_email,
            "phone": customer_phone,
        },
        "notes": notes,
        "calculatedFare": fare_breakdown,
        "paymentMode": "No Real Payment Gateway (Project Demo)",
        "checksPassed": True,
        "confirmed": True,
        "permanentlySaved": True,
        "status": "Confirmed",
        "createdAt": datetime.utcnow().isoformat() + "Z",
    }

    bookings_ref.document(booking_id).set(record)
    return record, 201, None


def list_user_bookings(db, uid):
    """Fetch all bookings belonging to the authenticated Firebase user."""
    docs = db.collection("bookings").where("userId", "==", uid).stream()
    items = [doc.to_dict() for doc in docs]
    items.sort(key=lambda b: b.get("createdAt", ""), reverse=True)
    return items


def get_user_booking(db, booking_id, uid):
    """Fetch a single booking from Firestore if owned by `uid`."""
    doc = db.collection("bookings").document(booking_id).get()
    if not doc.exists:
        return None, 404
    data = doc.to_dict() or {}
    if data.get("userId") != uid:
        return None, 403
    return data, 200


def cancel_user_booking(db, booking_id, uid):
    """Mark a user's booking as Cancelled in Firestore."""
    doc_ref = db.collection("bookings").document(booking_id)
    doc = doc_ref.get()
    if not doc.exists:
        return None, 404
    data = doc.to_dict() or {}
    if data.get("userId") != uid:
        return None, 403
    doc_ref.update({"status": "Cancelled"})
    data["status"] = "Cancelled"
    return data, 200
