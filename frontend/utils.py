"""Helpers shared by every Streamlit page."""

import os

import requests
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"


def get_backend_url() -> str:
    """Return the backend URL from Streamlit secrets, the environment or the default."""
    try:
        url = st.secrets.get("BACKEND_URL")
    except StreamlitSecretNotFoundError:  # no secrets.toml, e.g. on a fresh clone
        url = None
    return (url or os.getenv("BACKEND_URL") or DEFAULT_BACKEND_URL).rstrip("/")


def auth_headers() -> dict[str, str]:
    """Return the bearer header for the signed-in user, or no headers."""
    token = st.session_state.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def error_message(response: requests.Response, fallback: str) -> str:
    """Return the backend's error message, or ``fallback`` if there is none."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return fallback
    return detail if isinstance(detail, str) and detail else fallback


def sign_out() -> None:
    """Forget the signed-in user."""
    st.session_state.clear()


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_list(backend_url: str, path: str, token: str) -> list[dict]:
    """Fetch a reference list. Failures raise, so they are never cached."""
    response = requests.get(
        f"{backend_url}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=45
    )
    response.raise_for_status()
    return response.json()


def fetch_categories() -> dict[str, str]:
    """Return ``{category title: category ID}``."""
    items = _fetch_list(get_backend_url(), "/categories", st.session_state["access_token"])
    return {item.get("title") or item["name"]: item["id"] for item in items}


def fetch_languages() -> list[str]:
    """Return the names of the languages a craft can be tagged with."""
    items = _fetch_list(get_backend_url(), "/languages", st.session_state["access_token"])
    return [item["name"] for item in items]


def expire_session() -> None:
    """Send the user back to the sign-in form with an explanation."""
    sign_out()
    st.session_state["session_expired"] = True
    st.switch_page("pages/1_Share_Craft.py")


def display_header() -> None:
    """Render the app name and, for signed-in users, a sign-out button."""
    col_brand, col_user = st.columns([4, 1], vertical_alignment="center")
    with col_brand:
        st.markdown("### Craft Connect")
    if st.session_state.get("authenticated"):
        with col_user:
            if st.button("Sign Out", width="stretch"):
                sign_out()
                st.switch_page("home.py")
    st.divider()
