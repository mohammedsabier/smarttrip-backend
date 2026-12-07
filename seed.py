"""
SmartTrip - One-Time Firestore Seed Script (seed.py)

Uploads the sample destinations, tour packages, buses, and cars from
services/sample_catalog.py into your Firebase Firestore database.

Run once after placing serviceAccountKey.json in SmartTrip/backend/config/:
    .\\venv\\Scripts\\python.exe seed.py
"""

from dotenv import load_dotenv

from config.firebase_config import get_firebase_status, init_firebase
from services.sample_catalog import (
    SAMPLE_BUSES,
    SAMPLE_CARS,
    SAMPLE_DESTINATIONS,
    SAMPLE_PACKAGES,
)


def seed_collection(db, collection_name, items):
    """Write each item using its `id` as the Firestore document ID (idempotent)."""
    collection_ref = db.collection(collection_name)
    for item in items:
        doc_id = item["id"]
        collection_ref.document(doc_id).set(item)
    print(f"Seeded {len(items)} documents into '{collection_name}' collection.")


def main():
    load_dotenv()
    db = init_firebase()
    if db is None:
        status = get_firebase_status()
        print("ERROR: Could not connect to Firebase Firestore.")
        print(status.get("error"))
        raise SystemExit(1)

    seed_collection(db, "destinations", SAMPLE_DESTINATIONS)
    seed_collection(db, "packages", SAMPLE_PACKAGES)
    seed_collection(db, "buses", SAMPLE_BUSES)
    seed_collection(db, "cars", SAMPLE_CARS)
    print("Firestore seeding complete!")


if __name__ == "__main__":
    main()
