"""
Client for the Swecha Corpus API (https://api.corpus.swecha.org).

All communication with the external API lives here: authentication, categories,
languages, records and chunked uploads. The API is documented at
https://api.corpus.swecha.org/docs.
 Upstream failures are translated into
``HTTPException`` so the frontend always receives a readable ``detail``.
"""

import json
import logging
import math
import mimetypes
import os
import re
import uuid
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException, UploadFile, status

load_dotenv()

logger = logging.getLogger(__name__)

SWECHA_API_BASE_URL = os.getenv("SWECHA_API_BASE_URL", "https://api.corpus.swecha.org").rstrip("/")
API_V1 = f"{SWECHA_API_BASE_URL}/api/v1"

LOGIN_URL = f"{API_V1}/auth/login"
SEND_OTP_URL = f"{API_V1}/auth/signup/send-otp"
VERIFY_OTP_URL = f"{API_V1}/auth/signup/verify-otp"
ME_URL = f"{API_V1}/auth/me"
RECORDS_URL = f"{API_V1}/records/"
UPLOAD_CHUNK_URL = f"{API_V1}/records/upload/chunk"
UPLOAD_URL = f"{API_V1}/records/upload"
LANGUAGES_URL = f"{API_V1}/languages"
CATEGORIES_URL = os.getenv("SWECHA_CATEGORIES_URL") or f"{API_V1}/categories/"

MAX_FILE_SIZE_BYTES = 1024**3  # 1 GB
CHUNK_SIZE_BYTES = 5 * 1024**2  # 5 MB
DEFAULT_TIMEOUT = 30.0
UPLOAD_TIMEOUT = 300.0  # per request; the API analyses media before it replies

RELEASE_RIGHTS = {"creator", "others", "downloaded", "NA"}


# ── Authentication ────────────────────────────────────────────────────────────


async def login_for_token(phone: str, password: str) -> dict[str, str]:
    """Exchange a phone number and password for a bearer token."""
    _require(password, "Password is required")
    body = await _request(
        "POST",
        LOGIN_URL,
        json={"phone": normalise_phone(phone), "password": password},
        fallback="Login failed. Please check your credentials.",
    )
    token = _extract_token(body)
    if not token:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Corpus API did not return an access token"
        )
    return {"access_token": token, "token_type": "bearer"}


async def send_signup_otp(phone: str, email: str) -> dict[str, str]:
    """Ask the Corpus API to text a signup OTP to ``phone``."""
    await _request(
        "POST",
        SEND_OTP_URL,
        json={"phone": normalise_phone(phone), "email": email.strip()},
        fallback="Could not send the OTP. Please try again.",
    )
    return {"message": "OTP sent"}


async def verify_signup_otp(
    *,
    phone: str,
    otp_code: str,
    name: str,
    email: str,
    password: str,
    has_given_consent: bool,
) -> dict[str, str]:
    """Complete signup with the OTP, then return a token for the new account."""
    if not has_given_consent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Consent is required to create an account")

    body = await _request(
        "POST",
        VERIFY_OTP_URL,
        json={
            "phone": normalise_phone(phone),
            "otp_code": otp_code.strip(),
            "name": name.strip(),
            "email": email.strip(),
            "password": password,
            "confirm_password": password,
            "has_given_consent": True,
        },
        fallback="Sign up failed. Please check the OTP and try again.",
    )
    token = _extract_token(body)
    if token:
        return {"access_token": token, "token_type": "bearer"}
    return await login_for_token(phone, password)


async def get_user_id(token: str) -> str:
    """Return the ID of the user that ``token`` belongs to."""
    user = await _request("GET", ME_URL, token=token, fallback="Could not validate your session")
    user_id = user.get("id") if isinstance(user, dict) else None
    if not user_id:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not determine user ID for upload")
    return str(user_id)


# ── Records and categories ────────────────────────────────────────────────────


async def get_crafts(
    token: str | None = None,
    *,
    category_id: uuid.UUID | None = None,
    media_type: str | None = None,
    skip: int = 0,
    limit: int = 12,
) -> list[Any]:
    """Fetch one page of craft records, optionally filtered."""
    params = {
        "category_id": str(category_id) if category_id else None,
        "media_type": media_type,
        "skip": skip,
        "limit": limit,
    }
    data = await _request(
        "GET",
        RECORDS_URL,
        token=token,
        params={key: value for key, value in params.items() if value is not None},
        fallback="Could not fetch crafts",
    )
    return _as_list(data, "crafts")


async def get_media_url(token: str, record_id: uuid.UUID) -> dict[str, str]:
    """Return a temporary URL for a record's file, which is not public."""
    data = await _request(
        "GET", f"{RECORDS_URL}{record_id}/record-url", token=token, fallback="Media not available"
    )
    url = data.get("record_url") if isinstance(data, dict) else None
    if not url:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Media not available")
    return {"url": url}


async def get_languages(token: str | None = None) -> list[Any]:
    """Fetch the languages a record can be tagged with."""
    data = await _request("GET", LANGUAGES_URL, token=token, fallback="Could not fetch languages")
    return _as_list(data, "languages")


async def get_categories(token: str | None = None) -> list[Any]:
    """Fetch the available craft categories."""
    data = await _request("GET", CATEGORIES_URL, token=token, fallback="Could not fetch categories")
    return _as_list(data, "categories")


# ── Upload ────────────────────────────────────────────────────────────────────


async def upload_craft(
    *,
    token: str,
    title: str,
    description: str,
    file: UploadFile,
    category_id: str,
    language: str,
    release_rights: str,
) -> Any:
    """
    Upload a craft: send the file in chunks, then create the record.

    The file is read one chunk at a time, so large videos are never held in
    memory as a whole.
    """
    _require(title.strip(), "Title is required")
    _require(description.strip(), "Description is required")
    _require(category_id.strip(), "Category is required")
    _require(language.strip(), "Language is required")
    _require(file.filename, "File is required")
    if release_rights not in RELEASE_RIGHTS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"release_rights must be one of: {', '.join(sorted(RELEASE_RIGHTS))}",
        )

    size = file.size or 0
    _require(size, "The uploaded file is empty")
    if size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(413, "File exceeds the 1 GB limit")

    user_id = await get_user_id(token)
    upload_uuid = str(uuid.uuid4())
    total_chunks = math.ceil(size / CHUNK_SIZE_BYTES)

    async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT) as client:
        for index in range(total_chunks):
            chunk = await file.read(CHUNK_SIZE_BYTES)
            await _request(
                "POST",
                UPLOAD_CHUNK_URL,
                client=client,
                token=token,
                files={"chunk": (file.filename, chunk, "application/octet-stream")},
                data={
                    "filename": file.filename,
                    "chunk_index": str(index),
                    "total_chunks": str(total_chunks),
                    "upload_uuid": upload_uuid,
                },
                fallback=f"Upload failed at part {index + 1} of {total_chunks}",
            )

        record = await _request(
            "POST",
            UPLOAD_URL,
            client=client,
            token=token,
            data={
                "title": title.strip(),
                "description": description.strip(),
                "user_id": user_id,
                "category_ids": json.dumps([category_id]),
                "language": language,
                "release_rights": release_rights,
                "media_type": detect_media_type(file.content_type, file.filename),
                "upload_uuid": upload_uuid,
                "filename": file.filename,
                "total_chunks": str(total_chunks),
            },
            fallback="Upload failed while saving the craft",
        )

    logger.info("Uploaded craft in %d chunk(s)", total_chunks)
    return record


# ── Helpers ───────────────────────────────────────────────────────────────────


def normalise_phone(phone: str) -> str:
    """Return ``phone`` in ``+<country><number>`` form, assuming India for 10 digits."""
    cleaned = re.sub(r"[\s\-()]", "", phone or "")
    if not re.fullmatch(r"\+?\d{10,15}", cleaned):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Enter a valid phone number")
    if cleaned.startswith("+"):
        return cleaned
    if len(cleaned) == 10:
        return f"+91{cleaned}"
    if len(cleaned) == 11 and cleaned.startswith("0"):
        return f"+91{cleaned[1:]}"
    return f"+{cleaned}"


def detect_media_type(content_type: str | None, filename: str | None = None) -> str:
    """Map a MIME type (or, failing that, a file name) to a Corpus media type."""
    if not content_type or content_type == "application/octet-stream":
        content_type = mimetypes.guess_type(filename or "")[0] or ""
    kind = content_type.lower().split("/")[0]
    return kind if kind in {"image", "video", "audio", "text"} else "text"


def _require(value: Any, message: str) -> None:
    if not value:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, message)


def _extract_token(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    return body.get("access_token") or body.get("token")


def _as_list(data: Any, what: str) -> list[Any]:
    """Accept either a plain list or a list wrapped in ``results`` / ``data``."""
    if isinstance(data, dict):
        data = data.get("results", data.get("data"))
    if isinstance(data, list):
        return data
    raise HTTPException(
        status.HTTP_502_BAD_GATEWAY, f"Unexpected {what} response from the Corpus API"
    )


async def _request(
    method: str,
    url: str,
    *,
    fallback: str,
    token: str | None = None,
    client: httpx.AsyncClient | None = None,
    **kwargs: Any,
) -> Any:
    """Call the Corpus API and return its JSON body, or raise ``HTTPException``."""
    if client is None:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as new_client:
            return await _request(
                method, url, fallback=fallback, token=token, client=new_client, **kwargs
            )

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = await client.request(
            method, url, headers=headers, follow_redirects=True, **kwargs
        )
    except httpx.RequestError as exc:
        logger.error("Corpus API unreachable: %s %s (%r)", method, url, exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Cannot reach the Corpus API right now"
        ) from exc

    if response.is_success:
        try:
            return response.json()
        except ValueError:
            return {}

    logger.error("Corpus API error: %s %s returned %s", method, url, response.status_code)
    # Client errors are passed on; upstream server errors become a bad gateway.
    code = response.status_code if 400 <= response.status_code < 500 else 502
    raise HTTPException(code, _error_detail(response, fallback))


def _error_detail(response: httpx.Response, fallback: str) -> str:
    """Pull a readable message out of an upstream error response."""
    try:
        body = response.json()
    except ValueError:
        return fallback
    if not isinstance(body, dict):
        return fallback
    detail = body.get("detail") or body.get("message")
    if isinstance(detail, list):  # FastAPI-style validation errors
        messages = [item.get("msg") for item in detail if isinstance(item, dict)]
        detail = "; ".join(message for message in messages if message)
    return detail if isinstance(detail, str) and detail else fallback
