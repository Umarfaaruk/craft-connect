"""Community gallery: shared photos and videos in a three-column grid."""

import requests
import streamlit as st

from utils import (
    auth_headers,
    display_header,
    error_message,
    expire_session,
    fetch_categories,
    get_backend_url,
)

NUM_COLUMNS = 3
PAGE_SIZE = 12
MEDIA_TYPES = {"Photos": "image", "Videos": "video"}


def get(path: str, **params) -> requests.Response:
    return requests.get(
        f"{get_backend_url()}{path}", params=params, headers=auth_headers(), timeout=90
    )


def render_media(craft: dict) -> None:
    """Show the craft's file through a temporary URL, as the files are not public."""
    try:
        response = get(f"/crafts/{craft['uid']}/media-url")
        response.raise_for_status()
        url = response.json()["url"]
        if craft.get("media_type") == "video":
            st.video(url)
        else:
            st.image(url, width="stretch")
    except Exception:  # one broken file must not take down the whole gallery
        st.warning("This media could not be loaded.")


def render_craft(craft: dict) -> None:
    st.markdown(f"**{craft.get('title') or 'Untitled Craft'}**")
    render_media(craft)
    st.write(craft.get("description") or "No description provided.")
    author = craft.get("creator") or craft.get("username")
    if author:
        st.caption(f"By: {author}")


def go_to_page(number: int) -> None:
    st.session_state["gallery_page"] = number


def render_gallery() -> None:
    """Render the filters and one page of crafts, or explain why it can't be shown."""
    try:
        categories = fetch_categories()
        col_type, col_category = st.columns(2)
        media = col_type.selectbox(
            "Show", list(MEDIA_TYPES), on_change=go_to_page, args=(0,), key="gallery_media"
        )
        category = col_category.selectbox(
            "Category",
            list(categories),
            index=None,
            placeholder="All categories",
            on_change=go_to_page,
            args=(0,),
            key="gallery_category",
        )
        page = st.session_state.get("gallery_page", 0)
        params = {
            "media_type": MEDIA_TYPES[media],
            "skip": page * PAGE_SIZE,
            "limit": PAGE_SIZE + 1,  # one extra shows whether there is a next page
        }
        if category:
            params["category_id"] = categories[category]
        with st.spinner("Loading gallery..."):
            response = get("/crafts", **params)
            response.raise_for_status()
    except requests.HTTPError as exc:
        if exc.response.status_code in (401, 403):
            expire_session()
        st.error(error_message(exc.response, "The gallery could not be loaded."))
        return
    except requests.Timeout:
        st.error("The server is taking too long to respond. Please try again later.")
        return
    except requests.RequestException:
        st.error("Could not connect to the server. Please try again later.")
        return

    crafts = response.json()
    if not crafts:
        st.info("Nothing here yet. Be the first to share your craft!")

    for start in range(0, min(len(crafts), PAGE_SIZE), NUM_COLUMNS):
        row = crafts[start : min(start + NUM_COLUMNS, PAGE_SIZE)]
        for column, craft in zip(st.columns(NUM_COLUMNS), row, strict=False):
            with column:
                render_craft(craft)

    col_previous, _, col_next = st.columns([1, 3, 1])
    if page > 0:
        col_previous.button("Previous", on_click=go_to_page, args=(page - 1,), width="stretch")
    if len(crafts) > PAGE_SIZE:
        col_next.button("Next", on_click=go_to_page, args=(page + 1,), width="stretch")


st.set_page_config(page_title="Craft Connect | Community Gallery", page_icon="✨", layout="wide")
display_header()
st.title("Community Gallery", text_alignment="center")
if st.session_state.get("authenticated"):
    render_gallery()
else:
    st.info("Please sign in to view the gallery.")
    if st.button("Sign In", type="primary"):
        st.switch_page("pages/1_Share_Craft.py")
