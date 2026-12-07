"""
SmartTrip - Firebase Admin Configuration & Auth Middleware (config/firebase_config.py)

Initializes Firebase Admin SDK using the service account key path from .env
and provides Firestore client + ID token verification decorator for protected routes.
"""

from functools import wraps
import json
import os

import firebase_admin
from firebase_admin import auth, credentials, firestore
from flask import jsonify, request

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_db_client = None
_init_error = None


def init_firebase():
    """
    Initialize Firebase Admin SDK once.
    Supports:
    1) FIREBASE_SERVICE_ACCOUNT_JSON env var (ideal for Render/cloud hosts)
    2) GOOGLE_APPLICATION_CREDENTIALS file path (ideal for local dev)
    """
    global _db_client, _init_error

    if firebase_admin._apps:
        if _db_client is None:
            _db_client = firestore.client()
        return _db_client

    raw_json = (os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or "").strip()
    if raw_json:
        try:
            cred_dict = json.loads(raw_json)
            cred = credentials.Certificate(cred_dict)
            firebase_admin.initialize_app(cred)
            _db_client = firestore.client()
            _init_error = None
            return _db_client
        except Exception as exc:
            _init_error = f"Failed to initialize Firebase Admin from FIREBASE_SERVICE_ACCOUNT_JSON: {exc}"
            _db_client = None
            return None

    raw_cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "config/serviceAccountKey.json")
    cred_path = (
        raw_cred_path
        if os.path.isabs(raw_cred_path)
        else os.path.join(_BASE_DIR, raw_cred_path)
    )

    if not os.path.exists(cred_path):
        _init_error = (
            "Firebase credentials not configured. Set FIREBASE_SERVICE_ACCOUNT_JSON or place "
            "serviceAccountKey.json at SmartTrip/backend/config/serviceAccountKey.json."
        )
        _db_client = None
        return None

    try:
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
        _db_client = firestore.client()
        _init_error = None
        return _db_client
    except Exception as exc:
        _init_error = f"Failed to initialize Firebase Admin: {exc}"
        _db_client = None
        return None


def get_firestore_client():
    """Return initialized Firestore client, or try initializing if needed."""
    if _db_client is not None:
        return _db_client
    return init_firebase()


def get_firebase_status():
    """Return non-sensitive Firebase connection status for /api/health."""
    client = get_firestore_client()
    return {
        "firestore_connected": client is not None,
        "phase": "Phase 3 - Flask API + Firebase Firestore & Auth",
        "project_id_configured": bool(
            os.getenv("FIREBASE_PROJECT_ID") or os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
        ),
        "error": _init_error,
    }


def require_auth(view_func):
    """
    Decorator for protected Flask routes.
    Checks `Authorization: Bearer <firebase_id_token>` and attaches
    the decoded user info to `request.firebase_user`.
    """

    @wraps(view_func)
    def decorated(*args, **kwargs):
        if get_firestore_client() is None:
            return (
                jsonify({
                    "success": False,
                    "error": _init_error or "Firebase is not configured on the backend yet.",
                }),
                503,
            )

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return (
                jsonify({
                    "success": False,
                    "error": "Missing or invalid Authorization header. Please log in first.",
                }),
                401,
            )

        id_token = auth_header.split(" ", 1)[1].strip()
        if not id_token:
            return (
                jsonify({
                    "success": False,
                    "error": "Empty Firebase ID token.",
                }),
                401,
            )

        try:
            decoded_token = auth.verify_id_token(id_token)
            request.firebase_user = decoded_token
        except Exception:
            return (
                jsonify({
                    "success": False,
                    "error": "Invalid or expired Firebase ID token. Please log in again.",
                }),
                401,
            )

        return view_func(*args, **kwargs)

    return decorated


def require_admin(view_func):
    """
    Decorator for Admin-only Flask routes.
    First verifies Firebase ID token, then checks whether the user's email
    is listed in ADMIN_EMAILS in .env.
    """

    @wraps(view_func)
    @require_auth
    def decorated(*args, **kwargs):
        raw_admins = os.getenv("ADMIN_EMAILS", "")
        allowed_emails = {
            email.strip().lower()
            for email in raw_admins.split(",")
            if email.strip()
        }
        user_email = (request.firebase_user.get("email") or "").strip().lower()

        if not allowed_emails or user_email not in allowed_emails:
            return (
                jsonify({
                    "success": False,
                    "error": (
                        f"Admin access denied for '{user_email or 'unknown'}'. "
                        "Add this email to ADMIN_EMAILS in SmartTrip/backend/.env and restart Flask."
                    ),
                }),
                403,
            )

        return view_func(*args, **kwargs)

    return decorated
