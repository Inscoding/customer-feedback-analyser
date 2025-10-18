from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse
from pymongo.collection import Collection
from app.db import get_users_collection
from app.models import User, UserCreate, UserType, Token, LoginRequest, RegisterRequest
import httpx
import os
import jwt
from datetime import datetime, timedelta
from passlib.context import CryptContext

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

# ==============================
# CONFIGURATION & SECURITY
# ==============================
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "your-google-client-id")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "your-google-client-secret")
FACEBOOK_CLIENT_ID = os.getenv("FACEBOOK_CLIENT_ID", "your-facebook-app-id")
FACEBOOK_CLIENT_SECRET = os.getenv("FACEBOOK_CLIENT_SECRET", "your-facebook-app-secret")
JWT_SECRET = os.getenv("JWT_SECRET", "your-super-secret-jwt-key")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5174")  # ✅ Vite default

BACKEND_URL = "http://127.0.0.1:8000"  # for callback redirects


# ==============================
# UTILS
# ==============================
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password):
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(days=7))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm="HS256")


# ==============================
# GOOGLE OAUTH ROUTES
# ==============================
@router.get("/google/login")
async def google_login(user_type: str = "customer"):
    """Redirect user to Google OAuth 2.0 login"""
    state = jwt.encode(
        {"user_type": user_type, "exp": datetime.utcnow() + timedelta(minutes=10)},
        JWT_SECRET,
        algorithm="HS256"
    )

    google_auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        f"client_id={GOOGLE_CLIENT_ID}&"
        "response_type=code&"
        "scope=email profile&"
        f"redirect_uri={BACKEND_URL}/api/auth/google/callback&"
        f"state={state}"
    )
    return RedirectResponse(google_auth_url)


@router.get("/google/callback")
async def google_callback(code: str, state: str):
    """Handle Google OAuth callback"""
    try:
        users_collection = get_users_collection()

        # Decode state JWT
        state_data = jwt.decode(state, JWT_SECRET, algorithms=["HS256"])
        user_type = state_data["user_type"]

        # Exchange code for tokens
        async with httpx.AsyncClient() as client:
            token_response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": f"{BACKEND_URL}/api/auth/google/callback"
                }
            )

            tokens = token_response.json()
            if "error" in tokens:
                raise HTTPException(status_code=400, detail=tokens["error_description"])

            # Get user info
            user_info_response = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"}
            )
            user_info = user_info_response.json()

        # Upsert user in DB
        user = users_collection.find_one({"email": user_info["email"]})
        if user:
            users_collection.update_one(
                {"_id": user["_id"]},
                {"$set": {
                    "google_id": user_info.get("id"),
                    "avatar": user_info.get("picture"),
                    "updated_at": datetime.utcnow()
                }}
            )
        else:
            user_data = {
                "email": user_info["email"],
                "name": user_info.get("name", ""),
                "google_id": user_info["id"],
                "user_type": user_type,
                "avatar": user_info.get("picture"),
                "is_active": True,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            result = users_collection.insert_one(user_data)
            user = users_collection.find_one({"_id": result.inserted_id})

        # Create JWT token
        token = create_access_token({
            "sub": str(user["_id"]),
            "email": user["email"],
            "user_type": user["user_type"]
        })

        # ✅ Redirect back to your frontend app with token
        redirect_url = f"{FRONTEND_URL}/auth/success?token={token}&user_type={user['user_type']}"
        return RedirectResponse(redirect_url)

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="OAuth session expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ==============================
# FACEBOOK OAUTH ROUTES
# ==============================
@router.get("/facebook/login")
async def facebook_login(user_type: str = "customer"):
    """Redirect user to Facebook OAuth 2.0 login"""
    state = jwt.encode(
        {"user_type": user_type, "exp": datetime.utcnow() + timedelta(minutes=10)},
        JWT_SECRET,
        algorithm="HS256"
    )

    facebook_auth_url = (
        "https://www.facebook.com/v12.0/dialog/oauth?"
        f"client_id={FACEBOOK_CLIENT_ID}&"
        "response_type=code&"
        "scope=email,public_profile&"
        f"redirect_uri={BACKEND_URL}/api/auth/facebook/callback&"
        f"state={state}"
    )
    return RedirectResponse(facebook_auth_url)


@router.get("/facebook/callback")
async def facebook_callback(code: str, state: str):
    """Handle Facebook OAuth callback"""
    try:
        users_collection = get_users_collection()

        state_data = jwt.decode(state, JWT_SECRET, algorithms=["HS256"])
        user_type = state_data["user_type"]

        # Exchange code for tokens
        async with httpx.AsyncClient() as client:
            token_response = await client.get(
                "https://graph.facebook.com/v12.0/oauth/access_token",
                params={
                    "client_id": FACEBOOK_CLIENT_ID,
                    "client_secret": FACEBOOK_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": f"{BACKEND_URL}/api/auth/facebook/callback"
                }
            )

            tokens = token_response.json()
            if "error" in tokens:
                raise HTTPException(status_code=400, detail=tokens["error"]["message"])

            # Get user info
            user_info_response = await client.get(
                "https://graph.facebook.com/v12.0/me",
                params={
                    "fields": "id,name,email,picture",
                    "access_token": tokens["access_token"]
                }
            )
            user_info = user_info_response.json()

        # Upsert user in DB
        user = users_collection.find_one({"email": user_info.get("email")})
        if user:
            users_collection.update_one(
                {"_id": user["_id"]},
                {"$set": {
                    "facebook_id": user_info["id"],
                    "avatar": user_info.get("picture", {}).get("data", {}).get("url"),
                    "updated_at": datetime.utcnow()
                }}
            )
        else:
            user_data = {
                "email": user_info.get("email"),
                "name": user_info.get("name", ""),
                "facebook_id": user_info["id"],
                "user_type": user_type,
                "avatar": user_info.get("picture", {}).get("data", {}).get("url"),
                "is_active": True,
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            result = users_collection.insert_one(user_data)
            user = users_collection.find_one({"_id": result.inserted_id})

        # Create JWT token
        token = create_access_token({
            "sub": str(user["_id"]),
            "email": user["email"],
            "user_type": user["user_type"]
        })

        redirect_url = f"{FRONTEND_URL}/auth/success?token={token}&user_type={user['user_type']}"
        return RedirectResponse(redirect_url)

    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Invalid Facebook state.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ==============================
# MANUAL REGISTER / LOGIN ROUTES
# ==============================
@router.post("/register", response_model=Token)
async def register(request: RegisterRequest):
    """Manual registration"""
    users_collection = get_users_collection()

    existing_user = users_collection.find_one({"email": request.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_data = {
        "email": request.email,
        "name": request.name,
        "user_type": request.user_type,
        "business_name": request.business_name,
        "industry": request.industry,
        "password": get_password_hash(request.password),
        "is_active": True,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }

    result = users_collection.insert_one(user_data)
    user = users_collection.find_one({"_id": result.inserted_id})

    token = create_access_token({
        "sub": str(user["_id"]),
        "email": user["email"],
        "user_type": user["user_type"]
    })

    return {"access_token": token, "token_type": "bearer", "user_type": user["user_type"]}


@router.post("/login", response_model=Token)
async def login(request: LoginRequest):
    """Manual login"""
    users_collection = get_users_collection()

    user = users_collection.find_one({"email": request.email})
    if not user or not verify_password(request.password, user.get("password", "")):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not user.get("is_active", True):
        raise HTTPException(status_code=400, detail="Account is deactivated")

    token = create_access_token({
        "sub": str(user["_id"]),
        "email": user["email"],
        "user_type": user["user_type"]
    })

    return {"access_token": token, "token_type": "bearer", "user_type": user["user_type"]}
