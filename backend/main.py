"""
Craft Connect API.

A thin FastAPI proxy between the Streamlit frontend and the Swecha Corpus API.

Run from this directory with ``uvicorn main:app --reload``.
"""

import logging
import os
from typing import Annotated, Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel

from services import corpus_service

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs every request at INFO, which is noisy during chunked uploads.
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(
    title="Craft Connect API",
    description="Proxy API for the Swecha Corpus platform.",
    version="1.1.0",
)

# The Streamlit server calls this API directly, so browsers need no access by
# default. Set CORS_ORIGINS (comma-separated) if a browser client is added.
cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

required_token = OAuth2PasswordBearer(tokenUrl="token")
optional_token = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


class Token(BaseModel):
    access_token: str
    token_type: str


class OtpRequest(BaseModel):
    phone: str
    email: str


class SignupRequest(BaseModel):
    phone: str
    otp_code: str
    name: str
    email: str
    password: str
    has_given_consent: bool


@app.get("/health", tags=["Status"])
async def health() -> dict[str, str]:
    """Report that the server is running."""
    return {"status": "ok"}


@app.post("/token", tags=["Authentication"])
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> Token:
    """Sign in with a phone number (as ``username``) and password."""
    return await corpus_service.login_for_token(form.username, form.password)


@app.post("/auth/signup/send-otp", tags=["Authentication"])
async def send_signup_otp(body: OtpRequest) -> dict[str, str]:
    """Send a signup OTP to a phone number."""
    return await corpus_service.send_signup_otp(body.phone, body.email)


@app.post("/auth/signup/verify-otp", tags=["Authentication"])
async def verify_signup_otp(body: SignupRequest) -> Token:
    """Verify the OTP, create the account and sign in."""
    return await corpus_service.verify_signup_otp(
        phone=body.phone,
        otp_code=body.otp_code,
        name=body.name,
        email=body.email,
        password=body.password,
        has_given_consent=body.has_given_consent,
    )


@app.get("/crafts", tags=["Crafts"])
async def list_crafts(
    token: Annotated[str | None, Depends(optional_token)],
    category_id: UUID | None = None,
    media_type: Literal["image", "video"] | None = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 12,
):
    """List one page of crafts. The Corpus API requires a signed-in user."""
    return await corpus_service.get_crafts(
        token, category_id=category_id, media_type=media_type, skip=skip, limit=limit
    )


@app.get("/crafts/{record_id}/media-url", tags=["Crafts"])
async def craft_media_url(
    record_id: UUID, token: Annotated[str, Depends(required_token)]
) -> dict[str, str]:
    """Return a temporary URL for a craft's image or video."""
    return await corpus_service.get_media_url(token, record_id)


@app.post("/crafts", tags=["Crafts"])
async def upload_craft(
    token: Annotated[str, Depends(required_token)],
    title: Annotated[str, Form()],
    description: Annotated[str, Form()],
    category_id: Annotated[str, Form(description="ID from /categories")],
    file: Annotated[UploadFile, File(description="Image or video, up to 1 GB")],
    language: Annotated[str, Form(description="Name from /languages")],
    release_rights: Annotated[str, Form(description="creator, others, downloaded or NA")] = "NA",
):
    """Publish a craft. Requires a bearer token."""
    return await corpus_service.upload_craft(
        token=token,
        title=title,
        description=description,
        file=file,
        category_id=category_id,
        language=language,
        release_rights=release_rights,
    )


@app.get("/categories", tags=["Crafts"])
async def list_categories(token: Annotated[str | None, Depends(optional_token)]):
    """List the craft categories."""
    return await corpus_service.get_categories(token)


@app.get("/languages", tags=["Crafts"])
async def list_languages(token: Annotated[str | None, Depends(optional_token)]):
    """List the languages a craft can be tagged with."""
    return await corpus_service.get_languages(token)
