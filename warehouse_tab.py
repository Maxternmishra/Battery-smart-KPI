"""Tab: Warehouse Inward & Ageing (e.g. Mundka 109)."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from services.sheets_client import read_uploaded_table
from tabs.ui_helpers import render_kpi_card, render_source_banner


def render_warehouse_tab(df: pd.DataFrame, source_label: str, is_demo: bool) -> None:
    render_source_banner("Warehouse Inward & Ageing", source_label, is_demo)

    with st.expander("Upload your own Warehouse CSV / Excel (optional)", expanded=False):
        up = st.file_uploader("Upload Warehouse Sheet", type=["csv", "xlsx", "xls"], key="up_wh")
        if up is not None:
            st.session_state["uploaded_wh_df"] = read_uploaded_table(up)
            st.success("Loaded uploaded Warehouse data! Refreshing...")
            st.rerun()

    if df.empty:
        st.info("No warehouse items match current filters.")
        return

    in_transit = int((df["WH Status"] == "In Transit").sum())
    at_wh = int((df["WH Status"] == "At Warehouse").sum())
    pending = int((df["WH Status"] == "Pending Inward").sum())
    tampered = int((df["Tampered Flag"].str.lower() == "yes").sum())
    avg_age = round(pd.to_numeric(df["Ageing (h)"], errors="coerce").dropna().mean(), 1) if "Ageing (h)" in df.columns else 0

    cols = st.columns(5)
    cards = [
        ("TOTAL TRACKED", len(df), "assets in pipeline", "#0f1b2d"),
        ("IN TRANSIT TO WH", in_transit, "picked by USC", "#2563eb"),
        ("AT WAREHOUSE", at_wh, "inward completed", "#16a34a"),
        ("PENDING INWARD", pending, "needs WH scan", "#dc2626" if pending else "#16a34a"),
        ("TAMPERED / AVG AGE", f"{tampered} · {avg_age}h", "tampered count · hrs", "#d97706"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)

    st.markdown("")
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.markdown("#### Warehouse Pipeline Table")
        show_cols = [c for c in df.columns if not c.startswith("_")]
        st.dataframe(df[show_cols], width="stretch", hide_index=True, height=340)
    with c2:
        st.markdown("#### Ageing by Asset (hours)")
        ch = (
            alt.Chart(df)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                x=alt.X("Ageing (h):Q", title="Hours since pickup"),
                y=alt.Y("Asset ID:N", sort="-x", title=""),
                color=alt.Color("WH Status:N"),
                tooltip=["Asset ID", "WH Status", "Ageing (h)", "Tampered Flag", "FOM"],
            )
            .properties(height=340)
        )
        st.altair_chart(ch, width="stretch")
