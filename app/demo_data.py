"""Synthetic demo reports. No real people, rooms or personal data."""
from datetime import datetime

CATEGORIES = ["Electricity", "Furniture", "Air Conditioning", "Cleaning", "Other"]
STATUSES = ["Pending", "In Progress", "Resolved"]

DEMO_REPORTS = [
    {
        "id": 1,
        "title": "AC not cooling",
        "description": "The air conditioner in the lecture room blows warm air and makes a rattling noise.",
        "category": "Air Conditioning",
        "building": "Building A",
        "room": "204",
        "status": "In Progress",
        "admin_update": "Technician assigned. Compressor check scheduled for tomorrow.",
        "image_url": None,
        "created_at": datetime(2026, 12, 8, 9, 15),
        "updated_at": datetime(2026, 12, 10, 11, 40),
    },
    {
        "id": 2,
        "title": "Broken chair in lab",
        "description": "Two chairs have a cracked backrest and are unsafe to sit on.",
        "category": "Furniture",
        "building": "Building C",
        "room": "Lab 3",
        "status": "Pending",
        "admin_update": None,
        "image_url": None,
        "created_at": datetime(2026, 12, 10, 14, 5),
        "updated_at": datetime(2026, 12, 10, 14, 5),
    },
    {
        "id": 3,
        "title": "Flickering corridor light",
        "description": "The light near the stairs flickers constantly and goes out for a few seconds.",
        "category": "Electricity",
        "building": "Building B",
        "room": "Ground floor corridor",
        "status": "Resolved",
        "admin_update": "Faulty tube replaced.",
        "image_url": None,
        "created_at": datetime(2026, 12, 3, 8, 30),
        "updated_at": datetime(2026, 12, 5, 13, 0),
    },
    {
        "id": 4,
        "title": "Spill near cafeteria entrance",
        "description": "Large liquid spill that has not been cleaned since the morning.",
        "category": "Cleaning",
        "building": "Cafeteria",
        "room": "Main entrance",
        "status": "Resolved",
        "admin_update": "Cleaned and floor dried.",
        "image_url": None,
        "created_at": datetime(2026, 12, 6, 10, 20),
        "updated_at": datetime(2026, 12, 6, 12, 10),
    },
]
