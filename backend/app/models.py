# backend/app/models.py
from pydantic import BaseModel
from typing import Optional, List
from enum import Enum
from datetime import datetime

class UserType(str, Enum):
    CUSTOMER = "customer"
    BUSINESS_OWNER = "business_owner"

class UserBase(BaseModel):
    email: str
    name: str
    user_type: UserType
    avatar: Optional[str] = None

class UserCreate(UserBase):
    password: Optional[str] = None
    google_id: Optional[str] = None
    facebook_id: Optional[str] = None
    business_name: Optional[str] = None
    industry: Optional[str] = None

class User(UserBase):
    id: str
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class FeedbackBase(BaseModel):
    customer_id: str
    business_id: str
    rating: int
    comment: str
    sentiment_score: Optional[float] = None
    categories: Optional[List[str]] = None
    proof_images: Optional[List[str]] = None

class FeedbackCreate(FeedbackBase):
    pass

class Feedback(FeedbackBase):
    id: str
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str
    user_type: str

class TokenData(BaseModel):
    email: Optional[str] = None
    user_type: Optional[str] = None

class LoginRequest(BaseModel):
    email: str
    password: str

class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str
    user_type: str
    business_name: Optional[str] = None
    industry: Optional[str] = None


# -----------------------
# New models: Customer & Dashboard
# -----------------------

class CustomerCreate(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None

class Customer(BaseModel):
    id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class DashboardCreate(BaseModel):
    name: str
    value: Optional[float] = None

class Dashboard(BaseModel):
    id: str
    name: str
    value: Optional[float] = None
    updated_at: datetime

    class Config:
        from_attributes = True
