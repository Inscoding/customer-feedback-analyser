# backend/app/services/db.py
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import ConnectionFailure
import os
from dotenv import load_dotenv
from typing import Any

load_dotenv()

# ----- Configuration (from environment) -----
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "feedbackDB")

# ----- Initialize client & database -----
try:
    client = MongoClient(
        MONGODB_URL,
        serverSelectionTimeoutMS=5000,  # 5 second timeout for server selection
        connectTimeoutMS=10000,         # 10 second connect timeout
        socketTimeoutMS=10000           # 10 second socket timeout
    )

    # Test the connection
    client.admin.command("ping")
    print("✅ Successfully connected to MongoDB!")
    database = client[DATABASE_NAME]

except ConnectionFailure as e:
    print(f"❌ Failed to connect to MongoDB: {e}")
    raise
except Exception as e:
    print(f"❌ Unexpected error while connecting to MongoDB: {e}")
    raise


# ----- Collection access helpers -----
def get_users_collection() -> Collection:
    """Return the users collection."""
    return database["users"]


def get_feedback_collection() -> Collection:
    """Return the feedback collection (existing)."""
    return database["feedback"]


def get_customers_collection() -> Collection:
    """Return the customers collection (for customer.html posts)."""
    return database["customers"]


def get_dashboards_collection() -> Collection:
    """Return the dashboards collection (for owerDashboard.html posts)."""
    return database["dashboards"]


# Convenience: return the raw database object if needed
def get_db() -> Any:
    """Returns the database object if you need lower-level access."""
    return database


def close_connection() -> None:
    """Properly close the MongoDB client connection."""
    client.close()
