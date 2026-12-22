"""Share a craft: sign in or sign up, then upload an image or video."""

import requests
import streamlit as st
from requests_toolbelt import MultipartEncoder

from utils import (
    auth_headers,
    display_header,
    error_message,
    expire_session,
    fetch_categories,
    fetch_languages,
    get_backend_url,
)

MAX_FILE_SIZE_BYTES = 1024**3  # 1 GB
REQUEST_TIMEOUT = 90  # a sleeping free-tier backend takes about a minute to wake
UPLOAD_TIMEOUT = 60 * 60  # the backend forwards large files in many small parts
MIN_PASSWORD_LENGTH = 8

# Limits set by the Corpus API
TITLE_LENGTH = (8, 200)
DESCRIPTION_LENGTH = (16, 1000)

RELEASE_RIGHTS = {
    "I made this": "creator",
    "Someone else made this, and I have permission": "others",
    "I downloaded this, or I am not sure": "downloaded",
}


def post(path: str, **kwargs) -> requests.Response | None:
    """POST to the backend, showing an error and returning None if it is unreachable."""
    try:
        return requests.post(f"{get_backend_url()}{path}", **{"timeout": REQUEST_TIMEOUT, **kwargs})
    except requests.Timeout:
        st.error("The server is taking too long to respond. Please try again.")
    except requests.RequestException:
        st.error("Could not connect to the server. Is the backend running?")
    return None


# ── Sign in and sign up ───────────────────────────────────────────────────────


def start_session(response: requests.Response) -> None:
    """Store the token from a successful login or signup and show the upload form."""
    st.session_state["access_token"] = response.json()["access_token"]
    st.session_state["authenticated"] = True
    st.session_state.pop("signup", None)
    st.rerun()


def show_sign_in() -> None:
    with st.form("login_form"):
        phone = st.text_input("Phone Number", placeholder="9876543210")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign In", type="primary", width="stretch")

    if not submitted:
        return
    if not phone or not password:
        st.error("Please enter both phone number and password.")
        return
    response = post("/token", data={"username": phone, "password": password})
    if response is None:
        return
    if response.ok:
        start_session(response)
    st.error(error_message(response, "Login failed. Please check your credentials."))


def show_sign_up() -> None:
    """Two steps: request an OTP, then verify it along with the account details."""
    if "signup" not in st.session_state:
        with st.form("otp_form"):
            phone = st.text_input("Phone Number", placeholder="9876543210", key="otp_phone")
            email = st.text_input("Email", key="otp_email")
            submitted = st.form_submit_button("Send OTP", type="primary", width="stretch")
        if not submitted:
            return
        if not phone.strip() or not email.strip():
            st.error("Please enter your phone number and email.")
            return
        response = post("/auth/signup/send-otp", json={"phone": phone, "email": email})
        if response is None:
            return
        if response.ok:
            st.session_state["signup"] = {"phone": phone, "email": email}
            st.rerun()
        st.error(error_message(response, "Could not send the OTP. Please try again."))
        return

    signup = st.session_state["signup"]
    st.info(f"We sent an OTP to {signup['phone']}.")
    with st.form("register_form"):
        otp_code = st.text_input("OTP")
        name = st.text_input("Full Name")
        password = st.text_input(
            "Password",
            type="password",
            key="signup_password",
            help=f"At least {MIN_PASSWORD_LENGTH} characters. Common passwords are rejected.",
        )
        consent = st.checkbox(
            "I agree that my contributions are stored in the Swecha Corpus "
            "for cultural preservation."
        )
        submitted = st.form_submit_button("Create Account", type="primary", width="stretch")
    if st.button("Use a different number or resend OTP", width="stretch"):
        del st.session_state["signup"]
        st.rerun()

    if not submitted:
        return
    if not all(value.strip() for value in (otp_code, name, password)):
        st.error("Please fill out all fields.")
        return
    if len(password) < MIN_PASSWORD_LENGTH:
        st.error(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
        return
    if not consent:
        st.error("Please give your consent to create an account.")
        return
    response = post(
        "/auth/signup/verify-otp",
        json={
            **signup,
            "otp_code": otp_code,
            "name": name,
            "password": password,
            "has_given_consent": consent,
        },
    )
    if response is None:
        return
    if response.ok:
        start_session(response)
    st.error(error_message(response, "Sign up failed. Please try again."))


def show_auth_form() -> None:
    _, col_form, _ = st.columns([1, 2, 1])
    with col_form:
        tab_sign_in, tab_sign_up = st.tabs(["Sign In", "Sign Up"])
        with tab_sign_in:
            show_sign_in()
        with tab_sign_up:
            show_sign_up()


# ── Upload ────────────────────────────────────────────────────────────────────


def show_uploader() -> None:
    st.title("Share Your Craft", text_alignment="center")

    try:
        categories, languages = fetch_categories(), fetch_languages()
    except requests.RequestException as exc:
        if exc.response is not None and exc.response.status_code in (401, 403):
            expire_session()
        st.error("Categories and languages could not be loaded, so uploads are unavailable.")
        st.button("Try again")
        return

    uploaded_file = st.file_uploader(
        "Image or video",
        type=["png", "jpg", "jpeg", "mp4", "mov", "avi"],
        help="PNG, JPG, JPEG, MP4, MOV or AVI, up to 1 GB.",
    )
    title = st.text_input(
        "Title",
        placeholder="Kondapalli wooden toys",
        max_chars=TITLE_LENGTH[1],
        help=f"At least two words and {TITLE_LENGTH[0]} characters.",
    )
    description = st.text_area(
        "Description",
        max_chars=DESCRIPTION_LENGTH[1],
        help=f"Tell people about this craft, in at least {DESCRIPTION_LENGTH[0]} characters.",
    )
    category = st.selectbox("Category", list(categories), index=None)
    language = st.selectbox("Language", languages, index=None)
    rights = st.radio("Who made this?", list(RELEASE_RIGHTS), index=None)

    if not st.button("Publish to Gallery", type="primary", width="stretch"):
        return
    if not (uploaded_file and title.strip() and description.strip()):
        st.warning("Please fill out all fields.")
        return
    if not (category and language and rights):
        st.warning("Please choose a category, a language and who made this.")
        return
    if len(title.split()) < 2 or len(title.strip()) < TITLE_LENGTH[0]:
        st.warning(f"The title needs at least two words and {TITLE_LENGTH[0]} characters.")
        return
    if len(description.strip()) < DESCRIPTION_LENGTH[0]:
        st.warning(f"The description needs at least {DESCRIPTION_LENGTH[0]} characters.")
        return
    if uploaded_file.size > MAX_FILE_SIZE_BYTES:
        st.error("This file is larger than 1 GB. Please upload a smaller file.")
        return

    publish(
        uploaded_file,
        {
            "title": title,
            "description": description,
            "category_id": categories[category],
            "language": language,
            "release_rights": RELEASE_RIGHTS[rights],
        },
    )


def publish(uploaded_file, fields: dict[str, str]) -> None:
    """Stream the craft to the backend and open the gallery on success."""
    uploaded_file.seek(0)
    content_type = uploaded_file.type or "application/octet-stream"
    body = MultipartEncoder({**fields, "file": (uploaded_file.name, uploaded_file, content_type)})
    with st.spinner("Publishing your craft..."):
        response = post(
            "/crafts",
            data=body,
            headers={**auth_headers(), "Content-Type": body.content_type},
            timeout=UPLOAD_TIMEOUT,
        )
    if response is None:
        return
    if response.ok:
        st.switch_page("pages/2_Community_Gallery.py")
    if response.status_code == 401:
        expire_session()
    st.error(error_message(response, "Upload failed. Please try again."))


# ── Page ──────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="Craft Connect | Share Your Craft", page_icon="✨", layout="wide")
display_header()
if st.session_state.pop("session_expired", False):
    st.warning("Your session has expired. Please sign in again.")
if st.session_state.get("authenticated"):
    show_uploader()
else:
    show_auth_form()
