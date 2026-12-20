from __future__ import annotations
import json
import os
import re
import uuid
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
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

CITY_RESOURCES = [
    {"city": "Nagpur", "name": "Mess & Food"},
    {"city": "Nagpur", "name": "Laundry Service"},
    {"city": "Nagpur", "name": "Medical Store"},
    {"city": "Nagpur", "name": "Transport"},
    {"city": "Nagpur", "name": "Shops"},
    {"city": "Nagpur", "name": "Study Centers"},
    {"city": "Pune", "name": "Mess & Food"},
    {"city": "Pune", "name": "Library"},
    {"city": "Pune", "name": "Food Delivery"},
    {"city": "Pune", "name": "Gym"},
    {"city": "Pune", "name": "Transport"},
    {"city": "Pune", "name": "Shops"},
    {"city": "Pune", "name": "Study Centers"},
]

RESOURCE_TYPES = {
    "Mess & Food": {
        "icon": "🍽️",
        "description": "Affordable and convenient meal services near your PG.",
        "distance": "0.5-2 km",
    },
    "Laundry": {
        "icon": "🧺",
        "description": "Professional laundry and washing services for your clothes.",
        "distance": "0.3-1.5 km",
    },
    "Medical": {
        "icon": "🏥",
        "description": "Hospitals, clinics, pharmacies, and medical stores nearby.",
        "distance": "1-3 km",
    },
    "Shops": {
        "icon": "🛒",
        "description": "Daily necessity shops and grocery stores nearby.",
        "distance": "0.2-1 km",
    },
    "Transport": {
        "icon": "🚍",
        "description": "Bus stops, metro stations, and public transport options.",
        "distance": "0.5-2 km",
    },
    "Study Centers": {
        "icon": "📚",
        "description": "Libraries and study centers for academic support.",
        "distance": "0.5-2.5 km",
    },
    "Gym": {
        "icon": "🏋️",
        "description": "Fitness centers and gyms to support a healthy student routine.",
        "distance": "0.5-2 km",
    },
}

RESOURCE_PROVIDERS = {
    "Mess & Food": [
        {"name": "Campus Mess", "distance": "0.5 km", "address": "Near Gate 1", "number": "9876543210"},
        {"name": "Food Express Delivery", "distance": "1 km", "address": "Main Road", "number": "9876543211"},
        {"name": "Healthy Bites", "distance": "1.5 km", "address": "Market Street", "number": "9876543212"},
    ],
    "Laundry": [
        {"name": "Quick Wash Laundry", "distance": "0.3 km", "address": "Behind PG", "number": "9876543213"},
        {"name": "Fresh & Clean", "distance": "0.8 km", "address": "Market Area", "number": "9876543214"},
        {"name": "Express Laundry", "distance": "1.5 km", "address": "Main Road", "number": "9876543215"},
    ],
    "Medical": [
        {"name": "City Hospital", "distance": "1.2 km", "address": "Highway Road", "number": "9876543216"},
        {"name": "MediCare Clinic", "distance": "1.8 km", "address": "Downtown", "number": "9876543217"},
        {"name": "24/7 Pharmacy", "distance": "2.5 km", "address": "Shopping Center", "number": "9876543218"},
    ],
    "Shops": [
        {"name": "General Store", "distance": "0.2 km", "address": "Next to PG", "number": "9876543219"},
        {"name": "Supermarket Plus", "distance": "0.7 km", "address": "Market Street", "number": "9876543220"},
        {"name": "Daily Essentials", "distance": "1 km", "address": "Main Bazar", "number": "9876543221"},
    ],
    "Transport": [
        {"name": "Bus Stop A", "distance": "0.5 km", "address": "Main Gate", "number": "9876543222"},
        {"name": "Auto Stand", "distance": "0.8 km", "address": "Market Area", "number": "9876543223"},
        {"name": "Metro Station", "distance": "2 km", "address": "City Center", "number": "9876543224"},
    ],
    "Study Centers": [
        {"name": "City Library", "distance": "0.5 km", "address": "Downtown", "number": "9876543225"},
        {"name": "Tech Academy", "distance": "1.2 km", "address": "Education Complex", "number": "9876543226"},
        {"name": "Study Hub", "distance": "1.8 km", "address": "Market Street", "number": "9876543227"},
    ],
    "Gym": [
        {"name": "FitZone Gym", "distance": "0.6 km", "address": "College Road", "number": "9876543228"},
        {"name": "PowerHouse Fitness", "distance": "1.1 km", "address": "Main Square", "number": "9876543229"},
        {"name": "Active Life Gym", "distance": "1.9 km", "address": "City Center", "number": "9876543230"},
    ],
}

RESOURCE_PROVIDERS_BY_CITY = {
    "Nagpur": {
        "Mess & Food": [
            {"name": "Nandan Mess", "distance": "0.4 km", "address": "Dharampeth", "number": "9890001101"},
            {"name": "Student Tiffin Corner", "distance": "0.9 km", "address": "Sitabuldi", "number": "9890001102"},
            {"name": "Home Meal Box", "distance": "1.4 km", "address": "Laxmi Nagar", "number": "9890001103"},
        ],
        "Laundry": [
            {"name": "Sparkle Laundry", "distance": "0.3 km", "address": "Near College Square", "number": "9890001104"},
            {"name": "Wash Buddy", "distance": "0.8 km", "address": "Ramdaspeth", "number": "9890001105"},
            {"name": "Quick Press", "distance": "1.2 km", "address": "Shankar Nagar", "number": "9890001106"},
        ],
        "Medical": [
            {"name": "Orange City Clinic", "distance": "1.1 km", "address": "Civil Lines", "number": "9890001107"},
            {"name": "CarePlus Pharmacy", "distance": "1.7 km", "address": "Wardhaman Nagar", "number": "9890001108"},
            {"name": "Metro MultiCare", "distance": "2.4 km", "address": "Medical Square", "number": "9890001109"},
        ],
        "Shops": [
            {"name": "Daily Basket", "distance": "0.2 km", "address": "Near PG Lane", "number": "9890001110"},
            {"name": "Smart Mart", "distance": "0.7 km", "address": "Dharampeth", "number": "9890001111"},
            {"name": "City Needs", "distance": "1.1 km", "address": "Gokulpeth", "number": "9890001112"},
        ],
        "Transport": [
            {"name": "Laxmi Nagar Bus Stop", "distance": "0.5 km", "address": "Ring Road", "number": "9890001113"},
            {"name": "Auto Point", "distance": "0.9 km", "address": "College Chowk", "number": "9890001114"},
            {"name": "Subhan Nagar Metro Link", "distance": "1.8 km", "address": "Main Corridor", "number": "9890001115"},
        ],
        "Study Centers": [
            {"name": "Nagpur Reading Hall", "distance": "0.6 km", "address": "Ramdaspeth", "number": "9890001116"},
            {"name": "Aspire Study Zone", "distance": "1.3 km", "address": "Bajaj Nagar", "number": "9890001117"},
            {"name": "Focused Library", "distance": "1.9 km", "address": "Pratap Nagar", "number": "9890001118"},
        ],
    },
    "Pune": {
        "Mess & Food": [
            {"name": "FC Road Mess", "distance": "0.5 km", "address": "Fergusson College Road", "number": "9890001201"},
            {"name": "Pune Tiffin Works", "distance": "1 km", "address": "Shivajinagar", "number": "9890001202"},
            {"name": "NutriMeal Hub", "distance": "1.6 km", "address": "Deccan", "number": "9890001203"},
        ],
        "Gym": [
            {"name": "Urban Lift Gym", "distance": "0.6 km", "address": "Karve Nagar", "number": "9890001204"},
            {"name": "Core Fitness Studio", "distance": "1.2 km", "address": "Kothrud", "number": "9890001205"},
            {"name": "Pulse Strength Club", "distance": "1.9 km", "address": "Aundh", "number": "9890001206"},
        ],
        "Shops": [
            {"name": "Quick Pick Store", "distance": "0.3 km", "address": "JM Road", "number": "9890001207"},
            {"name": "Pune Fresh Mart", "distance": "0.8 km", "address": "Baner", "number": "9890001208"},
            {"name": "Essentials Point", "distance": "1.1 km", "address": "Wakad", "number": "9890001209"},
        ],
        "Transport": [
            {"name": "PMC Bus Hub", "distance": "0.6 km", "address": "Shivajinagar", "number": "9890001210"},
            {"name": "Metro Entry Gate", "distance": "1.1 km", "address": "Civil Court", "number": "9890001211"},
            {"name": "Shared Cab Point", "distance": "1.7 km", "address": "Hinjewadi Connector", "number": "9890001212"},
        ],
        "Study Centers": [
            {"name": "Pune Central Library", "distance": "0.7 km", "address": "Model Colony", "number": "9890001213"},
            {"name": "Exam Prep Studio", "distance": "1.4 km", "address": "Koregaon Park", "number": "9890001214"},
            {"name": "Night Study Cafe", "distance": "2 km", "address": "Viman Nagar", "number": "9890001215"},
        ],
    },
}

STUDENT_HELP_SERVICES = {
    "Complaints": {
        "icon": "📝",
        "title": "Complaints & Feedback",
        "subtitle": "Raise Issues and Share Feedback",
        "description": "Raise complaints and share feedback to improve the student experience.",
        "benefits": [
            "Easy complaint registration",
            "Quick issue resolution",
            "Transparent complaint tracking",
            "Feedback for improvement",
            "Student support team",
            "Regular follow-ups",
        ],
        "cta": "Raise a Complaint",
        "cta_link": "/complaints",
    },
    "Emergency": {
        "icon": "🚨",
        "title": "Emergency Services",
        "subtitle": "24/7 Emergency Support",
        "description": "Access emergency support and nearby medical help when you need it most.",
        "benefits": [
            "24/7 emergency support",
            "Quick response time",
            "Medical emergency contacts",
            "Safety assistance",
            "Student helpline",
            "Crisis support",
        ],
        "cta": "Access Emergency Services",
        "cta_link": "/emergency",
    },
    "Affordable": {
        "icon": "💰",
        "title": "Affordable PGs",
        "subtitle": "Budget-Friendly Accommodation",
        "description": "Find verified, budget-friendly PGs with transparent pricing.",
        "benefits": [
            "Verified pricing with no hidden charges",
            "Compare PGs by budget",
            "Flexible payment options",
            "Transparent rent details",
            "Best value for money",
            "Student-friendly plans",
        ],
        "cta": "Explore Affordable PGs",
        "cta_link": "/affordable",
    },
    "Safe": {
        "icon": "🛡️",
        "title": "Safe & Secure",
        "subtitle": "Verified & Secure Accommodations",
        "description": "Live in verified and secure PGs with safety-first infrastructure.",
        "benefits": [
            "Verified owners and properties",
            "CCTV surveillance",
            "Secure entry systems",
            "Safe localities",
            "Routine safety checks",
            "Emergency contacts",
        ],
        "cta": "View Safe PGs",
        "cta_link": "/safe-secure",
    },
    "Nearby": {
        "icon": "📍",
        "title": "Nearby Essentials",
        "subtitle": "Essential Services Near Your PG",
        "description": "Find all daily essentials close to your enrolled PG location.",
        "benefits": [
            "Mess and food options",
            "Laundry nearby",
            "Medical stores",
            "Libraries and study centers",
            "Public transport access",
            "Grocery and daily needs",
        ],
        "cta": "View Resources",
        "cta_link": "/resources",
    },
    "Communication": {
        "icon": "📞",
        "title": "Easy Communication",
        "subtitle": "Direct Contact with PG Owners",
        "description": "Communicate directly with PG owners with no middlemen.",
        "benefits": [
            "Direct owner contact",
            "No broker dependency",
            "Faster responses",
            "Transparent discussions",
            "Clear expectations",
            "Trust-based communication",
        ],
        "cta": "Contact PG Owners",
        "cta_link": "/easy-communication",
    },
}

HOSPITALS_BY_CITY = {
    "Nagpur": [
        {
            "name": "Max Super Specialty Hospital",
            "distance": "1.5 km",
            "address": "Medical City, Nagpur",
            "phone": "0712-4111111",
            "services": "Emergency, ICU, Trauma Center, Surgery",
        },
        {
            "name": "Vedanta Hospital",
            "distance": "2 km",
            "address": "New Nagpur",
            "phone": "0712-3200100",
            "services": "General Medicine, Surgery, Pediatrics, Cardiology",
        },
        {
            "name": "Dhanvantari Hospital",
            "distance": "1.2 km",
            "address": "Ramdaspeth",
            "phone": "0712-6151515",
            "services": "24/7 Emergency, Orthopedics, General Ward",
        },
        {
            "name": "Apollo Hospitals",
            "distance": "2.5 km",
            "address": "South Nagpur",
            "phone": "0712-2500500",
            "services": "Multi-specialty, Trauma, Neurology, Oncology",
        },
    ],
    "Pune": [
        {
            "name": "Ruby Hall Clinic",
            "distance": "1.8 km",
            "address": "Pune Central",
            "phone": "020-66455555",
            "services": "Emergency, ICU, Trauma Center, Surgery",
        },
        {
            "name": "Apollo Hospitals Pune",
            "distance": "2.2 km",
            "address": "Bannerghatta Road",
            "phone": "020-26611111",
            "services": "Multi-specialty, Emergency, Cardiology",
        },
        {
            "name": "Sahyadri Hospital",
            "distance": "2.5 km",
            "address": "Karve Road",
            "phone": "020-41222222",
            "services": "Critical Care, Neurology, ICU",
        },
        {
            "name": "Dinanath Hospital",
            "distance": "1.6 km",
            "address": "Near Station",
            "phone": "020-24441111",
            "services": "General Hospital, Emergency, OPD Services",
        },
    ],
}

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


def utc_now_str() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def generate_reset_token(email: str) -> str:
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    return serializer.dumps(email, salt="password-reset-salt")


def verify_reset_token(token: str, expiration: int = 3600) -> str | None:
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    try:
        email = serializer.loads(token, salt="password-reset-salt", max_age=expiration)
        return email
    except (SignatureExpired, BadSignature):
        return None


def send_reset_email(to_email: str, reset_url: str) -> None:
    # In a real application, you would configure SMTP credentials here.
    # For now, we mock the email by printing it to the console.
    print(f"\n--- MOCK EMAIL TO: {to_email} ---")
    print(f"Subject: PG Buddy - Password Reset Request")
    print(f"Click the link below to reset your password:\n{reset_url}")
    print("----------------------------------\n")


def init_db() -> None:
    db = get_db()
    db.users.create_index([("id", ASCENDING)], unique=True)
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.pgs.create_index([("id", ASCENDING)], unique=True)
    db.pgs.create_index([("owner_id", ASCENDING)])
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
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

    for upload in files:
        if not upload or not getattr(upload, "filename", ""):
            continue
        if len(saved) >= MAX_IMAGE_COUNT:
            break

        filename = secure_filename(upload.filename)
        if not filename or not allowed_file(filename):
            raise ValueError("Only png, jpg, jpeg, gif, and webp files are supported.")

        stream = upload.stream
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(0)
        if size > MAX_IMAGE_SIZE_BYTES:
            raise ValueError("Each image must be 600 KB or smaller.")

        unique_name = f"{uuid.uuid4().hex}_{filename}"
        save_path = UPLOAD_FOLDER / unique_name
        upload.save(save_path)
        saved.append(f"uploads/{unique_name}")

    return saved


def save_uploaded_image(upload: Any, *, max_size_bytes: int) -> str:
    if not upload or not getattr(upload, "filename", ""):
        raise ValueError("Please upload a college ID image.")

    filename = secure_filename(upload.filename)
    if not filename or not allowed_file(filename):
        raise ValueError("College ID image must be png, jpg, jpeg, gif, or webp.")

    stream = upload.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size > max_size_bytes:
        raise ValueError("College ID image must be 2 MB or smaller.")

    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{filename}"
    save_path = UPLOAD_FOLDER / unique_name
    upload.save(save_path)
    return f"uploads/{unique_name}"


def remove_uploaded_file(relative_path: str) -> None:
    value = (relative_path or "").strip().replace("\\", "/")
    if not value:
        return
    if value.startswith("/"):
        value = value[1:]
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
                return redirect(url_for("profile"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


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


@app.before_request
def load_user() -> None:
    g.user = current_user()


@app.route("/")
@app.route("/index")
@app.route("/index.html")
def index():
    return render_template("index.html")


@app.route("/login")
@app.route("/login.html")
def login():
    if g.user:
        return redirect(url_for("profile"))
    return render_template("login.html")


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
    gender = request.form.get("gender", "").strip()
    extra = request.form.get("extra", "").strip()
    contact = request.form.get("contact", "").strip()

    if role not in {"Student", "Owner"}:
        flash("Select a valid role.", "error")
        return redirect(url_for("login"))

    if not all([name, email, password, gender, contact]):
        flash("Please fill all required registration fields.", "error")
        return redirect(url_for("login"))

    if "@" not in email:
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("login"))

    if len(password) < 6:
        flash("Password must be at least 6 characters.", "error")
        return redirect(url_for("login"))

    if not is_digits_10(contact):
        flash("Contact number must be exactly 10 digits.", "error")
        return redirect(url_for("login"))

    if role == "Student" and not extra:
        flash("College name is required for students.", "error")
        return redirect(url_for("login"))

    if role == "Owner" and not extra:
        extra = "PG Owner"

    db = get_db()
    if db.users.find_one({"email": email}, {"_id": 1}):
        flash("Email is already registered. Please login instead.", "error")
        return redirect(url_for("login"))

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

    flash(f"{role} account created successfully. Please login.", "success")
    return redirect(url_for("login"))


@app.post("/auth/login")
def auth_login():
    role = request.form.get("role", "").strip().title()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if role not in {"Student", "Owner"}:
        flash("Select a valid login role.", "error")
        return redirect(url_for("login"))

    db = get_db()
    user = db.users.find_one({"email": email}, {"_id": 0})

    if user is None or not check_password_hash(user["password_hash"], password):
        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    if user["role"] != role:
        flash(f"This account is registered as {user['role']}.", "error")
        return redirect(url_for("login"))

    session.clear()
    session["user_id"] = user["id"]

    if role == "Owner":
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
    email = verify_reset_token(token)
    if not email:
        flash("The password reset link is invalid or has expired.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("password", "")
        if len(new_password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("reset_password.html", token=token)

        db = get_db()
        db.users.update_one(
            {"email": email},
            {"$set": {"password_hash": generate_password_hash(new_password)}},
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
    role = data.get("role", "").strip().title()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if role not in {"Student", "Owner"}:
        return jsonify({"error": "Select a valid login role."}), 400

    db = get_db()
    user = db.users.find_one({"email": email}, {"_id": 0})

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    if user["role"] != role:
        return jsonify({"error": f"This account is registered as {user['role']}."}), 401

    session.clear()
    session["user_id"] = user["id"]

    return jsonify({
        "message": "Login successful.",
        "user": {
            "id": user["id"],
            "role": user["role"],
            "name": user["name"],
            "email": user["email"]
        }
    })


@app.get("/api/auth/me")
def api_auth_me():
    if g.user:
        return jsonify({
            "user": {
                "id": g.user["id"],
                "role": g.user["role"],
                "name": g.user["name"],
                "email": g.user["email"]
            }
        })
    return jsonify({"user": None}), 401


@app.post("/api/auth/logout")
def api_auth_logout():
    session.clear()
    return jsonify({"message": "Logged out successfully."})


@app.route("/profile")
@app.route("/profile.html")
@login_required
def profile():
    if g.user["role"] == "Owner":
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    enrollment = get_active_enrollment_for_student(g.user["id"])
    enrollment_dict: dict[str, Any] | None = None
    owner_messages: list[dict[str, Any]] = []
    latest_request: dict[str, Any] | None = None
    student_notifications: list[dict[str, str]] = []
    student_notifications_seen_at = str(g.user.get("student_notifications_seen_at") or "").strip()

    if enrollment is not None:
        enrollment_dict = dict(enrollment)
        enrollment_dict["pg_image_urls"] = parse_image_urls(enrollment_dict.get("pg_image_urls"))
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
                {"student_id": g.user["id"]},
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

    return render_template(
        "profile.html",
        user=g.user,
        enrollment=enrollment_dict,
        owner_messages=owner_messages,
        latest_request=latest_request,
        student_notifications=student_notifications,
        student_notification_count=sum(
            1
            for item in student_notifications
            if not student_notifications_seen_at or str(item.get("time") or "") > student_notifications_seen_at
        ),
        student_updates_token=get_student_updates_token(g.user["id"]),
    )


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

    db = get_db()
    db.users.update_one(
        {"id": g.user["id"], "role": "Student"},
        {
            "$set": {
                "name": profile_data["name"],
                "contact": profile_data["contact"],
                "gender": profile_data["gender"],
                "extra": profile_data["extra"],
            }
        },
    )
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


def search_pgs(query: str) -> list[dict[str, Any]]:
    if not query:
        return []

    db = get_db()
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    mongo_query: dict[str, Any] = {"$or": [{"area": pattern}, {"city": pattern}]}

    if g.user and g.user["role"] == "Student":
        student_gender = (g.user.get("gender") or "").strip().lower()
        if student_gender in {"male", "female"}:
            mongo_query["gender"] = re.compile(rf"^{re.escape(student_gender)}$", re.IGNORECASE)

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
    pgs = search_pgs(query)
    return jsonify({"pgs": pgs, "query": query})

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

    return render_template("pg_details.html", pg=pg)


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
@login_required
@role_required("Owner")
def owner_dashboard():
    db = get_db()
    edit_pg_id = request.args.get("edit_pg_id", type=int)
    edit_pg = None

    if edit_pg_id:
        row = clean_doc(db.pgs.find_one({"id": edit_pg_id, "owner_id": g.user["id"]}, {"_id": 0}))
        if row:
            edit_pg = pg_row_to_dict(row)

    owner_pgs = get_owner_pgs_with_students(g.user["id"])
    complaint_notifications = get_owner_complaint_notifications(g.user["id"])
    notification_badge_count = sum(
        1
        for item in complaint_notifications
        if (item.get("type") or "").strip().lower() == "complaint"
        and (item.get("status") or "").strip().lower() != "resolved"
    )

    owner_pg_ids = [int(pg["id"]) for pg in owner_pgs]
    pending_enrollments_count = (
        int(db.enrollment_requests.count_documents({"pg_id": {"$in": owner_pg_ids}, "status": "Pending"}))
        if owner_pg_ids
        else 0
    )

    return render_template(
        "owner_dashboard.html",
        owner=g.user,
        owner_pgs=owner_pgs,
        edit_pg=edit_pg,
        complaint_notifications=complaint_notifications,
        notification_badge_count=notification_badge_count,
        pending_enrollments_count=pending_enrollments_count,
        owner_updates_token=get_owner_updates_token(g.user["id"]),
    )


@app.post("/owner/profile/update")
@login_required
@role_required("Owner")
def update_owner_profile():
    profile_data, error = validate_owner_profile_form()  # type: ignore
    if error:
        flash(error, "error")
        return redirect(url_for("owner_dashboard"))
    if profile_data is None:
        flash("Unable to update profile. Please try again.", "error")
        return redirect(url_for("owner_dashboard"))

    db = get_db()
    db.users.update_one(
        {"id": g.user["id"], "role": "Owner"},
        {"$set": {"name": profile_data["name"], "contact": profile_data["contact"]}},
    )
    flash("Profile updated successfully.", "success")
    return redirect(url_for("owner_dashboard"))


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


@app.route("/resources")
@app.route("/resources.html")
def resources():
    resource_types: list[str] = []
    enrolled_pg = None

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
            resource_types = found_types

    return render_template("resources.html", resource_types=resource_types, enrolled_pg=enrolled_pg)


@app.route("/resource-details")
@app.route("/resource-details.html")
@login_required
@role_required("Student")
def resource_details():
    resource_type = request.args.get("type", "").strip()
    config = RESOURCE_TYPES.get(resource_type)
    if config is None:
        flash("Resource type not found.", "error")
        return redirect(url_for("resources"))

    enrollment = get_active_enrollment_for_student(g.user["id"])
    if enrollment is None:
        flash("Please enroll in a PG first to view resource details.", "error")
        return redirect(url_for("resources"))

    providers, providers_city = get_resource_providers(enrollment["pg_city"], resource_type)
    return render_template(
        "resource_details.html",
        resource_type=resource_type,
        config=config,
        providers=providers,
        providers_city=providers_city,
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

    city = (enrollment["pg_city"] or "").strip()
    city_key = ""
    for known_city in HOSPITALS_BY_CITY:
        if known_city.lower() == city.lower():
            city_key = known_city
            break
    hospitals = HOSPITALS_BY_CITY.get(city_key, [])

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


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


def bootstrap() -> None:
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        init_db()
        seed_default_pgs()


bootstrap()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)