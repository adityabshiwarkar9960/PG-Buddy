from __future__ import annotations
import base64
import calendar
import json
import mimetypes
import os
import re
import smtplib
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
MAX_IMAGE_SIZE_BYTES = 600 * 1024
MAX_IMAGE_COUNT = 4
MAX_COLLEGE_ID_IMAGE_SIZE_BYTES = 2 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

DEFAULT_PGS = [
    {
        "name": "Sunrise PG",
        "area": "Fetri",
        "city": "nagpur",
        "rent": 6000,
        "facilities": "WiFi, Food, Laundry",
        "gender": "Female",
        "vacant_seats": 5,
        "warden_contact": "9999991111",
        "owner_contact": "9999992222",
    },
    {
        "name": "Student Home PG",
        "area": "nagpur",
        "city": "nagpur",
        "rent": 5000,
        "facilities": "WiFi, Study Room",
        "gender": "Female",
        "vacant_seats": 4,
        "warden_contact": "9999993333",
        "owner_contact": "9999994444",
    },
    {
        "name": "Green Valley PG",
        "area": "Friends colony",
        "city": "nagpur",
        "rent": 6500,
        "facilities": "Food, Parking",
        "gender": "Male",
        "vacant_seats": 6,
        "warden_contact": "9999995555",
        "owner_contact": "9999996666",
    },
    {
        "name": "Sweet Home PG",
        "area": "Katol Naka",
        "city": "nagpur",
        "rent": 6000,
        "facilities": "WiFi, Food, Laundry",
        "gender": "Male",
        "vacant_seats": 5,
        "warden_contact": "9999997777",
        "owner_contact": "9999998888",
    },
    {
        "name": "Sai Krupa PG",
        "area": "Fetri",
        "city": "nagpur",
        "rent": 5000,
        "facilities": "WiFi, Study Room",
        "gender": "Female",
        "vacant_seats": 3,
        "warden_contact": "9888881111",
        "owner_contact": "9888882222",
    },
    {
        "name": "Veesh PG",
        "area": "friends Colony",
        "city": "nagpur",
        "rent": 6500,
        "facilities": "Food, Parking",
        "gender": "Male",
        "vacant_seats": 7,
        "warden_contact": "9888883333",
        "owner_contact": "9888884444",
    },
    {
        "name": "Ramreet PG",
        "area": "Katol Naka",
        "city": "Nagpur",
        "rent": 7500,
        "facilities": "WiFi, Food",
        "gender": "Female",
        "vacant_seats": 5,
        "warden_contact": "9777771111",
        "owner_contact": "9777772222",
    },
    {
        "name": "Elite Living PG",
        "area": "pune",
        "city": "pune",
        "rent": 8500,
        "facilities": "AC, WiFi, Laundry",
        "gender": "Female",
        "vacant_seats": 4,
        "warden_contact": "9777773333",
        "owner_contact": "9777774444",
    },
    {
        "name": "City View PG",
        "area": "pune",
        "city": "pune",
        "rent": 6800,
        "facilities": "Food, Study Room",
        "gender": "Male",
        "vacant_seats": 6,
        "warden_contact": "9666661111",
        "owner_contact": "9666662222",
    },
    {
        "name": "Sunrise PG Pune",
        "area": "pune",
        "city": "pune",
        "rent": 6000,
        "facilities": "WiFi, Food, Laundry",
        "gender": "Male",
        "vacant_seats": 5,
        "warden_contact": "9666663333",
        "owner_contact": "9666664444",
    },
    {
        "name": "Eligibal PG",
        "area": "pune",
        "city": "pune",
        "rent": 5000,
        "facilities": "WiFi, Study Room",
        "gender": "Female",
        "vacant_seats": 5,
        "warden_contact": "9555551111",
        "owner_contact": "9555552222",
    },
]

CITY_RESOURCES: list[dict[str, str]] = []

RESOURCE_TYPES: dict[str, dict[str, str]] = {}

RESOURCE_PROVIDERS: dict[str, list[dict[str, str]]] = {}

RESOURCE_PROVIDERS_BY_CITY: dict[str, dict[str, list[dict[str, str]]]] = {}

STUDENT_HELP_SERVICES: dict[str, dict[str, Any]] = {}

HOSPITALS_BY_CITY: dict[str, list[dict[str, str]]] = {}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("PG_BUDDY_SECRET", "pgbuddy-dev-secret")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["MONGO_URI"] = os.environ.get("MONGO_URI", "").strip() or "mongodb://localhost:27017/pgbuddy"
app.config["MONGO_DB_NAME"] = os.environ.get("MONGO_DB_NAME", "").strip() or "pgbuddy"

_mongo_clients: dict[str, MongoClient] = {}


def get_mongo_client() -> MongoClient:
    uri = app.config.get("MONGO_URI", "mongodb://localhost:27017/pgbuddy")
    client = _mongo_clients.get(uri)
    if client is None:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        _mongo_clients[uri] = client
    return client


def get_db() -> Database:
    if "db" not in g:
        client = get_mongo_client()
        db_name = (app.config.get("MONGO_DB_NAME") or "").strip()
        if db_name:
            g.db = client[db_name]
        else:
            try:
                g.db = client.get_default_database()
            except Exception:
                g.db = client["pgbuddy"]
    return g.db


def get_next_sequence(db: Database, name: str) -> int:
    doc = db.counters.find_one_and_update(
        {"_id": name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(doc["seq"])


def clean_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None:
        return None
    return {key: value for key, value in doc.items() if key != "_id"}


@app.template_filter("inr")
def inr_filter(value: Any) -> str:
    try:
        amount = int(value)
    except (TypeError, ValueError):
        amount = 0
    return f"₹{amount:,}"


@app.template_filter("media_url")
def media_url_filter(value: Any) -> str:
    path = str(value or "").strip().replace("\\", "/")
    if not path:
        return ""
    if path.startswith("http://") or path.startswith("https://") or path.startswith("data:"):
        return path
    if path.startswith("/media/"):
        return path
    if path.startswith("media/"):
        return f"/{path}"
    if path.startswith("/static/"):
        return path
    if path.startswith("/"):
        path = path[1:]
    return url_for("static", filename=path)


def store_upload_in_mongodb(raw_bytes: bytes, filename: str, content_type: str | None = None) -> str:
    db = get_db()
    file_id = uuid.uuid4().hex
    guessed_type = content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    db.uploaded_files.insert_one(
        {
            "id": file_id,
            "filename": filename,
            "content_type": guessed_type,
            "data_b64": base64.b64encode(raw_bytes).decode("ascii"),
            "size": len(raw_bytes),
            "created_at": utc_now_str(),
        }
    )
    return f"media/{file_id}"


@app.get("/media/<file_id>")
def serve_media(file_id: str):
    doc = get_db().uploaded_files.find_one({"id": file_id}, {"_id": 0, "data_b64": 1, "content_type": 1})
    if not doc or not doc.get("data_b64"):
        abort(404)
    raw = base64.b64decode(doc["data_b64"])
    response = Response(raw, mimetype=doc.get("content_type") or "application/octet-stream")
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


def utc_now_str() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def generate_reset_token(email: str) -> str:
    jti = uuid.uuid4().hex
    db = get_db()
    db.password_reset_tokens.insert_one(
        {
            "jti": jti,
            "email": email,
            "used": False,
            "created_at": utc_now_str(),
        }
    )
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    return serializer.dumps({"email": email, "jti": jti}, salt="password-reset-salt")


def verify_reset_token(token: str, expiration: int = 3600) -> tuple[str | None, str | None]:
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    try:
        payload = serializer.loads(token, salt="password-reset-salt", max_age=expiration)
        if not isinstance(payload, dict):
            return None, None
        email = str(payload.get("email") or "").strip().lower()
        jti = str(payload.get("jti") or "").strip()
        if not email or not jti:
            return None, None
        record = get_db().password_reset_tokens.find_one({"jti": jti, "email": email, "used": False})
        if not record:
            return None, None
        return email, jti
    except (SignatureExpired, BadSignature):
        return None, None


def send_reset_email(to_email: str, reset_url: str) -> bool:
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = parse_int(os.environ.get("SMTP_PORT", "587").strip(), min_value=1) or 587
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user

    if not smtp_user or not smtp_password:
        print("\n[WARNING] SMTP_USER / SMTP_PASSWORD not set in .env — email not sent over SMTP.")
        print(f"--- MOCK RESET EMAIL TO: {to_email} ---")
        print(f"Reset link (expires in 1 hour):\n{reset_url}")
        print("------------------------------------------\n")
        return False

    msg = EmailMessage()
    msg["Subject"] = "PG Buddy - Password Reset Request"
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Hello,\n\n"
        f"We received a request to reset your PG Buddy password.\n"
        f"Click the link below to create a new password (valid for 1 hour, single use):\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email.\n\n"
        f"- PG Buddy Team"
    )
    msg.add_alternative(
        f"""
        <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;">
            <h2 style="color: #2980b9; margin-top: 0;">PG Buddy Password Reset</h2>
            <p style="color: #2c3e50;">We received a request to reset your password.</p>
            <p style="margin: 24px 0;">
                <a href="{reset_url}" style="background: #2980b9; color: #fff; padding: 12px 22px; border-radius: 8px; text-decoration: none; font-weight: 600;">
                    Reset Password
                </a>
            </p>
            <p style="color: #64748b; font-size: 13px;">This link expires in 1 hour and can only be used once.</p>
            <p style="color: #64748b; font-size: 13px;">If the button doesn't work, copy and paste this URL:<br>{reset_url}</p>
        </div>
        """,
        subtype="html",
    )

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        return True
    except Exception as exc:
        print(f"[ERROR] Failed to send reset email to {to_email}: {exc}")
        print(f"Fallback reset link: {reset_url}")
        return False


ADMIN_RESOURCE_CATEGORIES = [
    "Hospitals and Clinics",
    "Medical Stores",
    "Restaurants and Hotels",
    "Grocery Stores",
    "Colleges and Educational Institutions",
    "Bus Stops",
    "Railway Stations",
    "ATMs and Banks",
    "Police Stations",
    "Shopping Centers",
    "Other Essential Services",
]


def init_db() -> None:
    db = get_db()
    db.users.create_index([("id", ASCENDING)], unique=True)
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.pgs.create_index([("id", ASCENDING)], unique=True)
    db.pgs.create_index([("owner_id", ASCENDING)])
    db.pgs.create_index([("approval_status", ASCENDING)])
    db.enrollments.create_index([("id", ASCENDING)], unique=True)
    db.enrollments.create_index([("student_id", ASCENDING), ("active", ASCENDING)])
    db.enrollments.create_index([("pg_id", ASCENDING), ("active", ASCENDING)])
    db.owner_messages.create_index([("id", ASCENDING)], unique=True)
    db.owner_messages.create_index([("enrollment_id", ASCENDING)])
    db.complaints.create_index([("id", ASCENDING)], unique=True)
    db.complaints.create_index([("pg_id", ASCENDING)])
    db.complaints.create_index([("user_id", ASCENDING)])
    db.enrollment_requests.create_index([("id", ASCENDING)], unique=True)
    db.enrollment_requests.create_index([("pg_id", ASCENDING), ("status", ASCENDING)])
    db.enrollment_requests.create_index([("student_id", ASCENDING), ("status", ASCENDING)])
    db.pg_resources.create_index([("id", ASCENDING)], unique=True)
    db.pg_resources.create_index([("pg_id", ASCENDING)])
    db.pg_resources.create_index([("category", ASCENDING)])
    db.direct_messages.create_index([("id", ASCENDING)], unique=True)
    db.direct_messages.create_index([("sender_id", ASCENDING), ("receiver_id", ASCENDING)])
    db.direct_messages.create_index([("receiver_id", ASCENDING), ("is_read", ASCENDING)])
    db.password_reset_tokens.create_index([("jti", ASCENDING)], unique=True)
    db.password_reset_tokens.create_index([("email", ASCENDING)])
    db.uploaded_files.create_index([("id", ASCENDING)], unique=True)


def ensure_admin_user() -> None:
    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    admin_password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "").strip()
    admin_password_plain = os.environ.get("ADMIN_PASSWORD", "")

    if not admin_email:
        return

    if not admin_password_hash and admin_password_plain:
        admin_password_hash = generate_password_hash(admin_password_plain)

    if not admin_password_hash:
        return

    db = get_db()
    existing = db.users.find_one({"email": admin_email}, {"_id": 0})
    if existing:
        db.users.update_one(
            {"email": admin_email},
            {
                "$set": {
                    "role": "Admin",
                    "is_blocked": False,
                    "password_hash": admin_password_hash,
                }
            },
        )
    else:
        db.users.insert_one(
            {
                "id": get_next_sequence(db, "users"),
                "role": "Admin",
                "name": "PG Buddy Admin",
                "email": admin_email,
                "password_hash": admin_password_hash,
                "gender": "",
                "extra": "System Administrator",
                "contact": "",
                "is_blocked": False,
                "created_at": utc_now_str(),
                "student_notifications_seen_at": "",
            }
        )


def seed_default_pgs() -> None:
    db = get_db()
    if db.pgs.count_documents({}) > 0:
        return

    now = utc_now_str()
    docs = []
    for pg in DEFAULT_PGS:
        docs.append(
            {
                "id": get_next_sequence(db, "pgs"),
                "owner_id": None,
                "name": pg["name"],
                "area": pg["area"],
                "city": pg["city"],
                "rent": pg["rent"],
                "facilities": pg.get("facilities", ""),
                "gender": pg["gender"],
                "vacant_seats": pg.get("vacant_seats", 0),
                "warden_contact": pg.get("warden_contact", ""),
                "owner_contact": pg.get("owner_contact", ""),
                "lat": None,
                "lng": None,
                "image_urls": [],
                "approval_status": "Approved",
                "admin_note": "",
                "created_at": now,
                "updated_at": now,
            }
        )
    if docs:
        db.pgs.insert_many(docs)


def validate_student_profile_form() -> tuple[dict[str, str] | None, str | None]:
    name = request.form.get("studentName", "").strip()
    contact = request.form.get("contact", "").strip()
    gender = request.form.get("gender", "").strip()
    college = request.form.get("college", "").strip()

    if not all([name, contact, gender, college]):
        return None, "Please fill all required profile fields."

    if not is_digits_10(contact):
        return None, "Contact number must be exactly 10 digits."

    allowed_genders = {"Male", "Female", "Prefer not to say"}
    if gender not in allowed_genders:
        return None, "Please select a valid gender option."

    return {
        "name": name,
        "contact": contact,
        "gender": gender,
        "extra": college,
    }, None


def validate_owner_profile_form() -> tuple[dict[str, str] | None, str | None]:
    name = request.form.get("ownerName", "").strip()
    contact = request.form.get("contact", "").strip()

    if not all([name, contact]):
        return None, "Please fill all required profile fields."

    if not is_digits_10(contact):
        return None, "Contact number must be exactly 10 digits."

    return {
        "name": name,
        "contact": contact,
    }, None


def parse_image_urls(raw: str | list[Any] | None) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        parsed = raw
    else:
        try:
            parsed = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return []
    if not isinstance(parsed, list):
        return []
    result: list[str] = []
    for item in parsed:
        value = str(item).strip()
        if value and value not in result:
            result.append(value)
    return result[:MAX_IMAGE_COUNT]


def normalize_resource_name(name: str) -> str:
    lower = name.lower()
    if any(token in lower for token in ["mess", "food", "delivery"]):
        return "Mess & Food"
    if any(token in lower for token in ["laundry", "washing"]):
        return "Laundry"
    if any(token in lower for token in ["medical", "clinic", "hospital", "pharmacy", "store"]):
        return "Medical"
    if any(token in lower for token in ["shop", "grocery", "market"]):
        return "Shops"
    if any(token in lower for token in ["transport", "bus", "metro", "auto"]):
        return "Transport"
    if any(token in lower for token in ["library", "study", "center", "tutor"]):
        return "Study Centers"
    if any(token in lower for token in ["gym", "fitness", "workout"]):
        return "Gym"
    return name


def resolve_city_key(city: str, city_map: dict[str, Any]) -> str | None:
    wanted = (city or "").strip().lower()
    if not wanted:
        return None
    for known_city in city_map:
        if known_city.lower() == wanted:
            return known_city
    return None


def get_resource_providers(city: str, resource_type: str) -> tuple[list[dict[str, str]], str]:
    city_key = resolve_city_key(city, RESOURCE_PROVIDERS_BY_CITY)
    if city_key:
        providers = RESOURCE_PROVIDERS_BY_CITY.get(city_key, {}).get(resource_type)
        if providers:
            return providers, city_key

    return RESOURCE_PROVIDERS.get(resource_type, []), (city or "Nearby Area")


def parse_int(value: str, *, min_value: int | None = None) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if min_value is not None and parsed < min_value:
        return None
    return parsed


def parse_lat_lng(value: str, *, minimum: float, maximum: float) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed < minimum or parsed > maximum:
        return None
    return parsed


def is_digits_10(value: str) -> bool:
    return len(value) == 10 and value.isdigit()


def allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_IMAGE_EXTENSIONS


def save_uploaded_images(files: list[Any]) -> list[str]:
    saved: list[str] = []

    for upload in files:
        if not upload or not getattr(upload, "filename", ""):
            continue
        if len(saved) >= MAX_IMAGE_COUNT:
            break

        filename = secure_filename(upload.filename)
        if not filename or not allowed_file(filename):
            raise ValueError("Only png, jpg, jpeg, gif, and webp files are supported.")

        raw_bytes = upload.read()
        if len(raw_bytes) > MAX_IMAGE_SIZE_BYTES:
            raise ValueError("Each image must be 600 KB or smaller.")

        saved.append(store_upload_in_mongodb(raw_bytes, filename, getattr(upload, "mimetype", None)))

    return saved


def save_uploaded_image(upload: Any, *, max_size_bytes: int) -> str:
    if not upload or not getattr(upload, "filename", ""):
        raise ValueError("Please upload a college ID image.")

    filename = secure_filename(upload.filename)
    if not filename or not allowed_file(filename):
        raise ValueError("College ID image must be png, jpg, jpeg, gif, or webp.")

    raw_bytes = upload.read()
    if len(raw_bytes) > max_size_bytes:
        raise ValueError("College ID image must be 2 MB or smaller.")

    return store_upload_in_mongodb(raw_bytes, filename, getattr(upload, "mimetype", None))


def remove_uploaded_file(relative_path: str) -> None:
    value = (relative_path or "").strip().replace("\\", "/")
    if not value:
        return
    if value.startswith("/"):
        value = value[1:]
    if value.startswith("media/"):
        file_id = value.split("/", 1)[1].strip()
        if file_id:
            get_db().uploaded_files.delete_one({"id": file_id})
        return
    if not value.startswith("uploads/"):
        return

    absolute_path = (BASE_DIR / "static" / value).resolve()
    uploads_root = UPLOAD_FOLDER.resolve()
    if uploads_root not in absolute_path.parents:
        return
    if absolute_path.exists() and absolute_path.is_file():
        absolute_path.unlink()


def delete_all_saved_user_data() -> int:
    db = get_db()
    user_count = int(db.users.count_documents({}))

    upload_paths: set[str] = set()

    for row in db.enrollments.find(
        {"college_id_image": {"$exists": True, "$ne": ""}},
        {"college_id_image": 1, "_id": 0},
    ):
        img = str(row.get("college_id_image") or "").strip()
        if img:
            upload_paths.add(img)

    for row in db.enrollment_requests.find(
        {"college_id_image": {"$exists": True, "$ne": ""}},
        {"college_id_image": 1, "_id": 0},
    ):
        img = str(row.get("college_id_image") or "").strip()
        if img:
            upload_paths.add(img)

    for row in db.pgs.find({"owner_id": {"$ne": None}}, {"image_urls": 1, "_id": 0}):
        for image_path in parse_image_urls(row.get("image_urls")):
            upload_paths.add(image_path)

    db.owner_messages.delete_many({})
    db.enrollment_requests.delete_many({})
    db.enrollments.delete_many({})
    db.complaints.delete_many({})
    db.businesses.delete_many({})
    db.pgs.delete_many({"owner_id": {"$ne": None}})
    db.users.delete_many({})

    for image_path in upload_paths:
        remove_uploaded_file(image_path)

    return user_count


def current_user() -> dict[str, Any] | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    return clean_doc(get_db().users.find_one({"id": user_id}, {"_id": 0}))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please login first.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(role: str):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please login first.", "error")
                return redirect(url_for("login"))
            if g.user["role"] != role:
                flash("You are not allowed to access this page.", "error")
                if g.user["role"] == "Admin":
                    return redirect(url_for("admin_dashboard"))
                if g.user["role"] == "Owner":
                    return redirect(url_for("owner_dashboard"))
                return redirect(url_for("profile"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin authentication required."}), 401
            flash("Please login as Admin to access this page.", "error")
            return redirect(url_for("admin_login"))
        if g.user.get("role") != "Admin":
            if request.path.startswith("/api/"):
                return jsonify({"error": "Forbidden: Admin access required."}), 403
            flash("Unauthorized: Admin access required.", "error")
            if g.user.get("role") == "Owner":
                return redirect(url_for("owner_dashboard"))
            return redirect(url_for("profile"))
        return view(*args, **kwargs)

    return wrapped


def pg_row_to_dict(row: dict[str, Any]) -> dict[str, Any]:
    data = clean_doc(row) or {}
    data["image_urls"] = parse_image_urls(data.get("image_urls"))
    return data


def get_active_enrollment_for_student(student_id: int) -> dict[str, Any] | None:
    db = get_db()
    enrollment = clean_doc(
        db.enrollments.find_one(
            {"student_id": student_id, "active": 1},
            {"_id": 0},
            sort=[("id", DESCENDING)],
        )
    )
    if enrollment is None:
        return None

    pg = clean_doc(db.pgs.find_one({"id": enrollment["pg_id"]}, {"_id": 0}))
    if pg is None:
        return None

    owner = None
    if pg.get("owner_id") is not None:
        owner = db.users.find_one({"id": pg["owner_id"]}, {"_id": 0, "name": 1, "email": 1})

    enrollment.update(
        {
            "pg_id": pg["id"],
            "pg_name": pg["name"],
            "pg_city": pg["city"],
            "pg_area": pg["area"],
            "pg_rent": pg["rent"],
            "pg_gender": pg["gender"],
            "pg_vacant_seats": pg["vacant_seats"],
            "pg_warden_contact": pg.get("warden_contact", ""),
            "pg_owner_contact": pg.get("owner_contact", ""),
            "pg_lat": pg.get("lat"),
            "pg_lng": pg.get("lng"),
            "pg_image_urls": parse_image_urls(pg.get("image_urls")),
            "owner_name": (owner or {}).get("name", ""),
            "owner_email": (owner or {}).get("email", ""),
        }
    )
    return enrollment


def get_owner_pgs_with_students(owner_id: int) -> list[dict[str, Any]]:
    db = get_db()
    pg_rows = list(
        db.pgs.find({"owner_id": owner_id}, {"_id": 0}).sort(
            [("updated_at", DESCENDING), ("id", DESCENDING)]
        )
    )

    result: list[dict[str, Any]] = []
    for row in pg_rows:
        pg = pg_row_to_dict(row)
        enrollment_rows = list(
            db.enrollments.find(
                {"pg_id": pg["id"], "active": 1},
                {"_id": 0},
            ).sort("id", DESCENDING)
        )

        enrolled_students: list[dict[str, Any]] = []
        for enrollment_dict in enrollment_rows:
            message_rows = list(
                db.owner_messages.find(
                    {"enrollment_id": enrollment_dict["id"]},
                    {"_id": 0, "id": 1, "text": 1, "sent_at": 1},
                ).sort("id", DESCENDING)
            )
            enrollment_dict["owner_messages"] = message_rows
            enrolled_students.append(enrollment_dict)

        pg["enrolled_students"] = enrolled_students
        result.append(pg)

    return result


def mask_student_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        return "Anonymous Student"
    if len(cleaned) == 1:
        return "*"
    return cleaned[0] + ("*" * (len(cleaned) - 1))


def get_owner_pg_lookup(db: Database, owner_id: int) -> tuple[dict[int, str], dict[str, str]]:
    owner_pgs = list(db.pgs.find({"owner_id": owner_id}, {"_id": 0, "id": 1, "name": 1}))
    pg_id_to_name: dict[int, str] = {}
    pg_name_lower_to_name: dict[str, str] = {}
    for pg in owner_pgs:
        pg_id_to_name[int(pg["id"])] = str(pg["name"])
        key = str(pg["name"] or "").strip().lower()
        if key and key not in pg_name_lower_to_name:
            pg_name_lower_to_name[key] = str(pg["name"])
    return pg_id_to_name, pg_name_lower_to_name


def find_owner_complaints(
    db: Database,
    owner_id: int,
    *,
    types: set[str] | None = None,
    limit: int = 0,
) -> tuple[list[dict[str, Any]], dict[int, str], dict[str, str]]:
    pg_id_to_name, pg_name_lower_to_name = get_owner_pg_lookup(db, owner_id)
    if not pg_id_to_name and not pg_name_lower_to_name:
        return [], pg_id_to_name, pg_name_lower_to_name

    or_clauses: list[dict[str, Any]] = []
    if pg_id_to_name:
        or_clauses.append({"pg_id": {"$in": list(pg_id_to_name.keys())}})
    if pg_name_lower_to_name:
        name_regexes = [
            re.compile(rf"^\s*{re.escape(name)}\s*$", re.IGNORECASE)
            for name in pg_name_lower_to_name.values()
        ]
        or_clauses.append({"pg_name": {"$in": name_regexes}})

    query: dict[str, Any] = {"$or": or_clauses}
    if types:
        query["type"] = {
            "$in": [re.compile(rf"^{re.escape(t)}$", re.IGNORECASE) for t in types]
        }

    cursor = db.complaints.find(query, {"_id": 0}).sort("id", DESCENDING)
    if limit > 0:
        cursor = cursor.limit(limit)
    return list(cursor), pg_id_to_name, pg_name_lower_to_name


def get_owner_complaint_notifications(owner_id: int) -> list[dict[str, Any]]:
    db = get_db()
    rows, pg_id_to_name, pg_name_lower_to_name = find_owner_complaints(
        db, owner_id, types={"complaint", "feedback"}, limit=50
    )

    notifications: list[dict[str, Any]] = []
    for item in rows:
        pg_id = item.get("pg_id")
        raw_pg_name = (item.get("pg_name") or "").strip()
        owner_pg_name = (
            pg_id_to_name.get(pg_id)
            or pg_name_lower_to_name.get(raw_pg_name.lower())
            or raw_pg_name
            or "Unknown PG"
        )
        item["owner_pg_name"] = owner_pg_name
        item["student_name_masked"] = mask_student_name(item.get("name", ""))
        notifications.append(item)

    return notifications


def get_student_updates_token(student_id: int) -> str:
    db = get_db()
    enrollment_ids = [
        int(e["id"])
        for e in db.enrollments.find({"student_id": student_id}, {"_id": 0, "id": 1})
    ]
    last_msg_id = 0
    if enrollment_ids:
        latest_msg = db.owner_messages.find_one(
            {"enrollment_id": {"$in": enrollment_ids}},
            {"_id": 0, "id": 1},
            sort=[("id", DESCENDING)],
        )
        if latest_msg:
            last_msg_id = int(latest_msg["id"])

    latest_req = db.enrollment_requests.find_one(
        {"student_id": student_id},
        {"_id": 0, "id": 1},
        sort=[("id", DESCENDING)],
    )
    last_request_id = int(latest_req["id"]) if latest_req else 0

    last_request_at = ""
    for req in db.enrollment_requests.find(
        {"student_id": student_id},
        {"_id": 0, "responded_at": 1, "requested_at": 1},
    ):
        ts = str(req.get("responded_at") or req.get("requested_at") or "")
        if ts > last_request_at:
            last_request_at = ts

    return f"{last_msg_id}|{last_request_id}|{last_request_at}"


def get_owner_updates_token(owner_id: int) -> str:
    db = get_db()
    complaints, pg_id_to_name, _ = find_owner_complaints(db, owner_id)
    last_complaint_id = int(complaints[0]["id"]) if complaints else 0
    last_complaint_at = ""
    for c in complaints:
        ts = str(c.get("updated_at") or c.get("created_at") or "")
        if ts > last_complaint_at:
            last_complaint_at = ts

    owner_pg_ids = list(pg_id_to_name.keys())
    last_request_id = 0
    last_request_at = ""
    pending_count = 0
    if owner_pg_ids:
        latest_req = db.enrollment_requests.find_one(
            {"pg_id": {"$in": owner_pg_ids}},
            {"_id": 0, "id": 1},
            sort=[("id", DESCENDING)],
        )
        if latest_req:
            last_request_id = int(latest_req["id"])

        for req in db.enrollment_requests.find(
            {"pg_id": {"$in": owner_pg_ids}},
            {"_id": 0, "responded_at": 1, "requested_at": 1},
        ):
            ts = str(req.get("responded_at") or req.get("requested_at") or "")
            if ts > last_request_at:
                last_request_at = ts

        pending_count = int(
            db.enrollment_requests.count_documents(
                {"pg_id": {"$in": owner_pg_ids}, "status": "Pending"}
            )
        )

    return f"{last_complaint_id}|{last_complaint_at}|{last_request_id}|{last_request_at}|{pending_count}"


def validate_pg_form(existing_images: list[str]) -> tuple[dict[str, Any] | None, str | None]:
    name = request.form.get("pgName", "").strip()
    area = request.form.get("pgArea", "").strip()
    rent_raw = request.form.get("pgRent", "").strip()
    city = request.form.get("pgCity", "").strip()
    gender = request.form.get("pgGender", "").strip()
    facilities = request.form.get("pgFacilities", "").strip()
    vacant_raw = request.form.get("pgVacantSeats", "").strip()
    warden_contact = request.form.get("pgWardenContact", "").strip()
    owner_contact = request.form.get("pgOwnerContact", "").strip()
    lat_raw = request.form.get("pgLat", "").strip()
    lng_raw = request.form.get("pgLng", "").strip()

    if not all([name, area, rent_raw, city, gender, vacant_raw, warden_contact, owner_contact]):
        return None, "Please fill all required PG fields."

    if gender not in {"Male", "Female"}:
        return None, "PG type must be Male or Female."

    rent = parse_int(rent_raw, min_value=1)
    vacant_seats = parse_int(vacant_raw, min_value=0)
    if rent is None:
        return None, "Monthly rent must be a positive number."
    if vacant_seats is None:
        return None, "Vacant seats must be zero or more."

    if not is_digits_10(warden_contact):
        return None, "Warden contact must be 10 digits."
    if not is_digits_10(owner_contact):
        return None, "Owner contact must be 10 digits."

    lat = parse_lat_lng(lat_raw, minimum=-90, maximum=90)
    lng = parse_lat_lng(lng_raw, minimum=-180, maximum=180)
    if lat_raw and lat is None:
        return None, "Latitude must be between -90 and 90."
    if lng_raw and lng is None:
        return None, "Longitude must be between -180 and 180."

    uploaded_files = request.files.getlist("pgImages")
    has_new_uploads = any(file and file.filename for file in uploaded_files)

    try:
        image_urls = save_uploaded_images(uploaded_files) if has_new_uploads else existing_images
    except ValueError as error:
        return None, str(error)

    image_urls = image_urls[:MAX_IMAGE_COUNT]

    return {
        "name": name,
        "area": area,
        "city": city,
        "rent": rent,
        "facilities": facilities,
        "gender": gender,
        "vacant_seats": vacant_seats,
        "warden_contact": warden_contact,
        "owner_contact": owner_contact,
        "lat": lat,
        "lng": lng,
        "image_urls": image_urls,
    }, None


def generate_api_token(user_id: int) -> str:
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    return serializer.dumps({"user_id": int(user_id)}, salt="mobile-api-auth-salt")


def verify_api_token(token: str, expiration: int = 60 * 60 * 24 * 30) -> int | None:
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    try:
        payload = serializer.loads(token, salt="mobile-api-auth-salt", max_age=expiration)
        uid = payload.get("user_id")
        return int(uid) if uid is not None else None
    except (SignatureExpired, BadSignature, TypeError, ValueError):
        return None


def serialize_api_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "role": user["role"],
        "name": user["name"],
        "email": user["email"],
        "contact": user.get("contact") or "",
        "gender": user.get("gender") or "",
        "extra": user.get("extra") or "",
    }


@app.before_request
def handle_api_preflight():
    if request.method == "OPTIONS" and request.path.startswith("/api/"):
        return ("", 204)
    return None


@app.after_request
def add_api_cors_headers(response):
    if request.path.startswith("/api/"):
        origin = request.headers.get("Origin")
        response.headers["Access-Control-Allow-Origin"] = origin if origin else "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response


@app.before_request
def load_user() -> None:
    user = current_user()
    if user is None and request.path.startswith("/api/"):
        auth_header = request.headers.get("Authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
            uid = verify_api_token(token)
            if uid is not None:
                user = clean_doc(get_db().users.find_one({"id": uid}, {"_id": 0}))
    g.user = user


@app.route("/")
@app.route("/index")
@app.route("/index.html")
def index():
    return render_template("index.html")


@app.route("/login")
@app.route("/login.html")
def login():
    if g.user:
        if g.user["role"] == "Admin":
            return redirect(url_for("admin_dashboard"))
        if g.user["role"] == "Owner":
            return redirect(url_for("owner_dashboard"))
        return redirect(url_for("profile"))
    return render_template("login.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if g.user and g.user.get("role") == "Admin":
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.users.find_one({"email": email, "role": "Admin"}, {"_id": 0})
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid admin email or password.", "error")
            return render_template("admin_login.html")

        session.clear()
        session["user_id"] = user["id"]
        flash("Welcome to the PG Buddy Admin Dashboard.", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("Admin logged out successfully.", "success")
    return redirect(url_for("admin_login"))


def create_user_document(
    db: Database,
    *,
    role: str,
    name: str,
    email: str,
    password: str,
    gender: str,
    extra: str,
    contact: str,
) -> dict[str, Any]:
    doc = {
        "id": get_next_sequence(db, "users"),
        "role": role,
        "name": name,
        "email": email,
        "password_hash": generate_password_hash(password),
        "gender": gender,
        "extra": extra,
        "contact": contact,
        "created_at": utc_now_str(),
        "student_notifications_seen_at": "",
    }
    db.users.insert_one(doc)
    return doc


@app.post("/auth/register")
def auth_register():
    role = request.form.get("role", "").strip().title()
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")
    gender = request.form.get("gender", "").strip()
    extra = request.form.get("extra", "").strip()
    contact = request.form.get("contact", "").strip()

    if role not in {"Student", "Owner"}:
        flash("Please select Student or PG Owner.", "error")
        return redirect(url_for("login", mode="signup"))

    if not all([name, email, password, confirm_password, gender, contact]):
        flash("Please fill all required registration fields.", "error")
        return redirect(url_for("login", mode="signup"))

    if "@" not in email:
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("login", mode="signup"))

    if len(password) < 6:
        flash("Password must be at least 6 characters.", "error")
        return redirect(url_for("login", mode="signup"))

    if password != confirm_password:
        flash("Passwords do not match.", "error")
        return redirect(url_for("login", mode="signup"))

    if not is_digits_10(contact):
        flash("Mobile number must be exactly 10 digits.", "error")
        return redirect(url_for("login", mode="signup"))

    if role == "Student" and not extra:
        flash("College name is required for students.", "error")
        return redirect(url_for("login", mode="signup"))

    if role == "Owner" and not extra:
        extra = "PG Owner"

    db = get_db()
    if db.users.find_one({"email": email}, {"_id": 1}):
        flash("Email is already registered. Please login instead.", "error")
        return redirect(url_for("login", mode="signup"))

    create_user_document(
        db,
        role=role,
        name=name,
        email=email,
        password=password,
        gender=gender,
        extra=extra,
        contact=contact,
    )

    flash(f"{role} account created successfully. Please login with your email and password.", "success")
    return redirect(url_for("login"))


@app.post("/auth/login")
def auth_login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        flash("Please enter both email and password.", "error")
        return redirect(url_for("login"))

    db = get_db()
    user = db.users.find_one({"email": email}, {"_id": 0})

    if user is None or not check_password_hash(user["password_hash"], password):
        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    if user.get("is_blocked"):
        flash("Your account has been blocked by the administrator.", "error")
        return redirect(url_for("login"))

    # Role is ALWAYS retrieved from the database, never from the frontend
    db_role = user.get("role", "Student")
    session.clear()
    session["user_id"] = user["id"]

    if db_role == "Admin":
        flash("Welcome to the PG Buddy Admin Dashboard.", "success")
        return redirect(url_for("admin_dashboard"))
    if db_role == "Owner":
        return redirect(url_for("owner_dashboard"))
    return redirect(url_for("profile"))


@app.route("/auth/google")
def auth_google():
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        flash("Google Sign-In is not configured yet. Please add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env.", "error")
        return redirect(url_for("login"))

    state = uuid.uuid4().hex
    session["google_oauth_state"] = state
    redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI", "").strip() or url_for("auth_google_callback", _external=True)

    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@app.route("/auth/google/callback")
def auth_google_callback():
    error = request.args.get("error")
    if error:
        flash("Google sign-in was cancelled or denied.", "error")
        return redirect(url_for("login"))

    state = request.args.get("state", "")
    expected_state = session.pop("google_oauth_state", "")
    if not state or not expected_state or state != expected_state:
        flash("Invalid Google sign-in session. Please try again.", "error")
        return redirect(url_for("login"))

    code = request.args.get("code", "")
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI", "").strip() or url_for("auth_google_callback", _external=True)

    if not code or not client_id or not client_secret:
        flash("Google sign-in could not be completed.", "error")
        return redirect(url_for("login"))

    try:
        token_data = urllib.parse.urlencode(
            {
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
        ).encode("utf-8")
        token_req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(token_req, timeout=15) as resp:
            token_json = json.loads(resp.read().decode("utf-8"))
        access_token = token_json.get("access_token")
        if not access_token:
            raise ValueError("Missing access token")

        info_req = urllib.request.Request(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        with urllib.request.urlopen(info_req, timeout=15) as resp:
            userinfo = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"[ERROR] Google OAuth error: {exc}")
        flash("Failed to verify your Google account. Please try again.", "error")
        return redirect(url_for("login"))

    email = str(userinfo.get("email") or "").strip().lower()
    email_verified = bool(userinfo.get("email_verified"))
    name = str(userinfo.get("name") or email.split("@")[0] or "Google User").strip()

    if not email or not email_verified:
        flash("Your Google account email must be verified to sign in.", "error")
        return redirect(url_for("login"))

    db = get_db()
    user = db.users.find_one({"email": email}, {"_id": 0})
    if user is None:
        user = create_user_document(
            db,
            role="Student",
            name=name,
            email=email,
            password=uuid.uuid4().hex + uuid.uuid4().hex,
            gender="Prefer not to say",
            extra="",
            contact="",
        )
        flash("Account created with Google! Please complete your profile details.", "success")

    if user.get("is_blocked"):
        flash("Your account has been blocked by the administrator.", "error")
        return redirect(url_for("login"))

    db_role = user.get("role", "Student")
    session.clear()
    session["user_id"] = user["id"]

    if db_role == "Admin":
        flash("Welcome to the PG Buddy Admin Dashboard.", "success")
        return redirect(url_for("admin_dashboard"))
    if db_role == "Owner":
        return redirect(url_for("owner_dashboard"))
    return redirect(url_for("profile"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        db = get_db()
        user = db.users.find_one({"email": email}, {"_id": 0, "id": 1})

        if user:
            token = generate_reset_token(email)
            reset_url = url_for("reset_password", token=token, _external=True)
            send_reset_email(email, reset_url)

        flash("If an account with that email exists, a password reset link has been sent.", "info")
        return redirect(url_for("login"))

    return render_template("forgot_password.html")


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    email, jti = verify_reset_token(token)
    if not email or not jti:
        flash("The password reset link is invalid, expired, or has already been used.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", new_password)
        if len(new_password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("reset_password.html", token=token)
        if new_password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("reset_password.html", token=token)

        db = get_db()
        db.users.update_one(
            {"email": email},
            {"$set": {"password_hash": generate_password_hash(new_password)}},
        )
        # Invalidate this reset token immediately so it cannot be reused
        db.password_reset_tokens.update_one(
            {"jti": jti},
            {"$set": {"used": True, "used_at": utc_now_str()}},
        )

        flash("Your password has been updated! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html", token=token)


@app.post("/api/auth/register")
def api_auth_register():
    data = request.get_json() or {}
    role = data.get("role", "").strip().title()
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    gender = data.get("gender", "").strip()
    extra = data.get("extra", "").strip()
    contact = data.get("contact", "").strip()

    if role not in {"Student", "Owner"}:
        return jsonify({"error": "Select a valid role."}), 400

    if not all([name, email, password, gender, contact]):
        return jsonify({"error": "Please fill all required registration fields."}), 400

    if "@" not in email:
        return jsonify({"error": "Please enter a valid email address."}), 400

    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    if not is_digits_10(contact):
        return jsonify({"error": "Contact number must be exactly 10 digits."}), 400

    if role == "Student" and not extra:
        return jsonify({"error": "College name is required for students."}), 400

    if role == "Owner" and not extra:
        extra = "PG Owner"

    db = get_db()
    if db.users.find_one({"email": email}, {"_id": 1}):
        return jsonify({"error": "Email is already registered. Please login instead."}), 400

    create_user_document(
        db,
        role=role,
        name=name,
        email=email,
        password=password,
        gender=gender,
        extra=extra,
        contact=contact,
    )

    return jsonify({"message": f"{role} account created successfully. Please login."})


@app.post("/api/auth/login")
def api_auth_login():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Please enter both email and password."}), 400

    db = get_db()
    user = db.users.find_one({"email": email}, {"_id": 0})

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    if user.get("is_blocked"):
        return jsonify({"error": "Your account has been blocked by the administrator."}), 403

    # Role is ALWAYS retrieved from the database
    db_role = user.get("role", "Student")
    session.clear()
    session["user_id"] = user["id"]

    if db_role == "Admin":
        redirect_url = url_for("admin_dashboard")
    elif db_role == "Owner":
        redirect_url = url_for("owner_dashboard")
    else:
        redirect_url = url_for("profile")

    return jsonify({
        "message": "Login successful.",
        "token": generate_api_token(user["id"]),
        "user": serialize_api_user(user),
        "redirect": redirect_url,
    })


@app.get("/api/auth/me")
def api_auth_me():
    if g.user:
        return jsonify({
            "user": serialize_api_user(g.user),
        })
    return jsonify({"user": None}), 401


@app.post("/api/auth/logout")
def api_auth_logout():
    session.clear()
    return jsonify({"message": "Logged out successfully."})


def parse_enrollment_datetime(enrolled_at_str: str | None) -> datetime | None:
    raw = str(enrolled_at_str or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:19] if " " in raw else raw[:10], fmt)
        except ValueError:
            continue
    return None


def add_months_plus_one_day(dt: datetime, months: int = 1) -> datetime:
    """Return dt + `months` calendar months + 1 day (e.g., Jan 1 -> Feb 2)."""
    month_index = (dt.month - 1) + months
    year = dt.year + month_index // 12
    month = (month_index % 12) + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return datetime(year, month, day, dt.hour, dt.minute, dt.second) + timedelta(days=1)


def get_next_rent_due_date(enrolled_at_str: str | None, now: datetime | None = None) -> str:
    enrolled_dt = parse_enrollment_datetime(enrolled_at_str)
    if enrolled_dt is None:
        return ""
    ref_date = (now or datetime.now()).date()
    cycle = 1
    while cycle <= 120:
        due_dt = add_months_plus_one_day(enrolled_dt, cycle)
        if due_dt.date() >= ref_date:
            return due_dt.strftime("%Y-%m-%d")
        cycle += 1
    return add_months_plus_one_day(enrolled_dt, 1).strftime("%Y-%m-%d")


def process_due_rent_reminders(db: Database, now: datetime | None = None) -> int:
    """Send monthly rent reminders (1 month + 1 day after enrollment) to both student and owner."""
    current = now or datetime.now()
    today = current.date()
    timestamp = current.strftime("%Y-%m-%d %H:%M:%S")
    sent_count = 0

    active_enrollments = list(db.enrollments.find({"active": 1}, {"_id": 0}))
    for enr in active_enrollments:
        enrolled_dt = parse_enrollment_datetime(enr.get("enrolled_at"))
        if enrolled_dt is None:
            continue
        enrollment_id = int(enr.get("id", 0))
        pg_id = int(enr.get("pg_id", 0))
        student_id = enr.get("student_id")
        if not enrollment_id or not pg_id or student_id is None:
            continue
        student_id = int(student_id)

        pg = db.pgs.find_one({"id": pg_id}, {"_id": 0, "id": 1, "name": 1, "rent": 1, "owner_id": 1})
        if pg is None:
            continue
        owner_id = int(pg["owner_id"]) if pg.get("owner_id") is not None else None
        pg_name = str(pg.get("name") or "PG")
        rent_amount = int(pg.get("rent") or 0)
        student_name = str(enr.get("student_name") or "Student")

        cycle = 1
        while cycle <= 120:
            due_dt = add_months_plus_one_day(enrolled_dt, cycle)
            if due_dt.date() > today:
                break
            existing = db.rent_reminders.find_one(
                {"enrollment_id": enrollment_id, "cycle_number": cycle}, {"_id": 0, "id": 1}
            )
            if existing is None:
                due_label = due_dt.strftime("%Y-%m-%d")
                student_msg = (
                    f"Rent Reminder: Your monthly rent of ₹{rent_amount} for {pg_name} "
                    f"is due (cycle #{cycle}, reminder date {due_label}). Please pay your PG owner on time."
                )
                owner_msg = (
                    f"Rent Reminder: Monthly rent of ₹{rent_amount} from {student_name} for {pg_name} "
                    f"is due (cycle #{cycle}, reminder date {due_label}). Update payment status in PG Rents."
                )
                db.direct_messages.insert_one(
                    {
                        "id": get_next_sequence(db, "direct_messages"),
                        "sender_id": owner_id,
                        "sender_role": "System",
                        "receiver_id": student_id,
                        "receiver_role": "Student",
                        "subject": f"Rent Reminder — {pg_name}",
                        "message": student_msg,
                        "is_read": False,
                        "created_at": timestamp,
                    }
                )
                db.owner_messages.insert_one(
                    {
                        "id": get_next_sequence(db, "owner_messages"),
                        "enrollment_id": enrollment_id,
                        "pg_id": pg_id,
                        "student_id": student_id,
                        "owner_id": owner_id,
                        "message": student_msg,
                        "created_at": timestamp,
                    }
                )
                if owner_id is not None:
                    db.direct_messages.insert_one(
                        {
                            "id": get_next_sequence(db, "direct_messages"),
                            "sender_id": student_id,
                            "sender_role": "System",
                            "receiver_id": owner_id,
                            "receiver_role": "Owner",
                            "subject": f"Rent Reminder — {student_name} ({pg_name})",
                            "message": owner_msg,
                            "is_read": False,
                            "created_at": timestamp,
                        }
                    )
                db.rent_reminders.insert_one(
                    {
                        "id": get_next_sequence(db, "rent_reminders"),
                        "enrollment_id": enrollment_id,
                        "pg_id": pg_id,
                        "student_id": student_id,
                        "owner_id": owner_id,
                        "cycle_number": cycle,
                        "due_date": due_label,
                        "rent_amount": rent_amount,
                        "sent_at": timestamp,
                    }
                )
                sent_count += 1
            cycle += 1
    return sent_count


@app.route("/api/rent-reminders/check", methods=["GET", "POST"])
@login_required
def api_check_rent_reminders():
    db = get_db()
    sent = process_due_rent_reminders(db)
    return jsonify({"reminders_sent": sent})


@app.route("/profile")
@app.route("/profile.html")
def legacy_profile_redirect():
    return redirect(url_for("profile"), code=302)


@app.route("/student/enrolled", defaults={"active_tab": "enrolled"})
@app.route("/student/messages", defaults={"active_tab": "messages"})
@app.route("/student/settings", defaults={"active_tab": "settings"})
@app.route("/student/profile", defaults={"active_tab": "profile"})
@app.route("/student/dashboard", defaults={"active_tab": "overview"})
@login_required
def profile(active_tab: str = "overview"):
    if g.user["role"] == "Admin":
        return redirect(url_for("admin_dashboard"))
    if g.user["role"] == "Owner":
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    process_due_rent_reminders(db)
    student_id = int(g.user["id"])
    enrollment = get_active_enrollment_for_student(student_id)
    enrollment_dict: dict[str, Any] | None = None
    owner_messages: list[dict[str, Any]] = []
    latest_request: dict[str, Any] | None = None
    student_notifications: list[dict[str, str]] = []
    student_notifications_seen_at = str(g.user.get("student_notifications_seen_at") or "").strip()

    if enrollment is not None:
        enrollment_dict = dict(enrollment)
        enrollment_dict["pg_image_urls"] = parse_image_urls(enrollment_dict.get("pg_image_urls"))
        enrollment_dict["next_rent_due_date"] = get_next_rent_due_date(enrollment_dict.get("enrolled_at"))
        owner_messages = list(
            db.owner_messages.find(
                {"enrollment_id": enrollment["id"]},
                {"_id": 0, "id": 1, "text": 1, "sent_at": 1},
            ).sort("id", DESCENDING)
        )
        for msg in owner_messages:
            student_notifications.append(
                {
                    "text": str(msg.get("text", "")).strip() or "New message from PG owner.",
                    "time": str(msg.get("sent_at", "")).strip(),
                    "kind": "message",
                }
            )
    else:
        request_row = clean_doc(
            db.enrollment_requests.find_one(
                {"student_id": student_id},
                {"_id": 0},
                sort=[("id", DESCENDING)],
            )
        )
        if request_row is not None:
            pg_doc = db.pgs.find_one({"id": request_row["pg_id"]}, {"_id": 0, "name": 1})
            request_row["pg_name"] = (pg_doc or {}).get("name", "the PG")
            latest_request = request_row
            status = (latest_request.get("status") or "").strip()
            if status in {"Approved", "Rejected"}:
                note = ""
                if status == "Rejected" and latest_request.get("owner_note"):
                    note = f" Reason: {latest_request['owner_note']}"
                student_notifications.append(
                    {
                        "text": f"Your enrollment request for {latest_request.get('pg_name', 'the PG')} was {status.lower()}.{note}",
                        "time": str(latest_request.get("responded_at") or latest_request.get("requested_at") or "").strip(),
                        "kind": "request",
                    }
                )

    direct_messages = get_user_direct_messages(db, student_id)
    unread_admin_dms = sum(
        1 for m in direct_messages if int(m.get("receiver_id", -1)) == student_id and not m.get("is_read")
    )
    student_complaints = list(
        db.complaints.find({"user_id": student_id}, {"_id": 0}).sort("id", DESCENDING).limit(5)
    )
    student_complaints_count = int(db.complaints.count_documents({"user_id": student_id}))
    recommended_pgs = search_pgs("", return_all_if_empty=True)[:6]

    recent_activity: list[dict[str, str]] = []
    if enrollment_dict:
        recent_activity.append({
            "icon": "✅",
            "text": f"Enrolled in {enrollment_dict['pg_name']}",
            "time": str(enrollment_dict.get("enrolled_at") or ""),
        })
    elif latest_request:
        recent_activity.append({
            "icon": "⏳",
            "text": f"Enrollment request ({latest_request.get('status')}) for {latest_request.get('pg_name')}",
            "time": str(latest_request.get("requested_at") or ""),
        })
    for msg in owner_messages[:2]:
        recent_activity.append({
            "icon": "💬",
            "text": "Received a message from PG owner",
            "time": str(msg.get("sent_at") or ""),
        })
    for comp in student_complaints[:2]:
        recent_activity.append({
            "icon": "📝",
            "text": f"Submitted {comp.get('type', 'Complaint')} ({comp.get('status', 'Pending')})",
            "time": str(comp.get("created_at") or ""),
        })

    student_notification_count = sum(
        1
        for item in student_notifications
        if not student_notifications_seen_at or str(item.get("time") or "") > student_notifications_seen_at
    )
    unread_messages_count = unread_admin_dms + len(owner_messages)

    current_rent_month = datetime.now().strftime("%Y-%m")
    current_rent_status = "Pending"
    student_bills: list[dict[str, Any]] = []
    if enrollment_dict is not None:
        pay_doc = db.rent_payments.find_one(
            {"enrollment_id": int(enrollment_dict["id"]), "month": current_rent_month},
            {"_id": 0, "status": 1, "paid_at": 1, "payment_method": 1, "receipt_image": 1},
        )
        if pay_doc:
            current_rent_status = str(pay_doc.get("status") or "Pending")
            enrollment_dict["rent_paid_at"] = str(pay_doc.get("paid_at") or "")
            enrollment_dict["rent_payment_method"] = str(pay_doc.get("payment_method") or "")
            enrollment_dict["rent_receipt_image"] = str(pay_doc.get("receipt_image") or "")
        student_bills = list(
            db.student_bills.find(
                {"student_id": student_id, "pg_id": int(enrollment_dict["pg_id"])},
                {"_id": 0},
            ).sort("id", DESCENDING)
        )

    return render_template(
        "student_dashboard.html",
        user=g.user,
        enrollment=enrollment_dict,
        owner_messages=owner_messages,
        latest_request=latest_request,
        recommended_pgs=recommended_pgs,
        student_complaints_count=student_complaints_count,
        unread_messages_count=unread_messages_count,
        student_notifications=student_notifications,
        student_notification_count=student_notification_count + unread_admin_dms,
        recent_activity=recent_activity[:5],
        avg_rating=None,
        student_updates_token=get_student_updates_token(student_id),
        direct_messages=direct_messages,
        active_tab=active_tab,
        current_rent_month=current_rent_month,
        current_rent_status=current_rent_status,
        student_bills=student_bills,
    )


@app.post("/student/rent/pay")
@login_required
@role_required("Student")
def student_pay_rent():
    student_id = int(g.user["id"])
    payment_method = request.form.get("payment_method", "UPI").strip() or "UPI"
    payment_ref = request.form.get("payment_ref", "").strip()
    rent_month = request.form.get("month", "").strip()
    if not re.match(r"^\d{4}-\d{2}$", rent_month):
        rent_month = datetime.now().strftime("%Y-%m")

    db = get_db()
    enrollment = get_active_enrollment_for_student(student_id)
    if enrollment is None:
        flash("You are not currently enrolled in any PG.", "error")
        return redirect("/student/enrolled")

    pg = db.pgs.find_one({"id": int(enrollment["pg_id"])}, {"_id": 0, "id": 1, "name": 1, "rent": 1, "owner_id": 1})
    if pg is None:
        flash("PG not found.", "error")
        return redirect("/student/enrolled")

    owner_id = int(pg["owner_id"]) if pg.get("owner_id") is not None else None
    amount = int(pg.get("rent") or 0)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    receipt_upload = request.files.get("receipt_image")
    receipt_image = ""
    if receipt_upload and receipt_upload.filename:
        try:
            receipt_image = save_uploaded_image(
                receipt_upload,
                max_size_bytes=MAX_COLLEGE_ID_IMAGE_SIZE_BYTES,
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect("/student/enrolled")

    existing = db.rent_payments.find_one(
        {"enrollment_id": int(enrollment["id"]), "month": rent_month}, {"_id": 0, "id": 1}
    )
    if existing:
        update_fields = {
            "status": "Paid",
            "amount": amount,
            "payment_method": payment_method,
            "payment_ref": payment_ref,
            "paid_by": "Student",
            "paid_at": now_str,
            "updated_at": now_str,
        }
        if receipt_image:
            update_fields["receipt_image"] = receipt_image
        db.rent_payments.update_one({"id": int(existing["id"])}, {"$set": update_fields})
    else:
        db.rent_payments.insert_one(
            {
                "id": get_next_sequence(db, "rent_payments"),
                "enrollment_id": int(enrollment["id"]),
                "pg_id": int(pg["id"]),
                "owner_id": owner_id,
                "student_id": student_id,
                "student_name": str(g.user.get("name") or "Student"),
                "month": rent_month,
                "amount": amount,
                "status": "Paid",
                "payment_method": payment_method,
                "payment_ref": payment_ref,
                "receipt_image": receipt_image,
                "paid_by": "Student",
                "paid_at": now_str,
                "updated_at": now_str,
            }
        )

    if owner_id is not None:
        ref_note = f" (Ref: {payment_ref})" if payment_ref else ""
        receipt_note = " Payment receipt screenshot attached in PG Rents." if receipt_image else ""
        db.direct_messages.insert_one(
            {
                "id": get_next_sequence(db, "direct_messages"),
                "sender_id": student_id,
                "sender_role": "Student",
                "receiver_id": owner_id,
                "receiver_role": "Owner",
                "subject": f"Rent Paid — {pg['name']} ({rent_month})",
                "message": (
                    f"{g.user.get('name', 'Student')} marked rent of ₹{amount} for {pg['name']} "
                    f"({rent_month}) as PAID via {payment_method}{ref_note}.{receipt_note}"
                ),
                "is_read": False,
                "created_at": now_str,
            }
        )
    flash(f"Rent payment of ₹{amount} for {rent_month} recorded and owner notified!", "success")
    return redirect("/student/enrolled")


@app.post("/student/bills/<int:bill_id>/pay")
@login_required
@role_required("Student")
def student_pay_bill(bill_id: int):
    student_id = int(g.user["id"])
    payment_method = request.form.get("payment_method", "UPI").strip() or "UPI"
    payment_ref = request.form.get("payment_ref", "").strip()
    db = get_db()
    bill = db.student_bills.find_one({"id": bill_id, "student_id": student_id}, {"_id": 0})
    if bill is None:
        flash("Bill not found.", "error")
        return redirect("/student/enrolled")

    receipt_upload = request.files.get("receipt_image")
    receipt_image = ""
    if receipt_upload and receipt_upload.filename:
        try:
            receipt_image = save_uploaded_image(
                receipt_upload,
                max_size_bytes=MAX_COLLEGE_ID_IMAGE_SIZE_BYTES,
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect("/student/enrolled")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    update_fields: dict[str, Any] = {
        "status": "Paid",
        "payment_method": payment_method,
        "payment_ref": payment_ref,
        "paid_at": now_str,
    }
    if receipt_image:
        update_fields["receipt_image"] = receipt_image
    db.student_bills.update_one({"id": bill_id, "student_id": student_id}, {"$set": update_fields})

    if bill.get("owner_id") is not None:
        ref_note = f" (Ref: {payment_ref})" if payment_ref else ""
        receipt_note = " Payment receipt screenshot attached in PG Rents." if receipt_image else ""
        db.direct_messages.insert_one(
            {
                "id": get_next_sequence(db, "direct_messages"),
                "sender_id": student_id,
                "sender_role": "Student",
                "receiver_id": int(bill["owner_id"]),
                "receiver_role": "Owner",
                "subject": f"Bill Paid — {bill.get('title', 'Bill')}",
                "message": (
                    f"{g.user.get('name', 'Student')} paid bill '{bill.get('title', 'Bill')}' "
                    f"({bill.get('category', 'Expense')}) of ₹{bill.get('amount', 0)} via "
                    f"{payment_method}{ref_note}.{receipt_note}"
                ),
                "is_read": False,
                "created_at": now_str,
            }
        )
    flash(f"Marked '{bill.get('title', 'Bill')}' as Paid and notified the owner!", "success")
    return redirect("/student/enrolled")


@app.post("/student/message-owner")
@login_required
@role_required("Student")
def student_message_owner():
    student_id = int(g.user["id"])
    message_text = request.form.get("message", "").strip()
    if not message_text:
        flash("Please enter a message.", "error")
        return redirect("/student/enrolled")

    db = get_db()
    enrollment = get_active_enrollment_for_student(student_id)
    if enrollment is None:
        flash("You are not currently enrolled in any PG.", "error")
        return redirect("/student/enrolled")

    pg = db.pgs.find_one({"id": int(enrollment["pg_id"])}, {"_id": 0, "id": 1, "name": 1, "owner_id": 1})
    if pg is None or pg.get("owner_id") is None:
        flash("PG owner not found.", "error")
        return redirect("/student/enrolled")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.direct_messages.insert_one(
        {
            "id": get_next_sequence(db, "direct_messages"),
            "sender_id": student_id,
            "sender_role": "Student",
            "receiver_id": int(pg["owner_id"]),
            "receiver_role": "Owner",
            "subject": f"Message from {g.user.get('name', 'Student')} ({pg['name']})",
            "message": message_text,
            "is_read": False,
            "created_at": now_str,
        }
    )
    flash("Message sent to your PG owner!", "success")
    return redirect("/student/messages")


@app.get("/api/student/updates-token")
@login_required
@role_required("Student")
def student_updates_token():
    return jsonify({"token": get_student_updates_token(g.user["id"])})


@app.post("/api/student/notifications/seen")
@login_required
@role_required("Student")
def mark_student_notifications_seen():
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db = get_db()
    db.users.update_one(
        {"id": g.user["id"], "role": "Student"},
        {"$set": {"student_notifications_seen_at": now}},
    )
    return jsonify({"ok": True, "seen_at": now})


ALLOWED_PRESET_AVATARS = {
    "avatar:🎓", "avatar:👨‍💻", "avatar:👩‍💻", "avatar:🧑‍🎓",
    "avatar:🏠", "avatar:🌟", "avatar:😎", "avatar:🦁",
}


def resolve_profile_avatar_update() -> tuple[str | None, str | None]:
    """Return (new_avatar_value_or_None_if_unchanged, error_message)."""
    if request.form.get("remove_avatar") == "1":
        return "", None

    upload = request.files.get("profile_pic")
    if upload and upload.filename:
        try:
            return save_uploaded_image(upload, max_size_bytes=MAX_COLLEGE_ID_IMAGE_SIZE_BYTES), None
        except ValueError as error:
            return None, str(error)

    preset = request.form.get("preset_avatar", "").strip()
    if preset in ALLOWED_PRESET_AVATARS:
        return preset, None

    return None, None


@app.post("/student/profile/update")
@login_required
@role_required("Student")
def update_student_profile():
    profile_data, error = validate_student_profile_form()  # type: ignore
    if error:
        flash(error, "error")
        return redirect(url_for("profile", edit="1"))
    if profile_data is None:
        flash("Unable to update profile. Please try again.", "error")
        return redirect(url_for("profile", edit="1"))

    new_avatar, avatar_err = resolve_profile_avatar_update()
    if avatar_err:
        flash(avatar_err, "error")
        return redirect(url_for("profile", edit="1"))

    update_fields = {
        "name": profile_data["name"],
        "contact": profile_data["contact"],
        "gender": profile_data["gender"],
        "extra": profile_data["extra"],
    }
    if new_avatar is not None:
        update_fields["avatar"] = new_avatar

    db = get_db()
    db.users.update_one({"id": g.user["id"], "role": "Student"}, {"$set": update_fields})
    flash("Profile updated successfully.", "success")
    return redirect(url_for("profile", saved="1"))


@app.post("/enrollment/<int:enrollment_id>/exit")
@login_required
@role_required("Student")
def exit_enrollment(enrollment_id: int):
    db = get_db()
    enrollment = db.enrollments.find_one(
        {"id": enrollment_id, "student_id": g.user["id"], "active": 1},
        {"_id": 0},
    )

    if enrollment is None:
        flash("Enrollment not found.", "error")
        return redirect(url_for("profile"))

    pg_row = db.pgs.find_one({"id": enrollment["pg_id"]}, {"_id": 0, "id": 1, "name": 1, "owner_id": 1})

    db.enrollments.update_one({"id": enrollment_id}, {"$set": {"active": 0}})
    db.pgs.update_one(
        {"id": enrollment["pg_id"]},
        {"$inc": {"vacant_seats": 1}, "$set": {"updated_at": utc_now_str()}},
    )

    if pg_row is not None and pg_row.get("owner_id") is not None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.complaints.insert_one(
            {
                "id": get_next_sequence(db, "complaints"),
                "user_id": g.user["id"],
                "pg_id": pg_row["id"],
                "name": g.user.get("name") or "Student",
                "email": g.user.get("email") or "",
                "pg_name": pg_row["name"],
                "type": "Feedback",
                "message": f"Student {g.user.get('name') or 'user'} exited the PG and vacated the seat.",
                "status": "Pending",
                "owner_note": "",
                "created_at": now,
                "updated_at": now,
            }
        )

    flash("You have exited the PG enrollment.", "success")
    return redirect(url_for("profile"))


@app.post("/student/account/delete")
@login_required
@role_required("Student")
def delete_student_account():
    db = get_db()
    user_id = g.user["id"]

    active_enrollments = list(
        db.enrollments.find({"student_id": user_id, "active": 1}, {"_id": 0, "id": 1, "pg_id": 1})
    )
    for enrollment in active_enrollments:
        db.enrollments.update_one({"id": enrollment["id"]}, {"$set": {"active": 0}})
        db.pgs.update_one(
            {"id": enrollment["pg_id"]},
            {"$inc": {"vacant_seats": 1}, "$set": {"updated_at": utc_now_str()}},
        )

    enrollment_ids = [
        int(e["id"])
        for e in db.enrollments.find({"student_id": user_id}, {"_id": 0, "id": 1})
    ]
    if enrollment_ids:
        db.owner_messages.delete_many({"enrollment_id": {"$in": enrollment_ids}})

    upload_paths: set[str] = set()
    for row in db.enrollments.find({"student_id": user_id}, {"_id": 0, "college_id_image": 1}):
        img = str(row.get("college_id_image") or "").strip()
        if img:
            upload_paths.add(img)
    for row in db.enrollment_requests.find({"student_id": user_id}, {"_id": 0, "college_id_image": 1}):
        img = str(row.get("college_id_image") or "").strip()
        if img:
            upload_paths.add(img)

    db.enrollments.delete_many({"student_id": user_id})
    db.enrollment_requests.delete_many({"student_id": user_id})
    db.complaints.delete_many({"user_id": user_id})
    db.users.delete_one({"id": user_id, "role": "Student"})

    for image_path in upload_paths:
        remove_uploaded_file(image_path)

    session.clear()
    flash("Your account has been deleted successfully.", "success")
    return redirect(url_for("index"))


@app.post("/owner/account/delete")
@login_required
@role_required("Owner")
def delete_owner_account():
    db = get_db()
    user_id = g.user["id"]

    owner_pgs = list(db.pgs.find({"owner_id": user_id}, {"_id": 0, "id": 1, "image_urls": 1}))
    owner_pg_ids = [int(pg["id"]) for pg in owner_pgs]

    if owner_pg_ids:
        active_count = db.enrollments.count_documents(
            {"pg_id": {"$in": owner_pg_ids}, "active": 1}
        )
        if active_count > 0:
            flash(
                "Cannot delete account while students are enrolled in your PGs. "
                "Please remove all students first by going to their enrollments.",
                "error",
            )
            return redirect(url_for("owner_dashboard"))

        enrollment_ids = [
            int(e["id"])
            for e in db.enrollments.find({"pg_id": {"$in": owner_pg_ids}}, {"_id": 0, "id": 1})
        ]
        if enrollment_ids:
            db.owner_messages.delete_many({"enrollment_id": {"$in": enrollment_ids}})

        upload_paths: set[str] = set()
        for pg in owner_pgs:
            for image_path in parse_image_urls(pg.get("image_urls")):
                upload_paths.add(image_path)
        for row in db.enrollment_requests.find(
            {"pg_id": {"$in": owner_pg_ids}}, {"_id": 0, "college_id_image": 1}
        ):
            img = str(row.get("college_id_image") or "").strip()
            if img:
                upload_paths.add(img)

        db.enrollments.delete_many({"pg_id": {"$in": owner_pg_ids}})
        db.enrollment_requests.delete_many({"pg_id": {"$in": owner_pg_ids}})
        db.complaints.delete_many({"pg_id": {"$in": owner_pg_ids}})
        db.pgs.delete_many({"owner_id": user_id})

        for image_path in upload_paths:
            remove_uploaded_file(image_path)

    db.users.delete_one({"id": user_id, "role": "Owner"})

    session.clear()
    flash("Your account and all associated PGs have been deleted successfully.", "success")
    return redirect(url_for("index"))


def search_pgs(query: str, *, return_all_if_empty: bool = False) -> list[dict[str, Any]]:
    if not query and not return_all_if_empty:
        return []

    db = get_db()
    mongo_query: dict[str, Any] = {
        "$and": [
            {
                "$or": [
                    {"approval_status": {"$exists": False}},
                    {"approval_status": "Approved"},
                    {"approval_status": ""},
                ]
            }
        ]
    }
    if query:
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        mongo_query["$and"].append({"$or": [{"area": pattern}, {"city": pattern}, {"name": pattern}]})

    if g.user and g.user["role"] == "Student":
        student_gender = (g.user.get("gender") or "").strip().lower()
        if student_gender in {"male", "female"}:
            mongo_query["$and"].append({"gender": re.compile(rf"^{re.escape(student_gender)}$", re.IGNORECASE)})

    rows = list(
        db.pgs.find(mongo_query, {"_id": 0}).sort(
            [("updated_at", DESCENDING), ("id", DESCENDING)]
        )
    )

    owner_ids = {int(row["owner_id"]) for row in rows if row.get("owner_id") is not None}
    owners_by_id: dict[int, dict[str, Any]] = {}
    if owner_ids:
        for owner in db.users.find(
            {"id": {"$in": list(owner_ids)}}, {"_id": 0, "id": 1, "name": 1, "email": 1}
        ):
            owners_by_id[int(owner["id"])] = owner

    result: list[dict[str, Any]] = []
    for row in rows:
        owner = owners_by_id.get(row.get("owner_id")) if row.get("owner_id") is not None else None
        row["owner_name"] = (owner or {}).get("name", "")
        row["owner_email"] = (owner or {}).get("email", "")
        result.append(pg_row_to_dict(row))
    return result


@app.get("/api/health")
def api_health():
    db = get_db()
    db.command("ping")
    return jsonify({
        "status": "ok",
        "database": db.name,
        "pg_count": int(db.pgs.count_documents({})),
    })


@app.route("/home")
@app.route("/home.html")
def home():
    query = request.args.get("q", "").strip().lower()
    pgs = search_pgs(query)
    return render_template(
        "home.html",
        query=query,
        pgs=pgs,
    )


@app.route("/api/pgs")
def api_pgs():
    query = request.args.get("q", "").strip().lower()
    pgs = search_pgs(query, return_all_if_empty=True)
    return jsonify({"pgs": pgs, "query": query})


@app.get("/api/pgs/<int:pg_id>")
def api_pg_detail(pg_id: int):
    db = get_db()
    pg_row = clean_doc(db.pgs.find_one({"id": pg_id}, {"_id": 0}))
    if pg_row is None:
        return jsonify({"error": "PG not found."}), 404
    owner = None
    if pg_row.get("owner_id") is not None:
        owner = db.users.find_one({"id": pg_row["owner_id"]}, {"_id": 0, "name": 1, "email": 1})
    pg_row["owner_name"] = (owner or {}).get("name", "")
    pg_row["owner_email"] = (owner or {}).get("email", "")
    return jsonify({"pg": pg_row_to_dict(pg_row)})


@app.get("/api/enrollments/mine")
def api_my_enrollments():
    if g.user is None:
        return jsonify({"error": "Please login first."}), 401
    db = get_db()
    rows = list(
        db.enrollment_requests.find({"student_id": g.user["id"]}, {"_id": 0}).sort("id", DESCENDING)
    )
    pg_ids = {int(r["pg_id"]) for r in rows if r.get("pg_id") is not None}
    pg_names = {}
    if pg_ids:
        for pg in db.pgs.find({"id": {"$in": list(pg_ids)}}, {"_id": 0, "id": 1, "name": 1}):
            pg_names[int(pg["id"])] = pg["name"]
    for row in rows:
        row["pg_name"] = pg_names.get(int(row["pg_id"]), "PG")
    return jsonify({"requests": rows})


@app.post("/api/enrollments/request")
def api_create_enrollment_request():
    if g.user is None:
        return jsonify({"error": "Please login first."}), 401
    if g.user["role"] != "Student":
        return jsonify({"error": "Only students can enroll in PGs."}), 403

    data = request.get_json() or {}
    pg_id = parse_int(str(data.get("pg_id", "")), min_value=1)
    student_name = str(data.get("studentName") or g.user.get("name") or "").strip()
    contact = str(data.get("contact") or g.user.get("contact") or "").strip()
    email = str(data.get("email") or g.user.get("email") or "").strip().lower()
    college = str(data.get("college") or g.user.get("extra") or "").strip()
    college_id = str(data.get("collegeId") or "").strip()
    address = str(data.get("address") or "").strip()
    parents_name = str(data.get("parentsName") or "").strip()
    parents_contact = str(data.get("parentsContact") or "").strip()

    if not pg_id or not all([student_name, contact, email, college, college_id, address, parents_name, parents_contact]):
        return jsonify({"error": "Please fill all enrollment fields."}), 400
    if not is_digits_10(contact) or not is_digits_10(parents_contact):
        return jsonify({"error": "Contact numbers must be exactly 10 digits."}), 400

    db = get_db()
    pg = db.pgs.find_one({"id": pg_id}, {"_id": 0, "id": 1, "name": 1})
    if pg is None:
        return jsonify({"error": "PG not found."}), 404

    current = get_active_enrollment_for_student(g.user["id"])
    if current is not None:
        return jsonify({"error": "You are already enrolled in a PG. Please exit current PG first."}), 400

    existing = db.enrollment_requests.find_one(
        {"pg_id": pg_id, "student_id": g.user["id"], "status": "Pending"},
        {"_id": 0, "id": 1},
    )
    if existing:
        return jsonify({"error": "You already have a pending enrollment request for this PG."}), 400

    req_doc = {
        "id": get_next_sequence(db, "enrollment_requests"),
        "pg_id": pg_id,
        "student_id": g.user["id"],
        "student_name": student_name,
        "contact": contact,
        "email": email,
        "college": college,
        "college_id": college_id,
        "college_id_image": "",
        "address": address,
        "parents_name": parents_name,
        "parents_contact": parents_contact,
        "status": "Pending",
        "requested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "responded_at": None,
        "owner_note": "",
    }
    db.enrollment_requests.insert_one(req_doc)
    return jsonify({
        "message": f"Enrollment request submitted for {pg['name']}.",
        "request": {**clean_doc(req_doc), "pg_name": pg["name"]},
    })


@app.get("/api/complaints")
def api_list_complaints():
    db = get_db()
    query: dict[str, Any] = {}
    if g.user and g.user["role"] == "Student":
        query["user_id"] = g.user["id"]
    rows = list(
        db.complaints.find(query, {"_id": 0, "email": 0}).sort("id", DESCENDING).limit(20)
    )
    return jsonify({"complaints": rows})


@app.post("/api/complaints")
def api_create_complaint():
    data = request.get_json() or {}
    name = str(data.get("name") or (g.user.get("name") if g.user else "") or "").strip()
    email = str(data.get("email") or (g.user.get("email") if g.user else "") or "").strip().lower()
    pg_name = str(data.get("pg") or "").strip()
    pg_id = parse_int(str(data.get("pg_id") or ""), min_value=1)
    complaint_type = str(data.get("type") or "Complaint").strip()
    message = str(data.get("message") or "").strip()

    if complaint_type not in {"Complaint", "Feedback"}:
        complaint_type = "Complaint"
    if not name or not email or not message:
        return jsonify({"error": "Name, email, and message are required."}), 400
    if complaint_type == "Complaint" and not pg_name:
        return jsonify({"error": "Please include PG name for this complaint."}), 400

    db = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    doc = {
        "id": get_next_sequence(db, "complaints"),
        "user_id": g.user["id"] if g.user else None,
        "pg_id": pg_id,
        "name": name,
        "email": email,
        "pg_name": pg_name,
        "type": complaint_type,
        "message": message,
        "status": "Pending",
        "owner_note": "",
        "created_at": now,
        "updated_at": now,
    }
    db.complaints.insert_one(doc)
    return jsonify({
        "message": "Your complaint/feedback has been submitted.",
        "complaint": {k: v for k, v in clean_doc(doc).items() if k != "email"},
    })

@app.route("/pg/<int:pg_id>", methods=["GET", "POST"])
@login_required
def pg_details(pg_id: int):
    db = get_db()
    pg_row = clean_doc(db.pgs.find_one({"id": pg_id}, {"_id": 0}))

    if pg_row is None:
        abort(404)

    owner = None
    if pg_row.get("owner_id") is not None:
        owner = db.users.find_one({"id": pg_row["owner_id"]}, {"_id": 0, "name": 1, "email": 1})
    pg_row["owner_name"] = (owner or {}).get("name", "")
    pg_row["owner_email"] = (owner or {}).get("email", "")
    pg = pg_row_to_dict(pg_row)

    if request.method == "POST":
        if g.user["role"] != "Student":
            flash("Only students can enroll in PGs.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        student_name = request.form.get("studentName", "").strip()
        contact = request.form.get("contact", "").strip()
        email = request.form.get("email", "").strip().lower()
        college = request.form.get("college", "").strip()
        college_id = request.form.get("collegeId", "").strip()
        address = request.form.get("address", "").strip()
        parents_name = request.form.get("parentsName", "").strip()
        parents_contact = request.form.get("parentsContact", "").strip()
        college_id_image_upload = request.files.get("collegeIdImage")

        if not all([student_name, contact, email, college, college_id, address, parents_name, parents_contact]):
            flash("Please fill all enrollment fields, including college ID.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        if not college_id_image_upload or not college_id_image_upload.filename:
            flash("Please upload your college ID image for security verification.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        if not is_digits_10(contact) or not is_digits_10(parents_contact):
            flash("Contact numbers must be 10 digits.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        current = get_active_enrollment_for_student(g.user["id"])
        if current is not None and current["pg_id"] == pg_id:
            flash("You are already enrolled in this PG.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        if current is not None and current["pg_id"] != pg_id:
            flash("You are already enrolled in another PG. Please exit current PG first.", "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        existing_request = db.enrollment_requests.find_one(
            {"pg_id": pg_id, "student_id": g.user["id"], "status": "Pending"},
            {"_id": 0, "id": 1},
        )
        if existing_request:
            flash("You already have a pending enrollment request for this PG.", "info")
            return redirect(url_for("pg_details", pg_id=pg_id))

        try:
            college_id_image = save_uploaded_image(
                college_id_image_upload,
                max_size_bytes=MAX_COLLEGE_ID_IMAGE_SIZE_BYTES,
            )
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("pg_details", pg_id=pg_id))

        db.enrollment_requests.insert_one(
            {
                "id": get_next_sequence(db, "enrollment_requests"),
                "pg_id": pg_id,
                "student_id": g.user["id"],
                "student_name": student_name,
                "contact": contact,
                "email": email,
                "college": college,
                "college_id": college_id,
                "college_id_image": college_id_image,
                "address": address,
                "parents_name": parents_name,
                "parents_contact": parents_contact,
                "status": "Pending",
                "requested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "responded_at": None,
                "owner_note": "",
            }
        )

        flash(f"Enrollment request submitted for {pg['name']}. The owner will review and respond soon.", "success")
        return redirect(url_for("profile"))

    pg_resources = list(
        db.pg_resources.find({"pg_id": pg_id}, {"_id": 0}).sort("id", DESCENDING)
    )
    active_enrollment = (
        get_active_enrollment_for_student(int(g.user["id"]))
        if g.user and g.user.get("role") == "Student"
        else None
    )
    is_enrolled_here = bool(
        active_enrollment is not None and int(active_enrollment.get("pg_id", -1)) == int(pg_id)
    )
    next_rent_due_date = (
        get_next_rent_due_date(active_enrollment.get("enrolled_at"))
        if is_enrolled_here and active_enrollment is not None
        else ""
    )
    hide_enrollment_form = is_enrolled_here or request.args.get("view") == "enrolled"
    return render_template(
        "pg_details.html",
        pg=pg,
        pg_resources=pg_resources,
        is_enrolled_here=is_enrolled_here,
        active_enrollment=active_enrollment,
        next_rent_due_date=next_rent_due_date,
        hide_enrollment_form=hide_enrollment_form,
    )


@app.route("/pg-details.html")
@login_required
def pg_details_legacy():
    pg_id = request.args.get("pg_id", type=int)
    if not pg_id:
        flash("Please pick a PG first.", "error")
        return redirect(url_for("home"))
    return redirect(url_for("pg_details", pg_id=pg_id))


@app.route("/owner-dashboard")
@app.route("/owner-dashboard.html")
def legacy_owner_dashboard_redirect():
    edit_pg_id = request.args.get("edit_pg_id", type=int)
    if edit_pg_id:
        return redirect(url_for("owner_dashboard", edit_pg_id=edit_pg_id), code=302)
    return redirect(url_for("owner_dashboard"), code=302)


@app.route("/owner/pgs", defaults={"active_tab": "my-pgs"})
@app.route("/owner/add-pg", defaults={"active_tab": "add-pg"})
@app.route("/owner/rents", defaults={"active_tab": "rents"})
@app.route("/owner/messages", defaults={"active_tab": "messages"})
@app.route("/owner/feedback", defaults={"active_tab": "feedback"})
@app.route("/owner/complaints", defaults={"active_tab": "complaints"})
@app.route("/owner/analytics", defaults={"active_tab": "analytics"})
@app.route("/owner/profile", defaults={"active_tab": "profile"})
@app.route("/owner/settings", defaults={"active_tab": "settings"})
@app.route("/owner/dashboard", defaults={"active_tab": "overview"})
@login_required
@role_required("Owner")
def owner_dashboard(active_tab: str = "overview"):
    db = get_db()
    process_due_rent_reminders(db)
    owner_id = int(g.user["id"])
    edit_pg_id = request.args.get("edit_pg_id", type=int)
    edit_pg = None

    if edit_pg_id:
        row = clean_doc(db.pgs.find_one({"id": edit_pg_id, "owner_id": owner_id}, {"_id": 0}))
        if row:
            edit_pg = pg_row_to_dict(row)

    owner_pgs = get_owner_pgs_with_students(owner_id)
    complaint_notifications = get_owner_complaint_notifications(owner_id)
    notification_badge_count = sum(
        1
        for item in complaint_notifications
        if (item.get("type") or "").strip().lower() == "complaint"
        and (item.get("status") or "").strip().lower() != "resolved"
    )

    pg_name_map = {int(pg["id"]): pg["name"] for pg in owner_pgs}
    owner_pg_ids = list(pg_name_map.keys())
    pending_enrollments_count = (
        int(db.enrollment_requests.count_documents({"pg_id": {"$in": owner_pg_ids}, "status": "Pending"}))
        if owner_pg_ids
        else 0
    )
    total_inquiries = (
        int(db.enrollment_requests.count_documents({"pg_id": {"$in": owner_pg_ids}}))
        if owner_pg_ids
        else 0
    )
    current_month_prefix = datetime.now().strftime("%Y-%m")
    monthly_inquiries = (
        int(
            db.enrollment_requests.count_documents({
                "pg_id": {"$in": owner_pg_ids},
                "requested_at": {"$regex": f"^{re.escape(current_month_prefix)}"},
            })
        )
        if owner_pg_ids
        else 0
    )
    recent_inquiries = (
        list(
            db.enrollment_requests.find({"pg_id": {"$in": owner_pg_ids}}, {"_id": 0})
            .sort("id", DESCENDING)
            .limit(6)
        )
        if owner_pg_ids
        else []
    )
    for req in recent_inquiries:
        req["pg_name"] = pg_name_map.get(int(req["pg_id"]), "PG")

    total_occupied_seats = sum(len(pg.get("enrolled_students") or []) for pg in owner_pgs)
    total_available_seats = sum(int(pg.get("vacant_seats") or 0) for pg in owner_pgs)

    direct_messages = get_user_direct_messages(db, owner_id)
    unread_admin_dms = sum(
        1 for m in direct_messages if int(m.get("receiver_id", -1)) == owner_id and not m.get("is_read")
    )

    # PG Rents & Full Budget calculation for selected month (YYYY-MM)
    rent_month = request.args.get("month", "").strip()
    if not re.match(r"^\d{4}-\d{2}$", rent_month):
        rent_month = datetime.now().strftime("%Y-%m")

    rent_payments_map: dict[int, dict[str, Any]] = {}
    if owner_pg_ids:
        for pay in db.rent_payments.find(
            {"owner_id": owner_id, "month": rent_month}, {"_id": 0}
        ):
            rent_payments_map[int(pay["enrollment_id"])] = pay

    rent_rows: list[dict[str, Any]] = []
    expected_rent = 0
    collected_rent = 0
    paid_count = 0
    pending_count = 0
    for pg in owner_pgs:
        pg_rent_val = int(pg.get("rent") or 0)
        for stu in pg.get("enrolled_students") or []:
            enr_id = int(stu.get("id", 0))
            pay = rent_payments_map.get(enr_id)
            status = str((pay or {}).get("status") or "Pending")
            amount = int((pay or {}).get("amount") or pg_rent_val)
            expected_rent += amount
            if status == "Paid":
                collected_rent += amount
                paid_count += 1
            else:
                pending_count += 1
            rent_rows.append(
                {
                    "enrollment_id": enr_id,
                    "student_id": stu.get("student_id"),
                    "student_name": stu.get("student_name") or "Student",
                    "contact": stu.get("contact") or "",
                    "pg_id": int(pg["id"]),
                    "pg_name": pg["name"],
                    "amount": amount,
                    "enrolled_at": str(stu.get("enrolled_at") or ""),
                    "next_due_date": get_next_rent_due_date(stu.get("enrolled_at")),
                    "status": status,
                    "paid_at": str((pay or {}).get("paid_at") or ""),
                    "receipt_image": str((pay or {}).get("receipt_image") or ""),
                }
            )

    pg_expenses = list(
        db.pg_expenses.find({"owner_id": owner_id, "month": rent_month}, {"_id": 0}).sort("id", DESCENDING)
    )
    expense_ids = [int(e["id"]) for e in pg_expenses]
    bills_by_expense: dict[int, list[dict[str, Any]]] = {}
    if expense_ids:
        all_bills = list(
            db.student_bills.find({"expense_id": {"$in": expense_ids}, "owner_id": owner_id}, {"_id": 0})
        )
        bill_student_ids = list({int(b["student_id"]) for b in all_bills if b.get("student_id") is not None})
        bill_student_map: dict[int, str] = {}
        if bill_student_ids:
            for u in db.users.find({"id": {"$in": bill_student_ids}}, {"_id": 0, "id": 1, "name": 1}):
                bill_student_map[int(u["id"])] = str(u.get("name") or "Student")
        for b in all_bills:
            b["student_name"] = bill_student_map.get(int(b.get("student_id", -1)), "Student")
            bills_by_expense.setdefault(int(b["expense_id"]), []).append(b)
    for exp in pg_expenses:
        exp["pg_name"] = pg_name_map.get(int(exp.get("pg_id", -1)), "All PGs")
        exp_bills = bills_by_expense.get(int(exp["id"]), [])
        exp["student_bills"] = exp_bills
        exp["paid_bills_count"] = sum(1 for b in exp_bills if b.get("status") == "Paid")
        exp["total_bills_count"] = len(exp_bills)
    total_expenses = sum(int(exp.get("amount") or 0) for exp in pg_expenses)
    pending_rent = max(0, expected_rent - collected_rent)
    budget_summary = {
        "month": rent_month,
        "expected_rent": expected_rent,
        "collected_rent": collected_rent,
        "pending_rent": pending_rent,
        "total_expenses": total_expenses,
        "net_balance": collected_rent - total_expenses,
        "paid_count": paid_count,
        "pending_count": pending_count,
    }

    return render_template(
        "owner_dashboard.html",
        owner=g.user,
        owner_pgs=owner_pgs,
        edit_pg=edit_pg,
        complaint_notifications=complaint_notifications,
        notification_badge_count=notification_badge_count,
        pending_enrollments_count=pending_enrollments_count,
        total_inquiries=total_inquiries,
        monthly_inquiries=monthly_inquiries,
        recent_inquiries=recent_inquiries,
        total_occupied_seats=total_occupied_seats,
        total_available_seats=total_available_seats,
        total_unread_badge=pending_enrollments_count + unread_admin_dms,
        avg_rating=None,
        owner_updates_token=get_owner_updates_token(owner_id),
        direct_messages=direct_messages,
        active_tab="add-pg" if edit_pg else active_tab,
        rent_rows=rent_rows,
        pg_expenses=pg_expenses,
        budget_summary=budget_summary,
        rent_month=rent_month,
    )


@app.post("/owner/rents/mark")
@login_required
@role_required("Owner")
def owner_mark_rent():
    owner_id = int(g.user["id"])
    enrollment_id = parse_int(request.form.get("enrollment_id", "").strip(), min_value=1)
    rent_month = request.form.get("month", "").strip()
    new_status = request.form.get("status", "Paid").strip()
    if new_status not in ("Paid", "Pending"):
        new_status = "Pending"
    if not re.match(r"^\d{4}-\d{2}$", rent_month):
        rent_month = datetime.now().strftime("%Y-%m")
    if enrollment_id is None:
        flash("Invalid enrollment record.", "error")
        return redirect(url_for("owner_dashboard", month=rent_month))

    db = get_db()
    enr = db.enrollments.find_one({"id": enrollment_id, "active": 1}, {"_id": 0})
    if enr is None:
        flash("Enrollment not found.", "error")
        return redirect("/owner/rents?month=" + rent_month)

    pg = db.pgs.find_one({"id": int(enr["pg_id"]), "owner_id": owner_id}, {"_id": 0, "id": 1, "name": 1, "rent": 1})
    if pg is None:
        flash("Unauthorized access.", "error")
        return redirect("/owner/rents?month=" + rent_month)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = db.rent_payments.find_one(
        {"enrollment_id": enrollment_id, "month": rent_month}, {"_id": 0, "id": 1}
    )
    amount = int(pg.get("rent") or 0)
    if existing:
        db.rent_payments.update_one(
            {"id": int(existing["id"])},
            {
                "$set": {
                    "status": new_status,
                    "amount": amount,
                    "paid_at": now_str if new_status == "Paid" else "",
                    "updated_at": now_str,
                }
            },
        )
    else:
        db.rent_payments.insert_one(
            {
                "id": get_next_sequence(db, "rent_payments"),
                "enrollment_id": enrollment_id,
                "pg_id": int(pg["id"]),
                "owner_id": owner_id,
                "student_id": int(enr["student_id"]),
                "student_name": str(enr.get("student_name") or "Student"),
                "month": rent_month,
                "amount": amount,
                "status": new_status,
                "paid_at": now_str if new_status == "Paid" else "",
                "updated_at": now_str,
            }
        )
    flash(
        f"Marked {enr.get('student_name', 'Student')}'s rent for {rent_month} as {new_status}.",
        "success",
    )
    return redirect(f"/owner/rents?month={rent_month}")


def send_expense_bills_to_students(
    db: Database,
    owner_id: int,
    pg: dict[str, Any],
    expense_doc: dict[str, Any],
    split_equally: bool = False,
) -> int:
    enrolled_students = list(
        db.enrollments.find({"pg_id": int(pg["id"]), "active": 1}, {"_id": 0})
    )
    if not enrolled_students:
        return 0

    total_amount = int(expense_doc.get("amount") or 0)
    per_student_amount = (
        max(1, round(total_amount / len(enrolled_students)))
        if split_equally and len(enrolled_students) > 0
        else total_amount
    )
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sent_count = 0
    for stu in enrolled_students:
        student_id = stu.get("student_id")
        if student_id is None:
            continue
        student_id = int(student_id)
        db.student_bills.insert_one(
            {
                "id": get_next_sequence(db, "student_bills"),
                "expense_id": int(expense_doc["id"]),
                "pg_id": int(pg["id"]),
                "pg_name": str(pg.get("name") or "PG"),
                "owner_id": owner_id,
                "student_id": student_id,
                "enrollment_id": int(stu.get("id", 0)),
                "category": str(expense_doc.get("category") or "Expense"),
                "title": str(expense_doc.get("title") or "Bill"),
                "amount": per_student_amount,
                "expense_date": str(expense_doc.get("expense_date") or ""),
                "month": str(expense_doc.get("month") or ""),
                "split_equally": split_equally,
                "status": "Pending",
                "paid_at": "",
                "created_at": now_str,
            }
        )
        split_note = " (split equally)" if split_equally and len(enrolled_students) > 1 else ""
        msg = (
            f"New {expense_doc.get('category', 'Expense')} Bill: {expense_doc.get('title', 'Bill')} "
            f"for {pg.get('name', 'PG')} — ₹{per_student_amount}{split_note}. "
            f"View & pay in My Enrolled PGs."
        )
        db.direct_messages.insert_one(
            {
                "id": get_next_sequence(db, "direct_messages"),
                "sender_id": owner_id,
                "sender_role": "Owner",
                "receiver_id": student_id,
                "receiver_role": "Student",
                "subject": f"{expense_doc.get('category', 'Expense')} Bill — {pg.get('name', 'PG')}",
                "message": msg,
                "is_read": False,
                "created_at": now_str,
            }
        )
        db.owner_messages.insert_one(
            {
                "id": get_next_sequence(db, "owner_messages"),
                "enrollment_id": int(stu.get("id", 0)),
                "pg_id": int(pg["id"]),
                "student_id": student_id,
                "owner_id": owner_id,
                "message": msg,
                "created_at": now_str,
            }
        )
        sent_count += 1
    db.pg_expenses.update_one(
        {"id": int(expense_doc["id"])},
        {"$set": {"sent_to_students": True, "sent_count": sent_count}},
    )
    return sent_count


@app.post("/owner/budget/expense/add")
@login_required
@role_required("Owner")
def owner_add_expense():
    owner_id = int(g.user["id"])
    pg_id = parse_int(request.form.get("pg_id", "").strip(), min_value=1)
    category = request.form.get("category", "Other").strip() or "Other"
    title = request.form.get("title", "").strip()
    amount = parse_int(request.form.get("amount", "").strip(), min_value=1)
    expense_date = request.form.get("expense_date", "").strip() or datetime.now().strftime("%Y-%m-%d")
    send_to_students = request.form.get("send_to_students") == "1"
    split_equally = request.form.get("split_equally") == "1"
    rent_month = expense_date[:7] if re.match(r"^\d{4}-\d{2}-\d{2}$", expense_date) else datetime.now().strftime("%Y-%m")

    if not title or amount is None or pg_id is None:
        flash("Please enter a valid PG, expense description, and amount.", "error")
        return redirect(f"/owner/rents?month={rent_month}")

    db = get_db()
    pg = db.pgs.find_one({"id": pg_id, "owner_id": owner_id}, {"_id": 0, "id": 1, "name": 1})
    if pg is None:
        flash("Unauthorized PG selection.", "error")
        return redirect(f"/owner/rents?month={rent_month}")

    expense_doc = {
        "id": get_next_sequence(db, "pg_expenses"),
        "owner_id": owner_id,
        "pg_id": pg_id,
        "category": category,
        "title": title,
        "amount": amount,
        "expense_date": expense_date,
        "month": rent_month,
        "sent_to_students": False,
        "sent_count": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    db.pg_expenses.insert_one(expense_doc)
    if send_to_students:
        sent_count = send_expense_bills_to_students(db, owner_id, pg, expense_doc, split_equally=split_equally)
        flash(
            f"Added expense '{title}' (₹{amount}) and sent bill to {sent_count} student(s) in {pg['name']}.",
            "success",
        )
    else:
        flash(f"Added expense '{title}' (₹{amount}) to {pg['name']}.", "success")
    return redirect(f"/owner/rents?month={rent_month}")


@app.post("/owner/budget/expense/<int:expense_id>/send")
@login_required
@role_required("Owner")
def owner_send_expense_bill(expense_id: int):
    owner_id = int(g.user["id"])
    rent_month = request.form.get("month", "").strip() or datetime.now().strftime("%Y-%m")
    split_equally = request.form.get("split_equally") == "1"
    db = get_db()
    expense_doc = db.pg_expenses.find_one({"id": expense_id, "owner_id": owner_id}, {"_id": 0})
    if expense_doc is None:
        flash("Expense not found.", "error")
        return redirect(f"/owner/rents?month={rent_month}")
    pg = db.pgs.find_one({"id": int(expense_doc["pg_id"]), "owner_id": owner_id}, {"_id": 0, "id": 1, "name": 1})
    if pg is None:
        flash("PG not found.", "error")
        return redirect(f"/owner/rents?month={rent_month}")
    sent_count = send_expense_bills_to_students(db, owner_id, pg, expense_doc, split_equally=split_equally)
    if sent_count:
        flash(f"Sent '{expense_doc['title']}' bill to {sent_count} enrolled student(s).", "success")
    else:
        flash("No active enrolled students in this PG to send the bill to.", "error")
    return redirect(f"/owner/rents?month={rent_month}")


@app.post("/owner/budget/expense/<int:expense_id>/delete")
@login_required
@role_required("Owner")
def owner_delete_expense(expense_id: int):
    owner_id = int(g.user["id"])
    rent_month = request.form.get("month", "").strip() or datetime.now().strftime("%Y-%m")
    db = get_db()
    res = db.pg_expenses.delete_one({"id": expense_id, "owner_id": owner_id})
    if res.deleted_count:
        flash("Expense removed from PG budget.", "success")
    else:
        flash("Expense not found.", "error")
    return redirect(f"/owner/rents?month={rent_month}")


@app.post("/owner/pg/<int:pg_id>/seats")
@login_required
@role_required("Owner")
def owner_update_pg_seats(pg_id: int):
    vacant_seats = parse_int(request.form.get("vacant_seats", "").strip(), min_value=0)
    if vacant_seats is None:
        flash("Available seats must be 0 or more.", "error")
        return redirect(url_for("owner_dashboard"))
    db = get_db()
    result = db.pgs.update_one(
        {"id": pg_id, "owner_id": int(g.user["id"])},
        {"$set": {"vacant_seats": vacant_seats, "updated_at": utc_now_str()}},
    )
    if result.matched_count == 0:
        flash("PG not found or unauthorized.", "error")
    else:
        flash("Available seats updated successfully.", "success")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/profile/update")
@login_required
@role_required("Owner")
def update_owner_profile():
    profile_data, error = validate_owner_profile_form()  # type: ignore
    if error:
        flash(error, "error")
        return redirect("/owner/profile")
    if profile_data is None:
        flash("Unable to update profile. Please try again.", "error")
        return redirect("/owner/profile")

    new_avatar, avatar_err = resolve_profile_avatar_update()
    if avatar_err:
        flash(avatar_err, "error")
        return redirect("/owner/profile")

    update_fields = {"name": profile_data["name"], "contact": profile_data["contact"]}
    if new_avatar is not None:
        update_fields["avatar"] = new_avatar

    db = get_db()
    db.users.update_one({"id": g.user["id"], "role": "Owner"}, {"$set": update_fields})
    flash("Profile updated successfully.", "success")
    return redirect("/owner/profile")


@app.post("/owner/pg/create")
@login_required
@role_required("Owner")
def owner_create_pg():
    existing_images = parse_image_urls(request.form.get("existingImageUrls"))
    pg_data, error = validate_pg_form(existing_images)
    if error:
        flash(error, "error")
        return redirect(url_for("owner_dashboard"))
    if pg_data is None:
        flash("Unable to process PG details. Please try again.", "error")
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    now = utc_now_str()
    db.pgs.insert_one(
        {
            "id": get_next_sequence(db, "pgs"),
            "owner_id": g.user["id"],
            "name": pg_data["name"],
            "area": pg_data["area"],
            "city": pg_data["city"],
            "rent": pg_data["rent"],
            "facilities": pg_data["facilities"],
            "gender": pg_data["gender"],
            "vacant_seats": pg_data["vacant_seats"],
            "warden_contact": pg_data["warden_contact"],
            "owner_contact": pg_data["owner_contact"],
            "lat": pg_data["lat"],
            "lng": pg_data["lng"],
            "image_urls": pg_data["image_urls"],
            "approval_status": "Approved",
            "admin_note": "",
            "created_at": now,
            "updated_at": now,
        }
    )
    flash("PG added successfully.", "success")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/pg/<int:pg_id>/update")
@login_required
@role_required("Owner")
def owner_update_pg(pg_id: int):
    db = get_db()
    row = db.pgs.find_one({"id": pg_id, "owner_id": g.user["id"]}, {"_id": 0})
    if row is None:
        flash("PG not found.", "error")
        return redirect(url_for("owner_dashboard"))

    existing_images = parse_image_urls(request.form.get("existingImageUrls"))
    if not existing_images:
        existing_images = parse_image_urls(row.get("image_urls"))

    pg_data, error = validate_pg_form(existing_images)
    if error:
        flash(error, "error")
        return redirect(url_for("owner_dashboard", edit_pg_id=pg_id))
    if pg_data is None:
        flash("Unable to process PG details. Please try again.", "error")
        return redirect(url_for("owner_dashboard", edit_pg_id=pg_id))

    db.pgs.update_one(
        {"id": pg_id, "owner_id": g.user["id"]},
        {
            "$set": {
                "name": pg_data["name"],
                "area": pg_data["area"],
                "city": pg_data["city"],
                "rent": pg_data["rent"],
                "facilities": pg_data["facilities"],
                "gender": pg_data["gender"],
                "vacant_seats": pg_data["vacant_seats"],
                "warden_contact": pg_data["warden_contact"],
                "owner_contact": pg_data["owner_contact"],
                "lat": pg_data["lat"],
                "lng": pg_data["lng"],
                "image_urls": pg_data["image_urls"],
                "updated_at": utc_now_str(),
            }
        },
    )
    flash("PG updated successfully.", "success")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/pg/<int:pg_id>/delete")
@login_required
@role_required("Owner")
def owner_delete_pg(pg_id: int):
    db = get_db()
    pg_row = db.pgs.find_one({"id": pg_id, "owner_id": g.user["id"]}, {"_id": 0, "id": 1, "image_urls": 1})
    if pg_row is None:
        flash("PG not found.", "error")
        return redirect(url_for("owner_dashboard"))

    active_count = db.enrollments.count_documents({"pg_id": pg_id, "active": 1})
    if active_count > 0:
        flash("Cannot delete PG while students are enrolled. Remove students first.", "error")
        return redirect(url_for("owner_dashboard"))

    for image_path in parse_image_urls(pg_row.get("image_urls")):
        remove_uploaded_file(image_path)

    enrollment_ids = [
        int(e["id"])
        for e in db.enrollments.find({"pg_id": pg_id}, {"_id": 0, "id": 1})
    ]
    if enrollment_ids:
        db.owner_messages.delete_many({"enrollment_id": {"$in": enrollment_ids}})
    db.enrollments.delete_many({"pg_id": pg_id})
    db.enrollment_requests.delete_many({"pg_id": pg_id})
    db.pgs.delete_one({"id": pg_id, "owner_id": g.user["id"]})

    flash("PG deleted successfully.", "success")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/enrollment/<int:enrollment_id>/remove")
@login_required
@role_required("Owner")
def owner_remove_student(enrollment_id: int):
    db = get_db()
    enrollment = db.enrollments.find_one({"id": enrollment_id, "active": 1}, {"_id": 0, "id": 1, "pg_id": 1})
    if enrollment is None or not db.pgs.find_one(
        {"id": enrollment["pg_id"], "owner_id": g.user["id"]}, {"_id": 0, "id": 1}
    ):
        flash("Student enrollment not found.", "error")
        return redirect(url_for("owner_dashboard"))

    db.enrollments.update_one({"id": enrollment_id}, {"$set": {"active": 0}})
    db.pgs.update_one(
        {"id": enrollment["pg_id"]},
        {"$inc": {"vacant_seats": 1}, "$set": {"updated_at": utc_now_str()}},
    )

    flash("Student removed from PG enrollment.", "success")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/enrollment/<int:enrollment_id>/message")
@login_required
@role_required("Owner")
def owner_send_message(enrollment_id: int):
    message_text = request.form.get("message", "").strip()
    if not message_text:
        flash("Please type a message first.", "error")
        return redirect(url_for("owner_dashboard"))

    if len(message_text) > 500:
        flash("Message must be 500 characters or fewer.", "error")
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    enrollment = db.enrollments.find_one({"id": enrollment_id, "active": 1}, {"_id": 0, "id": 1, "pg_id": 1})
    if enrollment is None or not db.pgs.find_one(
        {"id": enrollment["pg_id"], "owner_id": g.user["id"]}, {"_id": 0, "id": 1}
    ):
        flash("Enrollment not found.", "error")
        return redirect(url_for("owner_dashboard"))

    db.owner_messages.insert_one(
        {
            "id": get_next_sequence(db, "owner_messages"),
            "enrollment_id": enrollment_id,
            "owner_id": g.user["id"],
            "text": message_text,
            "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )

    flash("Message sent to student.", "success")
    return redirect(url_for("owner_dashboard"))


def find_enrollment_for_student_and_pg(student_id: int, pg_id: int | None) -> dict[str, Any] | None:
    db = get_db()
    if pg_id is not None:
        active = clean_doc(
            db.enrollments.find_one(
                {"student_id": student_id, "pg_id": pg_id, "active": 1},
                {"_id": 0, "id": 1},
                sort=[("id", DESCENDING)],
            )
        )
        if active is not None:
            return active

        latest = clean_doc(
            db.enrollments.find_one(
                {"student_id": student_id, "pg_id": pg_id},
                {"_id": 0, "id": 1},
                sort=[("id", DESCENDING)],
            )
        )
        if latest is not None:
            return latest

    return clean_doc(
        db.enrollments.find_one(
            {"student_id": student_id},
            {"_id": 0, "id": 1},
            sort=[("active", DESCENDING), ("id", DESCENDING)],
        )
    )


@app.post("/owner/complaint/<int:complaint_id>/status")
@login_required
@role_required("Owner")
def owner_update_complaint_status(complaint_id: int):
    status = request.form.get("status", "").strip()
    owner_note = request.form.get("owner_note", "").strip()
    if status not in {"Pending", "In Progress", "Resolved"}:
        flash("Invalid complaint status.", "error")
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    owner_complaints, _, _ = find_owner_complaints(db, g.user["id"], types={"complaint"})
    complaint = next((c for c in owner_complaints if int(c["id"]) == complaint_id), None)

    if complaint is None:
        flash("Complaint not found.", "error")
        return redirect(url_for("owner_dashboard"))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.complaints.update_one(
        {"id": complaint_id},
        {"$set": {"status": status, "owner_note": owner_note, "updated_at": now}},
    )

    student_id = complaint.get("user_id")
    if student_id is not None:
        enrollment = find_enrollment_for_student_and_pg(student_id, complaint.get("pg_id"))
        if enrollment is not None:
            msg = f"Complaint update for {complaint.get('pg_name') or 'your PG'}: status is now {status}."
            if owner_note:
                msg = f"{msg} Note: {owner_note}"
            db.owner_messages.insert_one(
                {
                    "id": get_next_sequence(db, "owner_messages"),
                    "enrollment_id": enrollment["id"],
                    "owner_id": g.user["id"],
                    "text": msg,
                    "sent_at": now,
                }
            )

    flash("Complaint status updated and student notified.", "success")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/enrollment-requests")
@app.route("/owner/enrollment-requests.html")
@login_required
@role_required("Owner")
def owner_enrollment_requests():
    db = get_db()
    owner_pgs = {
        int(pg["id"]): pg
        for pg in db.pgs.find(
            {"owner_id": g.user["id"]}, {"_id": 0, "id": 1, "name": 1, "vacant_seats": 1}
        )
    }

    requests_list: list[dict[str, Any]] = []
    if owner_pgs:
        rows = list(
            db.enrollment_requests.find(
                {"pg_id": {"$in": list(owner_pgs.keys())}}, {"_id": 0}
            ).sort([("status", DESCENDING), ("requested_at", DESCENDING)])
        )
        for req in rows:
            pg = owner_pgs.get(int(req["pg_id"]))
            if pg:
                req["pg_name"] = pg["name"]
                req["vacant_seats"] = pg["vacant_seats"]
                requests_list.append(req)

    pending_requests = [r for r in requests_list if r["status"] == "Pending"]
    approved_requests = [r for r in requests_list if r["status"] == "Approved"]
    rejected_requests = [r for r in requests_list if r["status"] == "Rejected"]

    return render_template(
        "enrollment_requests.html",
        pending_requests=pending_requests,
        approved_requests=approved_requests,
        rejected_requests=rejected_requests,
        notification_count=len(pending_requests),
        owner_updates_token=get_owner_updates_token(g.user["id"]),
        direct_messages=get_user_direct_messages(db, int(g.user["id"])),
    )


@app.get("/api/owner/updates-token")
@login_required
@role_required("Owner")
def owner_updates_token():
    return jsonify({"token": get_owner_updates_token(g.user["id"])})


@app.post("/owner/enrollment-request/<int:request_id>/approve")
@login_required
@role_required("Owner")
def owner_approve_enrollment(request_id: int):
    db = get_db()
    req = clean_doc(db.enrollment_requests.find_one({"id": request_id}, {"_id": 0}))
    if req is None:
        flash("Enrollment request not found.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    pg = db.pgs.find_one({"id": req["pg_id"]}, {"_id": 0, "owner_id": 1, "vacant_seats": 1})
    if pg is None or pg.get("owner_id") != g.user["id"]:
        flash("Unauthorized access.", "error")
        return redirect(url_for("owner_enrollment_requests"))
    if req["status"] != "Pending":
        flash(f"Request already {req['status'].lower()}.", "info")
        return redirect(url_for("owner_enrollment_requests"))
    if pg["vacant_seats"] <= 0:
        flash("No vacant seats available in this PG.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    current = get_active_enrollment_for_student(req["student_id"])
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if current is not None:
        db.enrollment_requests.update_one(
            {"id": request_id},
            {
                "$set": {
                    "status": "Rejected",
                    "responded_at": now,
                    "owner_note": "Student already enrolled in another PG.",
                }
            },
        )
        flash("Request rejected because student is already enrolled in another PG.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    updated_pg = db.pgs.find_one_and_update(
        {"id": req["pg_id"], "vacant_seats": {"$gt": 0}},
        {"$inc": {"vacant_seats": -1}, "$set": {"updated_at": utc_now_str()}},
        return_document=ReturnDocument.AFTER,
    )
    if updated_pg is None:
        flash("No vacant seats available in this PG.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    db.enrollment_requests.update_one(
        {"id": request_id},
        {"$set": {"status": "Approved", "responded_at": now}},
    )
    db.enrollments.insert_one(
        {
            "id": get_next_sequence(db, "enrollments"),
            "pg_id": req["pg_id"],
            "student_id": req["student_id"],
            "student_name": req["student_name"],
            "contact": req["contact"],
            "email": req["email"],
            "college": req["college"],
            "college_id": req["college_id"],
            "college_id_image": req["college_id_image"],
            "address": req["address"],
            "parents_name": req["parents_name"],
            "parents_contact": req["parents_contact"],
            "nearby_hospital_name": "",
            "nearby_hospital_contact": "",
            "enrolled_at": now,
            "active": 1,
        }
    )
    flash(f"Enrollment request approved for {req['student_name']}.", "success")
    return redirect(url_for("owner_enrollment_requests"))


@app.post("/owner/enrollment-request/<int:request_id>/reject")
@login_required
@role_required("Owner")
def owner_reject_enrollment(request_id: int):
    reason = request.form.get("reason", "").strip()
    db = get_db()
    req = db.enrollment_requests.find_one(
        {"id": request_id}, {"_id": 0, "id": 1, "pg_id": 1, "student_name": 1}
    )
    if req is None:
        flash("Enrollment request not found.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    pg = db.pgs.find_one({"id": req["pg_id"]}, {"_id": 0, "owner_id": 1})
    if pg is None or pg.get("owner_id") != g.user["id"]:
        flash("Unauthorized access.", "error")
        return redirect(url_for("owner_enrollment_requests"))

    db.enrollment_requests.update_one(
        {"id": request_id, "status": "Pending"},
        {
            "$set": {
                "status": "Rejected",
                "responded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "owner_note": reason,
            }
        },
    )
    flash(f"Enrollment request rejected for {req['student_name']}.", "success")
    return redirect(url_for("owner_enrollment_requests"))


@app.route("/complaints", methods=["GET", "POST"])
@app.route("/complaints.html", methods=["GET", "POST"])
def complaints():
    enrolled_pg = None
    if g.user and g.user["role"] == "Student":
        enrollment = get_active_enrollment_for_student(g.user["id"])
        if enrollment is not None:
            enrolled_pg = {
                "id": enrollment["pg_id"],
                "name": enrollment["pg_name"],
            }

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        pg_name = request.form.get("pg", "").strip()
        pg_id = parse_int(request.form.get("pg_id", "").strip(), min_value=1)
        complaint_type = request.form.get("type", "Complaint").strip()
        message = request.form.get("message", "").strip()

        if g.user:
            name = name or (g.user["name"] or "")
            email = email or (g.user["email"] or "")

        if not name or not email or not message:
            flash("Name, email, and message are required.", "error")
            return redirect(url_for("complaints"))

        if complaint_type not in {"Complaint", "Feedback"}:
            complaint_type = "Complaint"

        if g.user and g.user["role"] == "Student":
            if enrolled_pg is None:
                flash("Please enroll in a PG first before submitting a complaint.", "error")
                return redirect(url_for("complaints"))
            pg_id = int(enrolled_pg["id"])
            pg_name = str(enrolled_pg["name"])

        if complaint_type == "Complaint" and not pg_name:
            flash("Please include PG name for this complaint.", "error")
            return redirect(url_for("complaints"))

        db = get_db()
        user_id = g.user["id"] if g.user else None
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.complaints.insert_one(
            {
                "id": get_next_sequence(db, "complaints"),
                "user_id": user_id,
                "pg_id": pg_id,
                "name": name,
                "email": email,
                "pg_name": pg_name,
                "type": complaint_type,
                "message": message,
                "status": "Pending",
                "owner_note": "",
                "created_at": now,
                "updated_at": now,
            }
        )

        flash("Your complaint/feedback has been submitted.", "success")
        return redirect(url_for("complaints"))

    return render_template("complaints.html", enrolled_pg=enrolled_pg)


RESOURCE_CATEGORY_ICONS = {
    "Hospitals and Clinics": "🏥",
    "Medical Stores": "💊",
    "Restaurants and Hotels": "🍽️",
    "Grocery Stores": "🛒",
    "Colleges and Educational Institutions": "🎓",
    "Bus Stops": "🚌",
    "Railway Stations": "🚆",
    "ATMs and Banks": "🏦",
    "Police Stations": "👮",
    "Shopping Centers": "🛍️",
    "Other Essential Services": "📍",
    "Mess & Food": "🍽️",
    "Laundry": "🧺",
    "Medical": "🏥",
    "Shops": "🛒",
    "Transport": "🚍",
    "Study Centers": "📚",
    "Gym": "🏋️",
}

LEGACY_TO_ADMIN_CATEGORIES = {
    "Medical": {"Hospitals and Clinics", "Medical Stores"},
    "Mess & Food": {"Restaurants and Hotels"},
    "Shops": {"Grocery Stores", "Shopping Centers"},
    "Transport": {"Bus Stops", "Railway Stations"},
    "Study Centers": {"Colleges and Educational Institutions"},
}


@app.route("/resources")
@app.route("/resources.html")
def resources():
    resource_types: list[str] = []
    pg_resources: list[dict[str, Any]] = []
    enrolled_pg = None
    db = get_db()

    if g.user and g.user["role"] == "Student":
        enrollment = get_active_enrollment_for_student(g.user["id"])
        if enrollment is not None:
            enrolled_pg = dict(enrollment)
            city = (enrollment["pg_city"] or "").strip().lower()
            found_types: list[str] = []
            for item in CITY_RESOURCES:
                if item["city"].lower() != city:
                    continue
                normalized = normalize_resource_name(item["name"])
                if normalized not in found_types:
                    found_types.append(normalized)

            pg_resources = list(
                db.pg_resources.find({"pg_id": int(enrollment["pg_id"])}, {"_id": 0}).sort("id", DESCENDING)
            )
            for res in pg_resources:
                cat = str(res.get("category") or "").strip()
                if cat and cat not in found_types:
                    found_types.append(cat)

            resource_types = found_types

    # Also allow ?pg_id=... to view a specific PG's admin-added resources
    selected_pg = None
    selected_pg_id = request.args.get("pg_id", type=int)
    if selected_pg_id:
        pg_doc = clean_doc(db.pgs.find_one({"id": selected_pg_id}, {"_id": 0}))
        if pg_doc:
            selected_pg = pg_row_to_dict(pg_doc)
            pg_resources = list(
                db.pg_resources.find({"pg_id": selected_pg_id}, {"_id": 0}).sort("id", DESCENDING)
            )
            for res in pg_resources:
                cat = str(res.get("category") or "").strip()
                if cat and cat not in resource_types:
                    resource_types.append(cat)

    return render_template(
        "resources.html",
        resource_types=resource_types,
        pg_resources=pg_resources,
        enrolled_pg=enrolled_pg,
        selected_pg=selected_pg,
        category_icons=RESOURCE_CATEGORY_ICONS,
    )


@app.route("/resource-details")
@app.route("/resource-details.html")
@login_required
@role_required("Student")
def resource_details():
    resource_type = request.args.get("type", "").strip()
    is_admin_category = resource_type in ADMIN_RESOURCE_CATEGORIES
    config = RESOURCE_TYPES.get(resource_type)
    if config is None and is_admin_category:
        config = {
            "icon": RESOURCE_CATEGORY_ICONS.get(resource_type, "📍"),
            "distance": "Varies by listing",
            "description": f"Nearby {resource_type} added by the PG Buddy Admin for your selected PG.",
        }
    if config is None:
        flash("Resource type not found.", "error")
        return redirect(url_for("resources"))

    enrollment = get_active_enrollment_for_student(g.user["id"])
    if enrollment is None:
        flash("Please enroll in a PG first to view resource details.", "error")
        return redirect(url_for("resources"))

    db = get_db()
    target_categories = {resource_type} | LEGACY_TO_ADMIN_CATEGORIES.get(resource_type, set())
    admin_rows = list(
        db.pg_resources.find(
            {
                "pg_id": int(enrollment["pg_id"]),
                "category": {"$in": list(target_categories)},
            },
            {"_id": 0},
        ).sort("id", DESCENDING)
    )
    admin_providers = [
        {
            "id": row.get("id"),
            "name": row.get("name", ""),
            "number": row.get("contact") or "Not provided",
            "distance": row.get("distance", ""),
            "address": row.get("address", ""),
            "maps_url": row.get("maps_url", ""),
            "lat": row.get("lat"),
            "lng": row.get("lng"),
            "description": row.get("description", ""),
            "is_admin_added": True,
        }
        for row in admin_rows
    ]

    city_providers, providers_city = get_resource_providers(enrollment["pg_city"], resource_type)
    providers = admin_providers if is_admin_category else (admin_providers + list(city_providers))

    return render_template(
        "resource_details.html",
        resource_type=resource_type,
        config=config,
        providers=providers,
        providers_city=f"{enrollment['pg_name']} ({providers_city})",
        enrolled_pg=dict(enrollment),
    )


@app.route("/student-friendly")
@app.route("/student-friendly.html")
def student_friendly():
    return render_template("student_friendly.html")


@app.route("/business-friendly")
@app.route("/business-friendly.html")
def business_friendly():
    return render_template(
        "simple_feature.html",
        page_title="Business Services",
        hero_title="🏠 Business Services",
        hero_subtitle="Connect with students and grow your business with PG Buddy",
        cards=[
            {
                "title": "Reach Nearby Students",
                "text": "Promote local mess, laundry, gym, medical, and study services directly to PG residents.",
            },
            {
                "title": "City-Wise Discovery",
                "text": "Make it easy for students to find trusted daily essentials near their enrolled PG.",
            },
            {
                "title": "Direct Contact",
                "text": "Share verified business details, distance, and phone numbers without middlemen.",
            },
        ],
    )


@app.route("/student-help-details")
@app.route("/student-help-details.html")
def student_help_details():
    service = request.args.get("service", "").strip()
    config = STUDENT_HELP_SERVICES.get(service)
    if config is None:
        flash("Service not found.", "error")
        return redirect(url_for("student_friendly"))
    return render_template("student_help_details.html", service=service, config=config)


@app.route("/emergency")
@app.route("/emergency.html")
def emergency():
    enrolled_pg = None
    if g.user and g.user["role"] == "Student":
        enrollment = get_active_enrollment_for_student(g.user["id"])
        if enrollment is not None:
            enrolled_pg = dict(enrollment)
    return render_template("emergency.html", enrolled_pg=enrolled_pg)


@app.route("/hospital-details")
@app.route("/hospital-details.html")
@login_required
@role_required("Student")
def hospital_details():
    enrollment = get_active_enrollment_for_student(g.user["id"])
    if enrollment is None:
        flash("Please enroll in a PG first.", "error")
        return redirect(url_for("emergency"))

    db = get_db()
    rows = list(
        db.pg_resources.find(
            {
                "pg_id": int(enrollment["pg_id"]),
                "category": {"$in": ["Hospitals and Clinics", "Medical Stores"]},
            },
            {"_id": 0},
        ).sort("id", DESCENDING)
    )
    hospitals = [
        {
            "name": r.get("name", ""),
            "distance": r.get("distance", ""),
            "address": r.get("address", ""),
            "phone": r.get("contact") or "",
            "services": r.get("description") or r.get("category", ""),
        }
        for r in rows
    ]

    return render_template(
        "hospital_details.html",
        enrolled_pg=dict(enrollment),
        hospitals=hospitals,
    )


@app.route("/hospital-info")
@app.route("/hospital-info.html")
@login_required
@role_required("Student")
def hospital_info():
    name = request.args.get("name", "").strip()
    distance = request.args.get("distance", "").strip()
    address = request.args.get("address", "").strip()
    phone = request.args.get("phone", "").strip()
    services = request.args.get("services", "").strip()

    if not name:
        flash("Hospital information not found.", "error")
        return redirect(url_for("hospital_details"))

    enrollment = get_active_enrollment_for_student(g.user["id"])
    enrolled_pg = dict(enrollment) if enrollment else None

    if enrollment is not None and phone:
        db = get_db()
        db.enrollments.update_one(
            {"id": enrollment["id"]},
            {"$set": {"nearby_hospital_name": name, "nearby_hospital_contact": phone}},
        )
        enrollment = get_active_enrollment_for_student(g.user["id"])
        enrolled_pg = dict(enrollment) if enrollment else None

    service_list = [item.strip() for item in services.split(",") if item.strip()]

    return render_template(
        "hospital_info.html",
        hospital={
            "name": name,
            "distance": distance,
            "address": address,
            "phone": phone,
            "services": service_list,
        },
        enrolled_pg=enrolled_pg,
    )


@app.route("/affordable")
@app.route("/affordable.html")
def affordable():
    return render_template(
        "simple_feature.html",
        page_title="Affordable PGs",
        hero_title="💰 Affordable PGs",
        hero_subtitle="Budget-friendly PG options specially curated for students",
        cards=[
            {"title": "Verified Pricing", "text": "No hidden charges. Transparent rent details."},
            {"title": "Student Budget Focused", "text": "PGs suitable for students and freshers."},
            {"title": "Flexible Rent Options", "text": "Monthly and shared-room options available."},
        ],
    )


@app.route("/safe-secure")
@app.route("/safe-secure.html")
def safe_secure():
    return render_template(
        "simple_feature.html",
        page_title="Safe & Secure",
        hero_title="🛡️ Safe & Secure",
        hero_subtitle="Your safety is our top priority",
        cards=[
            {"title": "Verified PG Owners", "text": "All PG owners are identity verified."},
            {"title": "CCTV Surveillance", "text": "PGs with CCTV cameras and monitoring."},
            {"title": "Safe Localities", "text": "PGs located in student-friendly areas."},
        ],
    )


@app.route("/nearby-essentials")
@app.route("/nearby-essentials.html")
def nearby_essentials():
    return render_template(
        "simple_feature.html",
        page_title="Nearby Essentials",
        hero_title="📍 Nearby Essentials",
        hero_subtitle="Everything you need, just minutes away",
        cards=[
            {"title": "Mess & Cafes", "text": "Affordable food options near PGs."},
            {"title": "Medical Stores", "text": "24/7 pharmacies and clinics nearby."},
            {"title": "Transport Access", "text": "Bus stops, metro and auto stands nearby."},
        ],
    )


@app.route("/easy-communication")
@app.route("/easy-communication.html")
def easy_communication():
    return render_template(
        "simple_feature.html",
        page_title="Easy Communication",
        hero_title="📞 Easy Communication",
        hero_subtitle="Direct and transparent communication",
        cards=[
            {"title": "Direct Owner Contact", "text": "No brokers or middlemen involved."},
            {"title": "Quick Response", "text": "Fast replies to student queries."},
            {"title": "Verified Contact Info", "text": "Trusted and verified phone numbers."},
        ],
    )


@app.route("/reset-local-data")
@app.route("/reset-local-data.html")
def reset_local_data():
    return render_template("reset_local_data.html")


@app.post("/reset-local-data/users")
def reset_all_users_data():
    confirmation = request.form.get("confirmation", "").strip().upper()
    if confirmation != "DELETE USERS":
        flash("Please type DELETE USERS exactly to confirm.", "error")
        return redirect(url_for("reset_local_data"))

    deleted_users = delete_all_saved_user_data()
    session.clear()
    flash(f"Deleted all saved user data successfully. Removed {deleted_users} user account(s).", "success")
    return redirect(url_for("reset_local_data"))


# ==================== ADMIN PANEL & DIRECT MESSAGING ====================


def get_user_direct_messages(db: Database, user_id: int) -> list[dict[str, Any]]:
    rows = list(
        db.direct_messages.find(
            {"$or": [{"receiver_id": user_id}, {"sender_id": user_id}]},
            {"_id": 0},
        ).sort("id", DESCENDING)
    )
    user_ids = {
        int(uid)
        for row in rows
        for uid in (row.get("sender_id"), row.get("receiver_id"))
        if uid is not None
    }
    user_map = {}
    if user_ids:
        for u in db.users.find(
            {"id": {"$in": list(user_ids)}},
            {"_id": 0, "id": 1, "name": 1, "role": 1, "email": 1},
        ):
            user_map[int(u["id"])] = u
    for row in rows:
        sender = user_map.get(int(row["sender_id"])) if row.get("sender_id") is not None else None
        row["sender_name"] = (sender or {}).get("name", "Admin")
        row["sender_role"] = (sender or {}).get("role", row.get("sender_role", "Admin"))
    return rows


@app.get("/api/messages/inbox")
def api_user_messages_inbox():
    if g.user is None:
        return jsonify({"error": "Authentication required."}), 401
    db = get_db()
    messages = get_user_direct_messages(db, int(g.user["id"]))
    unread_count = sum(
        1 for m in messages if int(m.get("receiver_id", -1)) == int(g.user["id"]) and not m.get("is_read")
    )
    return jsonify({"messages": messages, "unread_count": unread_count})


@app.post("/api/messages/<int:msg_id>/read")
def api_mark_direct_message_read(msg_id: int):
    if g.user is None:
        return jsonify({"error": "Authentication required."}), 401
    db = get_db()
    result = db.direct_messages.update_one(
        {"id": msg_id, "receiver_id": int(g.user["id"])},
        {"$set": {"is_read": True, "read_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}},
    )
    if result.matched_count == 0:
        return jsonify({"error": "Message not found."}), 404
    return jsonify({"ok": True})


@app.route("/admin")
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    return render_template(
        "admin_dashboard.html",
        admin=g.user,
        resource_categories=ADMIN_RESOURCE_CATEGORIES,
    )


@app.get("/api/admin/overview")
@admin_required
def api_admin_overview():
    db = get_db()
    total_students = int(db.users.count_documents({"role": "Student"}))
    total_owners = int(db.users.count_documents({"role": "Owner"}))
    total_pgs = int(db.pgs.count_documents({}))
    total_enrolled = int(db.enrollments.count_documents({"active": 1}))
    total_resources = int(db.pg_resources.count_documents({}))
    pending_pgs = int(db.pgs.count_documents({"approval_status": "Pending"}))
    total_complaints = int(db.complaints.count_documents({}))
    pending_complaints = int(db.complaints.count_documents({"status": "Pending"}))
    in_progress_complaints = int(db.complaints.count_documents({"status": "In Progress"}))
    resolved_complaints = int(db.complaints.count_documents({"status": "Resolved"}))
    approved_pgs = int(
        db.pgs.count_documents(
            {
                "$or": [
                    {"approval_status": {"$exists": False}},
                    {"approval_status": "Approved"},
                    {"approval_status": ""},
                ]
            }
        )
    )
    rejected_pgs = int(db.pgs.count_documents({"approval_status": "Rejected"}))

    recent_pending_pgs = list(
        db.pgs.find({"approval_status": "Pending"}, {"_id": 0}).sort("id", DESCENDING).limit(5)
    )
    recent_complaints = list(
        db.complaints.find({}, {"_id": 0}).sort("id", DESCENDING).limit(5)
    )

    return jsonify({
        "stats": {
            "total_students": total_students,
            "total_owners": total_owners,
            "total_pgs": total_pgs,
            "total_enrolled": total_enrolled,
            "total_resources": total_resources,
            "pending_pg_approvals": pending_pgs,
            "total_complaints": total_complaints,
            "pending_complaints": pending_complaints,
            "notification_count": pending_pgs + pending_complaints,
        },
        "charts": {
            "pg_status": {
                "Approved": approved_pgs,
                "Pending": pending_pgs,
                "Rejected": rejected_pgs,
            },
            "complaints_status": {
                "Pending": pending_complaints,
                "In Progress": in_progress_complaints,
                "Resolved": resolved_complaints,
            },
        },
        "recent_pending_pgs": [pg_row_to_dict(p) for p in recent_pending_pgs],
        "recent_complaints": recent_complaints,
    })


@app.get("/api/admin/pgs")
@admin_required
def api_admin_list_pgs():
    db = get_db()
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    owner_q = request.args.get("owner", "").strip().lower()

    mongo_query: dict[str, Any] = {}
    if q:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        mongo_query["$or"] = [{"name": pattern}, {"area": pattern}, {"city": pattern}]
    if status == "Approved":
        status_filter = {
            "$or": [
                {"approval_status": {"$exists": False}},
                {"approval_status": "Approved"},
                {"approval_status": ""},
            ]
        }
        mongo_query = {"$and": [mongo_query, status_filter]} if mongo_query else status_filter
    elif status in {"Pending", "Rejected"}:
        mongo_query["approval_status"] = status

    rows = list(db.pgs.find(mongo_query, {"_id": 0}).sort("id", DESCENDING))
    owner_ids = {int(r["owner_id"]) for r in rows if r.get("owner_id") is not None}
    owners = {}
    if owner_ids:
        for u in db.users.find({"id": {"$in": list(owner_ids)}}, {"_id": 0, "id": 1, "name": 1, "email": 1}):
            owners[int(u["id"])] = u

    result = []
    for row in rows:
        pg = pg_row_to_dict(row)
        owner = owners.get(int(pg["owner_id"])) if pg.get("owner_id") is not None else None
        pg["owner_name"] = (owner or {}).get("name", "Default Listing")
        pg["owner_email"] = (owner or {}).get("email", "")
        pg["approval_status"] = pg.get("approval_status") or "Approved"
        pg["enrolled_count"] = int(db.enrollments.count_documents({"pg_id": pg["id"], "active": 1}))
        pg["resource_count"] = int(db.pg_resources.count_documents({"pg_id": pg["id"]}))
        if owner_q and owner_q not in pg["owner_name"].lower() and owner_q not in pg["owner_email"].lower():
            continue
        result.append(pg)

    return jsonify({"pgs": result})


@app.post("/api/admin/pgs")
@admin_required
def api_admin_create_pg():
    data = request.get_json() or {}
    name = str(data.get("name") or "").strip()
    area = str(data.get("area") or "").strip()
    city = str(data.get("city") or "").strip()
    gender = str(data.get("gender") or "").strip()
    facilities = str(data.get("facilities") or "").strip()
    warden_contact = str(data.get("warden_contact") or "").strip()
    owner_contact = str(data.get("owner_contact") or "").strip()
    rent = parse_int(str(data.get("rent") or ""), min_value=1)
    vacant_seats = parse_int(str(data.get("vacant_seats") if data.get("vacant_seats") is not None else ""), min_value=0)
    owner_id = parse_int(str(data.get("owner_id") or ""), min_value=1)
    lat = parse_lat_lng(str(data.get("lat") if data.get("lat") is not None else ""), minimum=-90, maximum=90)
    lng = parse_lat_lng(str(data.get("lng") if data.get("lng") is not None else ""), minimum=-180, maximum=180)
    approval_status = str(data.get("approval_status") or "Approved").strip()
    if approval_status not in {"Approved", "Pending", "Rejected"}:
        approval_status = "Approved"

    if not all([name, area, city, gender]) or rent is None or vacant_seats is None:
        return jsonify({"error": "Name, area, city, gender, valid rent, and vacant seats are required."}), 400
    if gender not in {"Male", "Female"}:
        return jsonify({"error": "PG gender must be Male or Female."}), 400

    db = get_db()
    now = utc_now_str()
    doc = {
        "id": get_next_sequence(db, "pgs"),
        "owner_id": owner_id,
        "name": name,
        "area": area,
        "city": city,
        "rent": rent,
        "facilities": facilities,
        "gender": gender,
        "vacant_seats": vacant_seats,
        "warden_contact": warden_contact,
        "owner_contact": owner_contact,
        "lat": lat,
        "lng": lng,
        "image_urls": [],
        "approval_status": approval_status,
        "admin_note": str(data.get("admin_note") or "").strip(),
        "created_at": now,
        "updated_at": now,
    }
    db.pgs.insert_one(doc)
    return jsonify({"message": "PG created successfully.", "pg": pg_row_to_dict(doc)}), 201


@app.put("/api/admin/pgs/<int:pg_id>")
@admin_required
def api_admin_update_pg(pg_id: int):
    db = get_db()
    existing = db.pgs.find_one({"id": pg_id}, {"_id": 0})
    if not existing:
        return jsonify({"error": "PG not found."}), 404

    data = request.get_json() or {}
    updates: dict[str, Any] = {"updated_at": utc_now_str()}
    for field in ("name", "area", "city", "facilities", "warden_contact", "owner_contact", "admin_note"):
        if field in data:
            updates[field] = str(data.get(field) or "").strip()
    if "gender" in data and data["gender"] in {"Male", "Female"}:
        updates["gender"] = data["gender"]
    if "rent" in data:
        rent = parse_int(str(data["rent"]), min_value=1)
        if rent is None:
            return jsonify({"error": "Rent must be a positive number."}), 400
        updates["rent"] = rent
    if "vacant_seats" in data:
        seats = parse_int(str(data["vacant_seats"]), min_value=0)
        if seats is None:
            return jsonify({"error": "Vacant seats must be 0 or more."}), 400
        updates["vacant_seats"] = seats
    if "lat" in data:
        updates["lat"] = parse_lat_lng(str(data["lat"] or ""), minimum=-90, maximum=90)
    if "lng" in data:
        updates["lng"] = parse_lat_lng(str(data["lng"] or ""), minimum=-180, maximum=180)
    if "approval_status" in data and data["approval_status"] in {"Approved", "Pending", "Rejected"}:
        updates["approval_status"] = data["approval_status"]

    db.pgs.update_one({"id": pg_id}, {"$set": updates})
    return jsonify({"message": "PG updated successfully."})


@app.patch("/api/admin/pgs/<int:pg_id>/approval")
@admin_required
def api_admin_pg_approval(pg_id: int):
    data = request.get_json() or {}
    status = str(data.get("status") or "").strip()
    note = str(data.get("note") or "").strip()
    if status not in {"Approved", "Rejected", "Pending"}:
        return jsonify({"error": "Invalid approval status."}), 400

    db = get_db()
    pg = db.pgs.find_one({"id": pg_id}, {"_id": 0})
    if not pg:
        return jsonify({"error": "PG not found."}), 404

    db.pgs.update_one(
        {"id": pg_id},
        {"$set": {"approval_status": status, "admin_note": note, "updated_at": utc_now_str()}},
    )
    if pg.get("owner_id") is not None:
        msg_body = f"Your PG listing '{pg['name']}' has been marked as {status} by the Admin."
        if note:
            msg_body = f"{msg_body} Note: {note}"
        db.direct_messages.insert_one({
            "id": get_next_sequence(db, "direct_messages"),
            "sender_id": int(g.user["id"]),
            "receiver_id": int(pg["owner_id"]),
            "sender_role": "Admin",
            "receiver_role": "Owner",
            "subject": f"PG Listing {status}: {pg['name']}",
            "body": msg_body,
            "is_read": False,
            "is_announcement": False,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "read_at": "",
        })
    return jsonify({"message": f"PG status updated to {status}."})


@app.delete("/api/admin/pgs/<int:pg_id>")
@admin_required
def api_admin_delete_pg(pg_id: int):
    db = get_db()
    pg = db.pgs.find_one({"id": pg_id}, {"_id": 0, "id": 1, "image_urls": 1})
    if not pg:
        return jsonify({"error": "PG not found."}), 404

    for image_path in parse_image_urls(pg.get("image_urls")):
        remove_uploaded_file(image_path)
    enrollment_ids = [int(e["id"]) for e in db.enrollments.find({"pg_id": pg_id}, {"_id": 0, "id": 1})]
    if enrollment_ids:
        db.owner_messages.delete_many({"enrollment_id": {"$in": enrollment_ids}})
    db.enrollments.delete_many({"pg_id": pg_id})
    db.enrollment_requests.delete_many({"pg_id": pg_id})
    db.pg_resources.delete_many({"pg_id": pg_id})
    db.pgs.delete_one({"id": pg_id})
    return jsonify({"message": "PG and its associated records removed."})


@app.get("/api/admin/pgs/<int:pg_id>/students")
@admin_required
def api_admin_pg_students(pg_id: int):
    db = get_db()
    rows = list(db.enrollments.find({"pg_id": pg_id, "active": 1}, {"_id": 0}).sort("id", DESCENDING))
    return jsonify({"students": rows})


@app.get("/api/admin/students")
@admin_required
def api_admin_list_students():
    db = get_db()
    q = request.args.get("q", "").strip()
    mongo_query: dict[str, Any] = {"role": "Student"}
    if q:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        mongo_query["$or"] = [{"name": pattern}, {"email": pattern}, {"extra": pattern}, {"contact": pattern}]

    students = list(db.users.find(mongo_query, {"_id": 0, "password_hash": 0}).sort("id", DESCENDING))
    result = []
    for student in students:
        enrollment = get_active_enrollment_for_student(int(student["id"]))
        student["is_blocked"] = bool(student.get("is_blocked"))
        student["enrolled_pg_name"] = enrollment["pg_name"] if enrollment else ""
        student["enrolled_pg_city"] = enrollment["pg_city"] if enrollment else ""
        student["complaint_count"] = int(db.complaints.count_documents({"user_id": student["id"]}))
        result.append(student)
    return jsonify({"students": result})


@app.put("/api/admin/students/<int:student_id>")
@admin_required
def api_admin_update_student(student_id: int):
    db = get_db()
    student = db.users.find_one({"id": student_id, "role": "Student"}, {"_id": 0})
    if not student:
        return jsonify({"error": "Student not found."}), 404

    data = request.get_json() or {}
    updates: dict[str, Any] = {}
    for field in ("name", "contact", "gender", "extra"):
        if field in data:
            updates[field] = str(data.get(field) or "").strip()
    if updates.get("contact") and not is_digits_10(updates["contact"]):
        return jsonify({"error": "Contact number must be 10 digits."}), 400
    if updates:
        db.users.update_one({"id": student_id, "role": "Student"}, {"$set": updates})
    return jsonify({"message": "Student updated successfully."})


@app.patch("/api/admin/students/<int:student_id>/block")
@admin_required
def api_admin_block_student(student_id: int):
    data = request.get_json() or {}
    blocked = bool(data.get("is_blocked"))
    db = get_db()
    result = db.users.update_one(
        {"id": student_id, "role": "Student"},
        {"$set": {"is_blocked": blocked}},
    )
    if result.matched_count == 0:
        return jsonify({"error": "Student not found."}), 404
    return jsonify({"message": f"Student account {'blocked' if blocked else 'unblocked'}."})


@app.delete("/api/admin/students/<int:student_id>")
@admin_required
def api_admin_delete_student(student_id: int):
    db = get_db()
    student = db.users.find_one({"id": student_id, "role": "Student"}, {"_id": 0})
    if not student:
        return jsonify({"error": "Student not found."}), 404

    active_enrollments = list(db.enrollments.find({"student_id": student_id, "active": 1}, {"_id": 0}))
    for e in active_enrollments:
        db.pgs.update_one({"id": e["pg_id"]}, {"$inc": {"vacant_seats": 1}, "$set": {"updated_at": utc_now_str()}})
    enrollment_ids = [int(e["id"]) for e in db.enrollments.find({"student_id": student_id}, {"_id": 0, "id": 1})]
    if enrollment_ids:
        db.owner_messages.delete_many({"enrollment_id": {"$in": enrollment_ids}})
    db.enrollments.delete_many({"student_id": student_id})
    db.enrollment_requests.delete_many({"student_id": student_id})
    db.complaints.delete_many({"user_id": student_id})
    db.direct_messages.delete_many({"$or": [{"sender_id": student_id}, {"receiver_id": student_id}]})
    db.users.delete_one({"id": student_id, "role": "Student"})
    return jsonify({"message": "Student account removed."})


@app.get("/api/admin/students/<int:student_id>/complaints")
@admin_required
def api_admin_student_complaints(student_id: int):
    db = get_db()
    rows = list(db.complaints.find({"user_id": student_id}, {"_id": 0}).sort("id", DESCENDING))
    return jsonify({"complaints": rows})


@app.get("/api/admin/owners")
@admin_required
def api_admin_list_owners():
    db = get_db()
    q = request.args.get("q", "").strip()
    mongo_query: dict[str, Any] = {"role": "Owner"}
    if q:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        mongo_query["$or"] = [{"name": pattern}, {"email": pattern}, {"contact": pattern}]
    owners = list(db.users.find(mongo_query, {"_id": 0, "password_hash": 0}).sort("id", DESCENDING))
    for owner in owners:
        owner["is_blocked"] = bool(owner.get("is_blocked"))
        owner["pg_count"] = int(db.pgs.count_documents({"owner_id": owner["id"]}))
    return jsonify({"owners": owners})


@app.patch("/api/admin/owners/<int:owner_id>/block")
@admin_required
def api_admin_block_owner(owner_id: int):
    data = request.get_json() or {}
    blocked = bool(data.get("is_blocked"))
    db = get_db()
    result = db.users.update_one({"id": owner_id, "role": "Owner"}, {"$set": {"is_blocked": blocked}})
    if result.matched_count == 0:
        return jsonify({"error": "PG owner not found."}), 404
    return jsonify({"message": f"PG owner account {'blocked' if blocked else 'unblocked'}."})


@app.delete("/api/admin/owners/<int:owner_id>")
@admin_required
def api_admin_delete_owner(owner_id: int):
    db = get_db()
    owner = db.users.find_one({"id": owner_id, "role": "Owner"}, {"_id": 0})
    if not owner:
        return jsonify({"error": "PG owner not found."}), 404
    db.pgs.update_many({"owner_id": owner_id}, {"$set": {"owner_id": None}})
    db.direct_messages.delete_many({"$or": [{"sender_id": owner_id}, {"receiver_id": owner_id}]})
    db.users.delete_one({"id": owner_id, "role": "Owner"})
    return jsonify({"message": "PG owner account removed (associated PGs kept unassigned)."})


@app.get("/api/admin/resources")
@admin_required
def api_admin_list_resources():
    db = get_db()
    pg_id = request.args.get("pg_id", type=int)
    category = request.args.get("category", "").strip()
    q = request.args.get("q", "").strip()

    mongo_query: dict[str, Any] = {}
    if pg_id:
        mongo_query["pg_id"] = pg_id
    if category:
        mongo_query["category"] = category
    if q:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        mongo_query["$or"] = [{"name": pattern}, {"address": pattern}, {"category": pattern}]

    rows = list(db.pg_resources.find(mongo_query, {"_id": 0}).sort("id", DESCENDING))
    pg_ids = {int(r["pg_id"]) for r in rows if r.get("pg_id") is not None}
    pg_names = {}
    if pg_ids:
        for p in db.pgs.find({"id": {"$in": list(pg_ids)}}, {"_id": 0, "id": 1, "name": 1, "city": 1}):
            pg_names[int(p["id"])] = f"{p['name']} ({p['city']})"
    for r in rows:
        r["pg_label"] = pg_names.get(int(r["pg_id"]), f"PG #{r['pg_id']}")
    return jsonify({"resources": rows, "categories": ADMIN_RESOURCE_CATEGORIES})


def extract_lat_lng_from_url(url: str) -> tuple[float | None, float | None]:
    if not url:
        return None, None
    match = re.search(r"(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)", url)
    if not match:
        return None, None
    lat = parse_lat_lng(match.group(1), minimum=-90, maximum=90)
    lng = parse_lat_lng(match.group(2), minimum=-180, maximum=180)
    if lat is not None and lng is not None:
        return lat, lng
    return None, None


@app.post("/api/admin/resources")
@admin_required
def api_admin_create_resource():
    data = request.get_json() or {}
    pg_id = parse_int(str(data.get("pg_id") or ""), min_value=1)
    name = str(data.get("name") or "").strip()
    category = str(data.get("category") or "").strip()
    address = str(data.get("address") or "").strip()
    distance = str(data.get("distance") or "").strip()
    contact = str(data.get("contact") or "").strip()
    maps_url = str(data.get("maps_url") or "").strip()
    description = str(data.get("description") or "").strip()
    lat = parse_lat_lng(str(data.get("lat") if data.get("lat") is not None else ""), minimum=-90, maximum=90)
    lng = parse_lat_lng(str(data.get("lng") if data.get("lng") is not None else ""), minimum=-180, maximum=180)
    if (lat is None or lng is None) and maps_url:
        lat, lng = extract_lat_lng_from_url(maps_url)
    if lat is not None and lng is not None and not maps_url:
        maps_url = f"https://www.google.com/maps?q={lat},{lng}"

    if not pg_id or not all([name, category, address, distance]):
        return jsonify({"error": "PG, name, category, address, and distance are required."}), 400
    if contact and not is_digits_10(contact):
        return jsonify({"error": "Contact number must be exactly 10 digits."}), 400
    if category not in ADMIN_RESOURCE_CATEGORIES:
        return jsonify({"error": "Invalid resource category."}), 400

    db = get_db()
    if not db.pgs.find_one({"id": pg_id}, {"_id": 1}):
        return jsonify({"error": "Selected PG does not exist."}), 404

    now = utc_now_str()
    doc = {
        "id": get_next_sequence(db, "pg_resources"),
        "pg_id": pg_id,
        "name": name,
        "category": category,
        "address": address,
        "distance": distance,
        "contact": contact,
        "maps_url": maps_url,
        "lat": lat,
        "lng": lng,
        "description": description,
        "created_at": now,
        "updated_at": now,
    }
    db.pg_resources.insert_one(doc)
    return jsonify({"message": "Nearby resource added.", "resource": clean_doc(doc)}), 201


@app.put("/api/admin/resources/<int:resource_id>")
@admin_required
def api_admin_update_resource(resource_id: int):
    db = get_db()
    existing = db.pg_resources.find_one({"id": resource_id}, {"_id": 0})
    if not existing:
        return jsonify({"error": "Resource not found."}), 404

    data = request.get_json() or {}
    updates: dict[str, Any] = {"updated_at": utc_now_str()}
    if "pg_id" in data:
        pg_id = parse_int(str(data["pg_id"]), min_value=1)
        if not pg_id or not db.pgs.find_one({"id": pg_id}, {"_id": 1}):
            return jsonify({"error": "Selected PG does not exist."}), 404
        updates["pg_id"] = pg_id
    if "category" in data:
        if data["category"] not in ADMIN_RESOURCE_CATEGORIES:
            return jsonify({"error": "Invalid resource category."}), 400
        updates["category"] = data["category"]
    for field in ("name", "address", "distance", "contact", "maps_url", "description"):
        if field in data:
            val = str(data.get(field) or "").strip()
            if field == "contact" and val and not is_digits_10(val):
                return jsonify({"error": "Contact number must be exactly 10 digits."}), 400
            updates[field] = val
    if "lat" in data:
        updates["lat"] = parse_lat_lng(str(data["lat"] if data["lat"] is not None else ""), minimum=-90, maximum=90)
    if "lng" in data:
        updates["lng"] = parse_lat_lng(str(data["lng"] if data["lng"] is not None else ""), minimum=-180, maximum=180)
    eff_lat = updates.get("lat", existing.get("lat"))
    eff_lng = updates.get("lng", existing.get("lng"))
    eff_url = updates.get("maps_url", existing.get("maps_url", ""))
    if (eff_lat is None or eff_lng is None) and eff_url:
        ext_lat, ext_lng = extract_lat_lng_from_url(eff_url)
        if ext_lat is not None and ext_lng is not None:
            updates["lat"] = ext_lat
            updates["lng"] = ext_lng
    elif eff_lat is not None and eff_lng is not None and not eff_url:
        updates["maps_url"] = f"https://www.google.com/maps?q={eff_lat},{eff_lng}"

    db.pg_resources.update_one({"id": resource_id}, {"$set": updates})
    return jsonify({"message": "Nearby resource updated."})


@app.delete("/api/admin/resources/<int:resource_id>")
@admin_required
def api_admin_delete_resource(resource_id: int):
    db = get_db()
    result = db.pg_resources.delete_one({"id": resource_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Resource not found."}), 404
    return jsonify({"message": "Nearby resource deleted."})


@app.get("/api/admin/users")
@admin_required
def api_admin_list_users_for_messaging():
    db = get_db()
    q = request.args.get("q", "").strip()
    mongo_query: dict[str, Any] = {"role": {"$in": ["Student", "Owner"]}}
    if q:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        mongo_query["$or"] = [{"name": pattern}, {"email": pattern}]
    users = list(db.users.find(mongo_query, {"_id": 0, "password_hash": 0}).sort("id", DESCENDING))
    for u in users:
        unread = db.direct_messages.count_documents(
            {"sender_id": u["id"], "receiver_id": int(g.user["id"]), "is_read": False}
        )
        u["unread_from_user"] = int(unread)
    return jsonify({"users": users})


@app.get("/api/admin/messages/<int:user_id>")
@admin_required
def api_admin_get_conversation(user_id: int):
    db = get_db()
    admin_id = int(g.user["id"])
    messages = list(
        db.direct_messages.find(
            {
                "$or": [
                    {"sender_id": admin_id, "receiver_id": user_id},
                    {"sender_id": user_id, "receiver_id": admin_id},
                ]
            },
            {"_id": 0},
        ).sort("id", ASCENDING)
    )
    return jsonify({"messages": messages})


@app.patch("/api/admin/messages/<int:user_id>/read")
@admin_required
def api_admin_mark_conversation_read(user_id: int):
    db = get_db()
    admin_id = int(g.user["id"])
    db.direct_messages.update_many(
        {"sender_id": user_id, "receiver_id": admin_id, "is_read": False},
        {"$set": {"is_read": True, "read_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}},
    )
    return jsonify({"ok": True})


@app.post("/api/admin/messages")
@admin_required
def api_admin_send_message():
    data = request.get_json() or {}
    receiver_id = parse_int(str(data.get("receiver_id") or ""), min_value=1)
    subject = str(data.get("subject") or "").strip()
    body = str(data.get("body") or "").strip()
    is_announcement = bool(data.get("is_announcement"))

    if not receiver_id or not body:
        return jsonify({"error": "Recipient and message body are required."}), 400

    db = get_db()
    receiver = db.users.find_one({"id": receiver_id, "role": {"$in": ["Student", "Owner"]}}, {"_id": 0})
    if not receiver:
        return jsonify({"error": "Recipient user not found."}), 404

    doc = {
        "id": get_next_sequence(db, "direct_messages"),
        "sender_id": int(g.user["id"]),
        "receiver_id": receiver_id,
        "sender_role": "Admin",
        "receiver_role": receiver["role"],
        "subject": subject or ("Announcement" if is_announcement else "Message from Admin"),
        "body": body,
        "is_read": False,
        "is_announcement": is_announcement,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "read_at": "",
    }
    db.direct_messages.insert_one(doc)
    return jsonify({"message": f"Message sent to {receiver['name']}.", "data": clean_doc(doc)}), 201


@app.get("/api/admin/complaints")
@admin_required
def api_admin_list_complaints():
    db = get_db()
    status = request.args.get("status", "").strip()
    ctype = request.args.get("type", "").strip()
    mongo_query: dict[str, Any] = {}
    if status in {"Pending", "In Progress", "Resolved"}:
        mongo_query["status"] = status
    if ctype in {"Complaint", "Feedback"}:
        mongo_query["type"] = ctype
    rows = list(db.complaints.find(mongo_query, {"_id": 0}).sort("id", DESCENDING))
    return jsonify({"complaints": rows})


@app.patch("/api/admin/complaints/<int:complaint_id>/status")
@admin_required
def api_admin_update_complaint(complaint_id: int):
    data = request.get_json() or {}
    status = str(data.get("status") or "").strip()
    response_note = str(data.get("response") or "").strip()
    if status not in {"Pending", "In Progress", "Resolved"}:
        return jsonify({"error": "Invalid complaint status."}), 400

    db = get_db()
    complaint = db.complaints.find_one({"id": complaint_id}, {"_id": 0})
    if not complaint:
        return jsonify({"error": "Complaint not found."}), 404

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.complaints.update_one(
        {"id": complaint_id},
        {"$set": {"status": status, "owner_note": response_note, "updated_at": now}},
    )

    if complaint.get("user_id") is not None:
        user_doc = db.users.find_one({"id": int(complaint["user_id"])}, {"_id": 0, "role": 1})
        if user_doc:
            msg_body = f"Update on your {complaint.get('type', 'Complaint')} (#{complaint_id}): status is now {status}."
            if response_note:
                msg_body = f"{msg_body} Response: {response_note}"
            db.direct_messages.insert_one({
                "id": get_next_sequence(db, "direct_messages"),
                "sender_id": int(g.user["id"]),
                "receiver_id": int(complaint["user_id"]),
                "sender_role": "Admin",
                "receiver_role": user_doc["role"],
                "subject": f"{complaint.get('type', 'Complaint')} Update ({status})",
                "body": msg_body,
                "is_read": False,
                "is_announcement": False,
                "created_at": now,
                "read_at": "",
            })

    return jsonify({"message": "Complaint updated and user notified."})


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


def bootstrap() -> None:
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        init_db()
        seed_default_pgs()
        ensure_admin_user()


bootstrap()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)