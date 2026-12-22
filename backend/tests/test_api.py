"""API tests against a fake Corpus API; nothing here touches the network."""

import functools
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from services import corpus_service

client = TestClient(app)
AUTH = {"Authorization": "Bearer tok"}
CRAFT = {
    "title": "Kondapalli toys",
    "description": "Wooden toys",
    "category_id": "c1",
    "language": "telugu",
    "release_rights": "creator",
}


@pytest.fixture
def corpus(monkeypatch):
    """Route Corpus API calls to ``routes`` and record them in ``calls``."""

    fake = SimpleNamespace(routes={}, calls=[])

    def handler(request: httpx.Request) -> httpx.Response:
        fake.calls.append(request)
        path = request.url.path.removeprefix("/api/v1")
        status, body = fake.routes[(request.method, path)]
        return httpx.Response(status, json=body)

    monkeypatch.setattr(
        corpus_service.httpx,
        "AsyncClient",
        functools.partial(httpx.AsyncClient, transport=httpx.MockTransport(handler)),
    )
    return fake


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_login_normalises_phone(corpus):
    corpus.routes[("POST", "/auth/login")] = (200, {"access_token": "tok"})
    response = client.post("/token", data={"username": "98765 43210", "password": " pw "})
    assert response.json() == {"access_token": "tok", "token_type": "bearer"}
    assert json.loads(corpus.calls[0].content) == {"phone": "+919876543210", "password": " pw "}


@pytest.mark.parametrize(
    ("upstream", "body", "expected", "detail"),
    [
        (401, {"detail": "Incorrect password"}, 401, "Incorrect password"),
        (
            422,
            {"detail": [{"msg": "bad phone"}, {"msg": "bad email"}]},
            422,
            "bad phone; bad email",
        ),
        (500, {}, 502, "Login failed. Please check your credentials."),
    ],
)
def test_upstream_errors_are_readable(corpus, upstream, body, expected, detail):
    corpus.routes[("POST", "/auth/login")] = (upstream, body)
    response = client.post("/token", data={"username": "9876543210", "password": "pw"})
    assert response.status_code == expected
    assert response.json()["detail"] == detail


def test_signup_verifies_otp_then_logs_in(corpus):
    corpus.routes[("POST", "/auth/signup/send-otp")] = (200, {"status": "sent"})
    corpus.routes[("POST", "/auth/signup/verify-otp")] = (200, {"id": "u1"})
    corpus.routes[("POST", "/auth/login")] = (200, {"access_token": "tok"})

    sent = client.post(
        "/auth/signup/send-otp", json={"phone": "9876543210", "email": "asha@example.com"}
    )
    assert sent.status_code == 200
    signup = {
        "phone": "9876543210",
        "otp_code": "123456",
        "name": "Asha",
        "email": "asha@example.com",
        "password": "password1",
        "has_given_consent": True,
    }
    assert client.post("/auth/signup/verify-otp", json=signup).json()["access_token"] == "tok"
    assert json.loads(corpus.calls[0].content) == {
        "phone": "+919876543210",
        "email": "asha@example.com",
    }
    assert json.loads(corpus.calls[1].content) == {
        **signup,
        "phone": "+919876543210",
        "confirm_password": "password1",
    }


def test_signup_needs_consent(corpus):
    signup = {
        "phone": "9876543210",
        "otp_code": "1",
        "name": "A",
        "email": "a@example.com",
        "password": "password1",
        "has_given_consent": False,
    }
    assert client.post("/auth/signup/verify-otp", json=signup).status_code == 400
    assert corpus.calls == []


def test_crafts_forwards_token_and_keeps_auth_errors(corpus):
    corpus.routes[("GET", "/records/")] = (200, [{"title": "Pot"}])
    assert client.get("/crafts", headers=AUTH).json() == [{"title": "Pot"}]
    assert corpus.calls[0].headers["authorization"] == "Bearer tok"

    corpus.routes[("GET", "/records/")] = (403, {"message": "Not authenticated"})
    assert client.get("/crafts").status_code == 403


def test_crafts_forwards_filters(corpus):
    corpus.routes[("GET", "/records/")] = (200, [])
    client.get("/crafts", headers=AUTH, params={"media_type": "video", "skip": 12, "limit": 13})
    assert dict(corpus.calls[0].url.params) == {"media_type": "video", "skip": "12", "limit": "13"}


def test_media_url(corpus):
    record_id = "00000000-0000-0000-0000-000000000001"
    corpus.routes[("GET", f"/records/{record_id}/record-url")] = (200, {"record_url": "https://x"})
    response = client.get(f"/crafts/{record_id}/media-url", headers=AUTH)
    assert response.json() == {"url": "https://x"}
    assert client.get("/crafts/not-an-id/media-url", headers=AUTH).status_code == 422


def test_languages(corpus):
    corpus.routes[("GET", "/languages")] = (200, [{"name": "telugu", "code": "te"}])
    assert client.get("/languages", headers=AUTH).json()[0]["name"] == "telugu"


@pytest.mark.parametrize("wrap", [lambda x: x, lambda x: {"data": x}, lambda x: {"results": x}])
def test_categories_accepts_every_known_shape(corpus, wrap):
    corpus.routes[("GET", "/categories/")] = (200, wrap([{"id": "c1", "name": "Art"}]))
    assert client.get("/categories").json() == [{"id": "c1", "name": "Art"}]


def test_upload_sends_chunks_then_creates_record(corpus, monkeypatch):
    monkeypatch.setattr(corpus_service, "CHUNK_SIZE_BYTES", 4)
    corpus.routes[("GET", "/auth/me")] = (200, {"id": "u1"})
    corpus.routes[("POST", "/records/upload/chunk")] = (200, {})
    corpus.routes[("POST", "/records/upload")] = (201, {"uid": "r1"})

    response = client.post(
        "/crafts", headers=AUTH, data=CRAFT, files={"file": ("toy.png", b"0123456789", "image/png")}
    )
    assert response.json() == {"uid": "r1"}

    chunks = [c for c in corpus.calls if c.url.path.endswith("/chunk")]
    assert len(chunks) == 3
    for chunk, data in zip(chunks, (b"0123", b"4567", b"89"), strict=True):
        assert b'name="chunk"' in chunk.content and b"\r\n\r\n" + data + b"\r\n" in chunk.content
    record = httpx.QueryParams(corpus.calls[-1].content.decode())
    assert record["total_chunks"] == "3"
    assert record["user_id"] == "u1"
    assert json.loads(record["category_ids"]) == ["c1"]
    assert record["language"] == "telugu"
    assert record["media_type"] == "image"
    assert record["upload_uuid"].encode() in chunks[0].content


def test_upload_stops_when_a_chunk_fails(corpus):
    corpus.routes[("GET", "/auth/me")] = (200, {"id": "u1"})
    corpus.routes[("POST", "/records/upload/chunk")] = (500, {})
    response = client.post("/crafts", headers=AUTH, data=CRAFT, files={"file": ("a.png", b"x")})
    assert response.status_code == 502
    assert response.json()["detail"] == "Upload failed at part 1 of 1"


def test_upload_rejects_bad_input(corpus):
    file = {"file": ("a.png", b"x", "image/png")}
    assert client.post("/crafts", data=CRAFT, files=file).status_code == 401
    bad_rights = {**CRAFT, "release_rights": "stolen"}
    assert client.post("/crafts", headers=AUTH, data=bad_rights, files=file).status_code == 400
    empty = {"file": ("a.png", b"", "image/png")}
    assert client.post("/crafts", headers=AUTH, data=CRAFT, files=empty).status_code == 400
    assert corpus.calls == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("919876543210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("+14155550123", "+14155550123"),
    ],
)
def test_normalise_phone(raw, expected):
    assert corpus_service.normalise_phone(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "not a phone"])
def test_normalise_phone_rejects_invalid(raw):
    with pytest.raises(HTTPException):
        corpus_service.normalise_phone(raw)


@pytest.mark.parametrize(
    ("content_type", "filename", "expected"),
    [
        ("image/png", "a.png", "image"),
        ("application/octet-stream", "a.mp4", "video"),
        (None, "a.jpg", "image"),
        ("application/pdf", "a.pdf", "text"),
    ],
)
def test_detect_media_type(content_type, filename, expected):
    assert corpus_service.detect_media_type(content_type, filename) == expected
