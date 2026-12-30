"""Tab: Quiet Stations (no swap >= 60 min during open hours)."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from config import PARTNER_TYPE_LABELS, QUIET_STATION_MINUTES
from services.sheets_client import read_uploaded_table
from tabs.ui_helpers import render_kpi_card, render_source_banner


def render_quiet_tab(df: pd.DataFrame, source_label: str, is_demo: bool) -> None:
    render_source_banner(f"Quiet Stations (≥ {QUIET_STATION_MINUTES} min no swap)", source_label, is_demo)

    with st.expander("Upload your own Quiet Stations CSV / Excel (optional)", expanded=False):
        up = st.file_uploader("Upload Quiet Stations", type=["csv", "xlsx", "xls"], key="up_quiet")
        if up is not None:
            st.session_state["uploaded_quiet_df"] = read_uploaded_table(up)
            st.success("Loaded uploaded Quiet Stations! Refreshing...")
            st.rerun()

    if df.empty:
        st.success("Zero quiet stations under current filters!")
        return

    out = df.copy()
    out["Partner Type Label"] = out["Partner Type"].map(lambda x: PARTNER_TYPE_LABELS.get(str(x).strip(), str(x)))
    out["Mins Since Last Swap"] = pd.to_numeric(out["Mins Since Last Swap"], errors="coerce").fillna(0)

    total = len(out)
    normal_cnt = int((out["Partner Type Label"] == "Normal Partner").sum())
    coco_cnt = int(out["Partner Type Label"].isin(["COCO (BS Station)", "COPO Station"]).sum())
    linked = int((out["Linked Ticket"].fillna("").astype(str).str.strip() != "").sum())
    unlinked = total - linked
    max_quiet = int(out["Mins Since Last Swap"].max()) if total else 0

    cols = st.columns(5)
    cards = [
        ("QUIET STATIONS", total, f"≥ {QUIET_STATION_MINUTES} min idle", "#d97706"),
        ("NORMAL PARTNERS", normal_cnt, "partnerSwapStation", "#0284c7"),
        ("COCO / COPO", coco_cnt, "bs & copo stations", "#7c3aed"),
        ("TICKET LINKED", linked, f"{unlinked} without ticket", "#16a34a" if unlinked == 0 else "#dc2626"),
        ("LONGEST SILENCE", f"{max_quiet} min", "check station power", "#dc2626"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)

    st.markdown("")
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.markdown("#### Stations Needing Call / Check")
        st.dataframe(out.sort_values("Mins Since Last Swap", ascending=False), width="stretch", hide_index=True)
    with c2:
        st.markdown("#### Quiet Minutes by Station")
        ch = (
            alt.Chart(out)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                x=alt.X("Mins Since Last Swap:Q", title="Minutes since last swap"),
                y=alt.Y("Partner ID:N", sort="-x", title=""),
                color=alt.Color("Partner Type Label:N", title="Type"),
                tooltip=["Partner ID", "Station Name", "Mins Since Last Swap", "Linked Ticket", "Reason / Action"],
            )
            .properties(height=280)
        )
        st.altair_chart(ch, width="stretch")
