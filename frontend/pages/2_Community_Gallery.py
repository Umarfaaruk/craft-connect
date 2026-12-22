"""Community gallery: shared crafts in a three-column grid."""

from urllib.parse import urlparse

import requests
import streamlit as st

from utils import auth_headers, display_header, error_message, get_backend_url

NUM_COLUMNS = 3
VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".webm", ".mkv")


def is_video(item: dict) -> bool:
    """Decide from the media type, or the URL path, whether a craft is a video."""
    media_type = item.get("media_type")
    if media_type:
        return media_type == "video"
    # Signed URLs carry a query string, so only look at the path.
    return urlparse(item.get("file_url") or "").path.lower().endswith(VIDEO_EXTENSIONS)


def render_craft(item: dict) -> None:
    """Render one craft card."""
    st.markdown(f"**{item.get('title') or 'Untitled Craft'}**")

    media_url = item.get("file_url")
    if media_url:
        try:
            if is_video(item):
                st.video(media_url)
            else:
                st.image(media_url, width="stretch")
        except Exception:  # a broken file must not take down the whole gallery
            st.warning("This media could not be loaded.")

    st.write(item.get("description") or "No description provided.")
    user = item.get("user")
    author = user.get("name") if isinstance(user, dict) else None
    if author:
        st.caption(f"By: {author}")


def render_gallery() -> None:
    """Fetch the crafts and render the grid, or explain why it can't be shown."""
    try:
        with st.spinner("Loading gallery..."):
            response = requests.get(
                f"{get_backend_url()}/crafts", headers=auth_headers(), timeout=45
            )
    except requests.Timeout:
        st.error("The server is taking too long to respond. Please try again later.")
        return
    except requests.RequestException:
        st.error("Could not connect to the server. Please try again later.")
        return

    if response.status_code in (401, 403):
        st.info("Please sign in to view the gallery.")
        if st.button("Sign In", type="primary"):
            st.session_state["authenticated"] = False
            st.switch_page("pages/1_Share_Craft.py")
        return
    if not response.ok:
        st.error(error_message(response, "The gallery could not be loaded."))
        return

    crafts = response.json()
    if not crafts:
        st.info("The gallery is empty. Be the first to share your craft!")
        return

    for start in range(0, len(crafts), NUM_COLUMNS):
        row = crafts[start : start + NUM_COLUMNS]
        for column, craft in zip(st.columns(NUM_COLUMNS), row, strict=False):
            with column:
                render_craft(craft)


st.set_page_config(page_title="Craft Connect | Community Gallery", page_icon="✨", layout="wide")
display_header()
st.title("Community Gallery", text_alignment="center")
render_gallery()
