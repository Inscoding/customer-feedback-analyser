# main.py (full updated with Apple Sign In + Save Data Router)
import os
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import FastAPI, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel, EmailStr, Field
from pymongo import MongoClient, ASCENDING
from bson.objectid import ObjectId
from passlib.context import CryptContext
from jose import jwt
from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError

# Authlib + starlette utilities for OAuth
from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request as StarletteRequest
from starlette.concurrency import run_in_threadpool

# Session middleware required by Authlib's authorize_redirect / authorize_access_token
from starlette.middleware.sessions import SessionMiddleware

# Debugging utils
import traceback
import base64
import json

# Load .env
load_dotenv()

# ---------- Config ----------
MONGO_URI = os.getenv("MONGODB_URL") or os.getenv("MONGO_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME", "feedbackDB")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
JWT_SECRET = os.getenv("JWT_SECRET", "your-super-secret-jwt-key-change-this-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXP_MINUTES = int(os.getenv("JWT_EXP_MINUTES", "60"))

# Session secret for server-side sessions (used by Authlib/Starlette)
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev-session-secret-change-me")

# Google OAuth config from .env
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")

if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
    print("⚠️ WARNING: GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET not set in .env — Google OAuth will fail until set")

# Apple OAuth config from .env
APPLE_CLIENT_ID = os.getenv("APPLE_CLIENT_ID")
APPLE_CLIENT_SECRET = os.getenv("APPLE_CLIENT_SECRET")
if not APPLE_CLIENT_ID or not APPLE_CLIENT_SECRET:
    print("⚠️ WARNING: APPLE_CLIENT_ID or APPLE_CLIENT_SECRET not set in .env — Apple OAuth will fail until set")

# ---------- MongoDB ----------
try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client[DATABASE_NAME]
    feedback_collection = db["feedbacks"]
    users_collection = db["users"]
    users_collection.create_index([("email", ASCENDING)], unique=True)
    print("✅ Successfully connected to MongoDB Atlas!")
except Exception as e:
    print(f"❌ MongoDB connection failed: {e}")
    client = None
    db = None
    feedback_collection = None
    users_collection = None

# ---------- App ----------
app = FastAPI(title="Customer Feedback Analyzer API", version="1.0.0")

# keep a wide set of allowed origins for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        FRONTEND_URL,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Important: SessionMiddleware required by Authlib / starlette client ---
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)

# ---------- Password hashing ----------
pwd_ctx = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

# ---------- Models ----------
class FeedbackCreate(BaseModel):
    customer_name: str
    email: EmailStr
    feedback_text: str
    rating: int = Field(..., ge=1, le=5)

class FeedbackResponse(BaseModel):
    id: str
    customer_name: str
    email: EmailStr
    feedback_text: str
    rating: int
    sentiment: Optional[str] = None
    created_at: datetime

class RegisterPayload(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None
    user_type: str  # "customer" or "business_owner"
    business_name: Optional[str] = None
    industry: Optional[str] = None

class LoginPayload(BaseModel):
    email: EmailStr
    password: str

class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_type: str
    email: EmailStr

# ---------- Helpers ----------
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=JWT_EXP_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_password(plain_password, hashed_password):
    try:
        return pwd_ctx.verify(plain_password, hashed_password)
    except Exception:
        return False

def get_password_hash(password: str):
    if password is None:
        password = ""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")
    return pwd_ctx.hash(password)

# ---------- Health ----------
@app.get("/")
async def root():
    return {"message": "Customer Feedback Analyzer API", "status": "running", "docs": "/docs"}

@app.get("/api/health")
async def health_check():
    ok = db is not None and client is not None
    return {"status": "healthy" if ok else "db_unavailable", "message": "Backend running" if ok else "DB not connected"}

# ---------- Auth ----------
@app.post("/api/auth/register", response_model=AuthResponse)
async def register(payload: RegisterPayload):
    if users_collection is None:
        raise HTTPException(status_code=500, detail="Database not configured")

    email = payload.email.lower().strip()
    password = (payload.password or "")

    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    try:
        password_hash = get_password_hash(password)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error hashing password")

    user_doc = {
        "email": email,
        "password_hash": password_hash,
        "name": payload.name or "",
        "user_type": payload.user_type,
        "business_name": payload.business_name or "",
        "industry": payload.industry or "",
        "created_at": datetime.utcnow(),
    }

    try:
        users_collection.insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="Email already registered")

    token = create_access_token({"sub": email, "user_type": user_doc["user_type"]})
    return {"access_token": token, "user_type": user_doc["user_type"], "email": email}

@app.post("/api/auth/login", response_model=AuthResponse)
async def login(payload: LoginPayload):
    if users_collection is None:
        raise HTTPException(status_code=500, detail="Database not configured")

    email = payload.email.lower().strip()
    user = users_collection.find_one({"email": email})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token({"sub": email, "user_type": user.get("user_type", "customer")})
    return {"access_token": token, "user_type": user.get("user_type", "customer"), "email": email}

# ---------- OAuth setup ----------
oauth = OAuth()

CONF_URL = "https://accounts.google.com/.well-known/openid-configuration"
oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url=CONF_URL,
    client_kwargs={"scope": "openid email profile"},
)

oauth.register(
    name="apple",
    client_id=APPLE_CLIENT_ID,
    client_secret=APPLE_CLIENT_SECRET,
    authorize_url="https://appleid.apple.com/auth/authorize",
    access_token_url="https://appleid.apple.com/auth/token",
    client_kwargs={"scope": "name email", "response_mode": "form_post"},
)

# ---------- Google OAuth routes ----------
@app.get("/api/auth/google/login")
async def google_login_debug(request: StarletteRequest):
    redirect_uri = "http://127.0.0.1:8000/api/auth/google/callback"
    return await oauth.google.authorize_redirect(request, redirect_uri)

@app.get("/api/auth/google/callback")
async def google_callback(request: StarletteRequest):
    token = await oauth.google.authorize_access_token(request)
    try:
        userinfo = await oauth.google.parse_id_token(request, token)
    except Exception:
        userinfo = token.get("userinfo") or {}
    email = userinfo.get("email", "").lower().strip()
    name = userinfo.get("name", "")
    now = datetime.utcnow()
    users_collection.update_one(
        {"email": email},
        {"$setOnInsert": {"password_hash": "", "created_at": now},
         "$set": {"name": name, "last_login": now}},
        upsert=True,
    )
    jwt_token = create_access_token({"sub": email, "user_type": "customer"})
    redirect_to = f"{FRONTEND_URL.rstrip('/')}/auth/callback?token={jwt_token}"
    return RedirectResponse(url=redirect_to)

# ---------- Apple OAuth routes ----------
@app.get("/api/auth/apple/login")
async def apple_login(request: StarletteRequest):
    redirect_uri = "http://127.0.0.1:8000/api/auth/apple/callback"
    return await oauth.apple.authorize_redirect(request, redirect_uri)

@app.post("/api/auth/apple/callback")
async def apple_callback(request: StarletteRequest):
    token = await oauth.apple.authorize_access_token(request)
    id_token = token.get("id_token")
    from jose import jwt as jose_jwt
    userinfo = jose_jwt.get_unverified_claims(id_token)
    email = userinfo.get("email", "").lower().strip()
    name = userinfo.get("name", "") or email.split("@")[0]
    now = datetime.utcnow()
    users_collection.update_one(
        {"email": email},
        {"$setOnInsert": {"password_hash": "", "created_at": now},
         "$set": {"name": name, "last_login": now}},
        upsert=True,
    )
    jwt_token = create_access_token({"sub": email, "user_type": "customer"})
    redirect_to = f"{FRONTEND_URL.rstrip('/')}/auth/callback?token={jwt_token}"
    return RedirectResponse(url=redirect_to)

# ---------- Feedback ----------
@app.post("/api/feedback", response_model=FeedbackResponse)
async def create_feedback(feedback: FeedbackCreate):
    if feedback_collection is None:
        raise HTTPException(status_code=500, detail="Database not configured")
    sentiment = "positive" if feedback.rating >= 4 else "neutral" if feedback.rating == 3 else "negative"
    feedback_data = {
        "customer_name": feedback.customer_name,
        "email": feedback.email.lower(),
        "feedback_text": feedback.feedback_text,
        "rating": feedback.rating,
        "sentiment": sentiment,
        "created_at": datetime.utcnow(),
    }
    result = feedback_collection.insert_one(feedback_data)
    return {"id": str(result.inserted_id), **feedback_data}

@app.get("/api/feedback", response_model=List[FeedbackResponse])
async def get_all_feedback():
    if feedback_collection is None:
        raise HTTPException(status_code=500, detail="Database not configured")
    docs = list(feedback_collection.find().sort("created_at", -1))
    feedbacks = []
    for d in docs:
        feedbacks.append({
            "id": str(d["_id"]),
            "customer_name": d.get("customer_name", ""),
            "email": d.get("email", ""),
            "feedback_text": d.get("feedback_text", ""),
            "rating": d.get("rating", 0),
            "sentiment": d.get("sentiment"),
            "created_at": d.get("created_at"),
        })
    return feedbacks

@app.get("/api/analytics")
async def get_analytics():
    if feedback_collection is None:
        raise HTTPException(status_code=500, detail="Database not configured")
    total_feedbacks = feedback_collection.count_documents({})
    positive_count = feedback_collection.count_documents({"sentiment": "positive"})
    neutral_count = feedback_collection.count_documents({"sentiment": "neutral"})
    negative_count = feedback_collection.count_documents({"sentiment": "negative"})
    rating_counts = {f"rating_{r}": feedback_collection.count_documents({"rating": r}) for r in range(1, 6)}
    return {
        "total_feedbacks": total_feedbacks,
        "sentiment_analysis": {"positive": positive_count, "neutral": neutral_count, "negative": negative_count},
        "rating_distribution": rating_counts,
    }

# ---------- 🔥 Save Data Router ----------
from app.routers.save_data import router as save_data_router
app.include_router(save_data_router, prefix="/api/v1")

# ---------- Run ----------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
