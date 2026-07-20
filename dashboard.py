"""
GeoVision AI — Streamlit Dashboard
Run with: streamlit run dashboard.py
"""

import os
from datetime import datetime

import requests
import pandas as pd
import streamlit as st

API_BASE = os.getenv("API_BASE", "http://localhost:8002")

st.set_page_config(page_title="GeoVision AI Dashboard", layout="wide")
st.title("🛰️ GeoVision AI — Satellite Image Intelligence Dashboard")

with st.sidebar:
    st.header("Settings")
    since_days = st.slider("History window (days)", min_value=1, max_value=730, value=90)
    st.button("🔄 Refresh now")


def fetch_json(path, params=None):
    try:
        resp = requests.get(f"{API_BASE}{path}", params=params, timeout=5)
        resp.raise_for_status()
        return resp.json(), None
    except Exception as e:
        return None, str(e)


HEALTH_ICON = {
    "healthy_dense_vegetation": "🟢",
    "moderate_vegetation": "🟡",
    "sparse_stressed_vegetation": "🟠",
    "minimal_no_vegetation": "🔴",
}

data, err = fetch_json("/regions/latest")

if err:
    st.error(f"Could not reach the API at {API_BASE}. Is `uvicorn api:app --port 8002` running?\n\nDetails: {err}")
else:
    regions = data.get("regions", [])
    if not regions:
        st.info("No region data yet. Run `geo_intelligence.py analyze` on some imagery to populate this.")
    else:
        cols = st.columns(min(4, len(regions)))
        for i, r in enumerate(regions):
            with cols[i % len(cols)]:
                icon = HEALTH_ICON.get(r["vegetation_health"], "⚪")
                st.metric(label=f"{icon} {r['region_id']}", value=f"NDVI {r['mean_ndvi']:.2f}")
                st.caption(r["vegetation_health"].replace("_", " ").title())

        st.divider()
        st.subheader("📊 Land Cover Breakdown")
        selected = st.selectbox("Select a region", [r["region_id"] for r in regions])
        selected_region = next(r for r in regions if r["region_id"] == selected)
        if selected_region.get("land_cover_pct"):
            lc_df = pd.DataFrame(
                list(selected_region["land_cover_pct"].items()), columns=["class", "pct"]
            )
            st.bar_chart(lc_df.set_index("class"))

        st.divider()
        st.subheader("📈 NDVI / NDWI History")
        hist, err2 = fetch_json(f"/region/{selected}/history", {"since_days": since_days})
        if err2:
            st.warning(f"Could not load history: {err2}")
        elif hist and hist.get("data"):
            df = pd.DataFrame(hist["data"])
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.set_index("timestamp")
            st.line_chart(df[["mean_ndvi", "mean_ndwi", "mean_ndbi"]])
        else:
            st.info("No history yet for this region.")

        st.divider()
        st.subheader("🔥 Detected Change Events")
        changes, err3 = fetch_json(f"/region/{selected}/changes", {"since_days": since_days})
        if err3:
            st.warning(f"Could not load change events: {err3}")
        elif changes and changes.get("changes"):
            st.dataframe(pd.DataFrame(changes["changes"]), use_container_width=True)
        else:
            st.info("No change events recorded yet for this region.")

st.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · API: {API_BASE}")
