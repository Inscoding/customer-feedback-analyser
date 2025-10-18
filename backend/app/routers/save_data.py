# backend/app/routers/save_data.py
from fastapi import APIRouter, HTTPException
from datetime import datetime

# Use the existing app/db.py helpers (you have app/db.py in the repo)
from app.db import get_customers_collection, get_dashboards_collection


router = APIRouter()

@router.post("/customers")
async def create_customer(data: dict):
    """
    Save customer data from customer.html into MongoDB.
    """
    col = get_customers_collection()
    data["created_at"] = datetime.utcnow()
    result = col.insert_one(data)
    created = col.find_one({"_id": result.inserted_id})

    if not created:
        raise HTTPException(status_code=500, detail="Failed to create customer record")

    created["id"] = str(created["_id"])
    created.pop("_id", None)
    return created

@router.post("/dashboards")
async def create_dashboard(data: dict):
    """
    Save owner dashboard data into MongoDB.
    """
    col = get_dashboards_collection()
    data["updated_at"] = datetime.utcnow()
    result = col.insert_one(data)
    created = col.find_one({"_id": result.inserted_id})

    if not created:
        raise HTTPException(status_code=500, detail="Failed to create dashboard record")

    created["id"] = str(created["_id"])
    created.pop("_id", None)
    return created
