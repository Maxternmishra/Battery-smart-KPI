"""Tab: TFE / USC Live Activities & Location Monitor (300m hub proximity + Ghost Pickup)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from services.sheets_client import read_uploaded_table
from tabs.ui_helpers import render_kpi_card, render_source_banner


def render_tfe_tab(df: pd.DataFrame, source_label: str, is_demo: bool) -> None:
    render_source_banner("TFE Activities & Live Location", source_label, is_demo)

    with st.expander("Upload your own TFE Location CSV / Excel (optional)", expanded=False):
        st.caption("Expected columns: `USC ID, TFE Name, FOM, Zone ID, Assigned Station, tfe_lat, tfe_lng, station_lat, station_lng, ping_age_min, task_status`")
        up = st.file_uploader("Upload TFE Location", type=["csv", "xlsx", "xls"], key="up_tfe")
        if up is not None:
            st.session_state["uploaded_tfe_df"] = read_uploaded_table(up)
            st.success("Loaded uploaded TFE locations! Refreshing...")
            st.rerun()

    if df.empty:
        st.info("No TFE records match current filters.")
        return

    total = len(df)
    on_site = int(df["Live Status"].str.contains("On site", case=False, na=False).sum())
    en_route = int(df["Live Status"].str.contains("En route", case=False, na=False).sum())
    stale = int(df["Live Status"].str.contains("Stale", case=False, na=False).sum())
    no_live = int(df["Live Status"].str.contains("No live", case=False, na=False).sum())
    ghost = int((df["Ghost Flag"] != "").sum())
    visits = int(pd.to_numeric(df.get("Visits Today", 0), errors="coerce").fillna(0).sum())

    cols = st.columns(7)
    cards = [
        ("TOTAL TFE / USC", total, "tracked today", "#0f1b2d"),
        ("ON SITE (≤300M)", on_site, "inside hub radius", "#16a34a"),
        ("EN ROUTE", en_route, "moving to station", "#2563eb"),
        ("STALE PING (>10M)", stale, "check internet / app", "#f59e0b"),
        ("NO LIVE LOCATION", no_live, "call him directly", "#dc2626" if no_live else "#16a34a"),
        ("GHOST PICKUP RISK", ghost, "picked far (>1km)", "#dc2626" if ghost else "#16a34a"),
        ("VISITS TODAY", visits, "completed check-ins", "#0284c7"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)

    st.markdown("")
    m1, m2 = st.columns([1.35, 1])
    with m1:
        st.markdown("#### Live TFE Map (Delhi-NCR)")
        map_pts = df.dropna(subset=["tfe_lat", "tfe_lng"]).copy()
        if not map_pts.empty:
            map_pts = map_pts.rename(columns={"tfe_lat": "lat", "tfe_lng": "lon"})
            st.map(map_pts[["lat", "lon", "_pin_color"]], color="_pin_color", size=120, zoom=10)
            st.caption("🟢 On site (≤300m) · 🔵 En route · 🟠 Stale ping (>10m) · 🔴 No live location")
        else:
            st.warning("No valid GPS coordinates available to plot.")

    with m2:
        st.markdown("#### Immediate Follow-Up")
        alerts = df.loc[
            df["Live Status"].str.contains("No live|Stale", case=False, na=False) | (df["Ghost Flag"] != "")
        ]
        if alerts.empty:
            st.success("All tracked TFE/USCs have fresh GPS pings and zero anomalies.")
        else:
            for _, row in alerts.iterrows():
                is_crit = ("No live" in row["Live Status"]) or (row["Ghost Flag"] != "")
                cls, badge_cls = ("bs-alert-critical", "bs-badge-red") if is_crit else ("bs-alert-watch", "bs-badge-amber")
                badge = row["Ghost Flag"] if row["Ghost Flag"] else row["Live Status"]
                dist_txt = f"{int(row['Distance to Hub (m)'])}m" if pd.notna(row["Distance to Hub (m)"]) else "N/A"
                st.markdown(
                    f'<div class="bs-action-card {cls}">'
                    f'<div class="bs-card-top"><span class="bs-badge {badge_cls}">{badge}</span>'
                    f'<span style="font-size:11px;color:#475569;">Dist: {dist_txt}</span></div>'
                    f'<div class="bs-card-title">{row["TFE Name"]} · {row["USC ID"]}</div>'
                    f'<div class="bs-card-sub">Assigned: {row["Assigned Station"]} · Status: {row["task_status"]}</div>'
                    f'<div class="bs-card-meta">Zone {row["Zone ID"]} · FOM {row["FOM"]}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )

    st.markdown("#### USC / TFE Activity & Proximity Log")
    show_cols = [
        "USC ID", "TFE Name", "Live Status", "Ghost Flag", "Distance to Hub (m)",
        "ping_age_min", "Assigned Station", "task_status", "Open Pickups", "Visits Today",
        "Zone ID", "FOM",
    ]
    present = [c for c in show_cols if c in df.columns]
    st.dataframe(df[present], width="stretch", hide_index=True)
