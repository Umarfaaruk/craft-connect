"""
Craft Connect home page.

Run from this directory with ``streamlit run home.py``.
"""

import streamlit as st

from utils import display_header

st.set_page_config(page_title="Craft Connect | Home", page_icon="✨", layout="wide")
display_header()

# ── Hero ──
st.title("Craft Connect", text_alignment="center")
st.markdown("Preserving Traditional Crafts & Cultural Heritage", text_alignment="center")
st.divider()

# ── About Swecha ──
st.markdown(
    """
<div style='text-align: center; max-width: 900px; margin: 0 auto 3rem;'>
    <h2 style='margin-bottom: 1.5rem;'>About Swecha</h2>
    <p style='font-size: 1.05rem; line-height: 1.9; margin-bottom: 1.5rem;'>
        Swecha is a free and open source software organization dedicated to preserving and promoting
        our rich cultural heritage through technology. We believe in making traditional knowledge
        accessible to everyone while maintaining its authenticity and value.
    </p>
    <p style='font-size: 1.05rem; line-height: 1.9;'>
        Our mission is to bridge the gap between traditional knowledge and modern technology,
        ensuring that the wisdom of our ancestors is preserved and passed down to future generations
        in accessible digital formats.
    </p>
</div>
""",
    unsafe_allow_html=True,
)

st.divider()

# ── Our Tradition ──
st.markdown(
    """
<div style='text-align: center; max-width: 900px; margin: 0 auto 3rem;'>
    <h2 style='margin-bottom: 1.5rem;'>Our Tradition</h2>
    <p style='font-size: 1.05rem; line-height: 1.9; margin-bottom: 1.5rem;'>
        Traditional crafts represent the wisdom and creativity of our ancestors. From handwoven textiles
        to pottery, from folk art to traditional architecture, each craft tells a story of our heritage.
    </p>
    <p style='font-size: 1.05rem; line-height: 1.9;'>
        Craft Connect is our initiative to document, preserve, and celebrate these traditional crafts
        for future generations.
    </p>
</div>
""",
    unsafe_allow_html=True,
)

st.divider()

# ── Call to Action ──
st.markdown(
    """
<div style='text-align: center; max-width: 900px; margin: 0 auto 2rem;'>
    <h3>Join Us in Preserving Our Heritage</h3>
    <p style='font-size: 1.05rem; line-height: 1.9;'>
        Contribute by sharing your traditional crafts, stories, music, and knowledge.
        Every contribution helps preserve our cultural heritage for future generations.
    </p>
</div>
""",
    unsafe_allow_html=True,
)

_, col_share, col_gallery, _ = st.columns([1, 1, 1, 1])
with col_share:
    if st.button("Share Your Craft", type="primary", width="stretch"):
        st.switch_page("pages/1_Share_Craft.py")
with col_gallery:
    if st.button("View Gallery", width="stretch"):
        st.switch_page("pages/2_Community_Gallery.py")
