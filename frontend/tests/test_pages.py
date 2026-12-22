"""Page tests with a fake backend; nothing here touches the network."""

from pathlib import Path

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

HOME = str(Path(__file__).resolve().parents[1] / "home.py")
SHARE = "pages/1_Share_Craft.py"
GALLERY = "pages/2_Community_Gallery.py"


calls = []
SIGNED_IN = {"authenticated": True, "access_token": "tok"}


class FakeResponse(requests.Response):
    def __init__(self, body, status_code=200):
        super().__init__()
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


@pytest.fixture
def backend(monkeypatch):
    """Serve canned responses by path; an unknown path is a refused connection."""
    st.cache_data.clear()
    calls.clear()
    responses = {
        "/categories": FakeResponse([{"id": "c1", "name": "art", "title": "Art"}]),
        "/languages": FakeResponse([{"name": "telugu", "code": "te"}]),
    }

    def call(url, **kwargs):
        calls.append((url, kwargs))
        path = url.removeprefix("http://127.0.0.1:8000")
        if path not in responses:
            raise requests.ConnectionError
        return responses[path]

    monkeypatch.setattr(requests, "get", call)
    monkeypatch.setattr(requests, "post", call)
    monkeypatch.delenv("BACKEND_URL", raising=False)
    return responses


def open_page(page=None, **state):
    at = AppTest.from_file(HOME, default_timeout=20)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    return at.switch_page(page).run() if page else at


def button(at, label):
    return next(b for b in at.button if b.label == label)


@pytest.mark.parametrize("page", [None, SHARE, GALLERY])
def test_pages_load_without_secrets_or_backend(backend, page):
    assert not open_page(page).exception


def test_sign_out(backend):
    at = open_page(authenticated=True, access_token="tok")
    button(at, "Sign Out").click().run()
    assert not at.exception
    assert "authenticated" not in at.session_state


def test_sign_in(backend):
    backend["/token"] = FakeResponse({"access_token": "tok"})
    at = open_page(SHARE)
    at.text_input[0].input("9876543210")
    at.text_input[1].input("password1")
    button(at, "Sign In").click().run()
    assert at.session_state["access_token"] == "tok"
    assert at.title[0].value == "Share Your Craft"


def test_sign_in_shows_backend_error(backend):
    backend["/token"] = FakeResponse({"detail": "Incorrect password"}, 401)
    at = open_page(SHARE)
    at.text_input[0].input("9876543210")
    at.text_input[1].input("wrong")
    button(at, "Sign In").click().run()
    assert [e.value for e in at.error] == ["Incorrect password"]


def test_sign_up_moves_to_otp_step(backend):
    backend["/auth/signup/send-otp"] = FakeResponse({"message": "OTP sent"})
    at = open_page(SHARE)
    at.text_input(key="otp_phone").input("9876543210")
    at.text_input(key="otp_email").input("asha@example.com")
    button(at, "Send OTP").click().run()
    assert button(at, "Create Account")


def test_expired_session_returns_to_sign_in(backend):
    backend["/categories"] = FakeResponse({"detail": "expired"}, 401)
    at = open_page(SHARE, authenticated=True, access_token="old-token")
    assert "expired" in at.warning[0].value
    assert button(at, "Sign In")


def test_gallery_pages_through_crafts(backend):
    backend["/crafts"] = FakeResponse(
        [{"uid": f"u{n}", "title": f"Craft {n}", "media_type": "image"} for n in range(13)]
    )
    at = open_page(GALLERY, **SIGNED_IN)
    assert not at.exception
    titles = [m.value for m in at.markdown]
    assert "**Craft 11**" in titles
    assert "**Craft 12**" not in titles

    calls.clear()
    button(at, "Next").click().run()
    skips = [kwargs["params"]["skip"] for url, kwargs in calls if url.endswith("/crafts")]
    assert skips == [12]


def test_gallery_asks_for_sign_in(backend):
    assert "sign in" in open_page(GALLERY).info[0].value


def test_gallery_sends_expired_session_to_sign_in(backend):
    backend["/crafts"] = FakeResponse({"detail": "expired"}, 401)
    at = open_page(GALLERY, **SIGNED_IN)
    assert button(at, "Sign In")
    assert "authenticated" not in at.session_state
