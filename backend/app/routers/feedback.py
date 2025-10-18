from fastapi import APIRouter, HTTPException
from app.db import get_feedback_collection
from app.models import Feedback, FeedbackCreate
from datetime import datetime
from bson import ObjectId

router = APIRouter()

@router.post("/", response_model=Feedback)
async def create_feedback(feedback: FeedbackCreate):
    """Create new feedback"""
    feedback_collection = get_feedback_collection()

    feedback_data = feedback.dict()
    feedback_data["created_at"] = datetime.utcnow()

    result = feedback_collection.insert_one(feedback_data)
    created_feedback = feedback_collection.find_one({"_id": result.inserted_id})

    # Convert ObjectId to string for response
    created_feedback["id"] = str(created_feedback["_id"])
    return created_feedback

@router.get("/business/{business_id}")
async def get_business_feedback(business_id: str):
    """Get all feedback for a business"""
    feedback_collection = get_feedback_collection()

    feedback_list = list(feedback_collection.find({"business_id": business_id}))

    # Convert ObjectId to string
    for feedback in feedback_list:
        feedback["id"] = str(feedback["_id"])

    return feedback_list

@router.get("/customer/{customer_id}")
async def get_customer_feedback(customer_id: str):
    """Get all feedback from a customer"""
    feedback_collection = get_feedback_collection()

    feedback_list = list(feedback_collection.find({"customer_id": customer_id}))

    # Convert ObjectId to string
    for feedback in feedback_list:
        feedback["id"] = str(feedback["_id"])

    return feedback_list

@router.get("/{feedback_id}")
async def get_feedback(feedback_id: str):
    """Get specific feedback by ID"""
    feedback_collection = get_feedback_collection()

    try:
        feedback = feedback_collection.find_one({"_id": ObjectId(feedback_id)})
        if not feedback:
            raise HTTPException(status_code=404, detail="Feedback not found")

        feedback["id"] = str(feedback["_id"])
        return feedback
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid feedback ID")
