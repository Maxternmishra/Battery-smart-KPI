"""Tab: Battery & Charger Service (Normal Partner + COCO) — matches video portal layout."""

from __future__ import annotations

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from services.sheets_client import read_uploaded_table
from tabs.ui_helpers import render_kpi_card, render_source_banner


def _render_service_kpis(df: pd.DataFrame) -> None:
    total = len(df)
    waiting = int((~df["Status"].str.lower().isin(["picked - to wh", "at warehouse"])).sum()) if total else 0
    not_created = int((df["Status"].str.lower() == "task not created").sum()) if total else 0
    created = int((df["Status"].str.lower().isin(["task created", "usc on site"])).sum()) if total else 0
    picked = int((df["Status"].str.lower().isin(["picked - to wh", "at warehouse"])).sum()) if total else 0
    breached = int((df["TAT Status"] == "TAT Breached").sum()) if total else 0
    picked_in_tat = int((df["TAT Status"] == "Picked in TAT").sum()) if total else 0
    repeat_cnt = int(df["Repeat Request"].str.startswith("YES").sum()) if total else 0

    cols = st.columns(8)
    cards = [
        ("TOTAL REQUESTS", total, "Normal + COCO", "#0f1b2d"),
        ("WAITING AT STATION", waiting, "needs pickup", "#2563eb"),
        ("TASK NOT CREATED", not_created, "create immediately", "#dc2626" if not_created else "#16a34a"),
        ("TASK CREATED", created, "assigned / on site", "#0284c7"),
        ("PICKED / TO WH", picked, "cleared from station", "#16a34a"),
        ("TAT BREACHED (>8H)", breached, "past pickup SLA", "#dc2626" if breached else "#16a34a"),
        ("PICKED IN TAT", picked_in_tat, "within 8h SLA", "#16a34a"),
        ("REPEAT REQUESTS", repeat_cnt, "same partner 2+ reqs", "#d97706"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)


def _render_pickups_to_chase(df: pd.DataFrame) -> None:
    pending = df.loc[~df["Status"].str.lower().isin(["picked - to wh", "at warehouse"])].copy()
    if pending.empty:
        st.success("All pickups cleared for this filter!")
        return

    pending = pending.sort_values(by=["TAT Hours Left"], ascending=True, na_position="last")
    st.markdown("#### Pickups to chase")
    shown = pending.head(9)
    for i in range(0, len(shown), 3):
        cols = st.columns(3)
        for col, (_, row) in zip(cols, shown.iloc[i : i + 3].iterrows()):
            tat_left = row["TAT Hours Left"]
            if pd.isna(tat_left):
                left_txt = "TAT -"
                cls, badge_cls = "bs-alert-info", "bs-badge-blue"
            elif tat_left < 0:
                left_txt = f"BREACHED {abs(tat_left):.1f}h"
                cls, badge_cls = "bs-alert-critical", "bs-badge-red"
            elif tat_left <= 2:
                left_txt = f"{tat_left:.1f}h left"
                cls, badge_cls = "bs-alert-watch", "bs-badge-amber"
            else:
                left_txt = f"{tat_left:.1f}h left"
                cls, badge_cls = "bs-alert-info", "bs-badge-blue"

            usc_txt = row["Assigned USC"] if str(row["Assigned USC"]).strip() else "No USC assigned — FOM to assign"
            rep_tag = f" · 🔁 {row['Repeat Request']}" if str(row["Repeat Request"]).startswith("YES") else ""
            with col:
                st.markdown(
                    f'<div class="bs-action-card {cls}">'
                    f'<div class="bs-card-top">'
                    f'<span class="bs-badge {badge_cls}">{row["Status"]}</span>'
                    f'<span style="font-size:11px;font-weight:700;color:#334155;">{left_txt}</span>'
                    f"</div>"
                    f'<div class="bs-card-title">{row["Partner ID"]} · {row["Station Name"]}</div>'
                    f'<div class="bs-card-sub">{row["Asset Type"]} ({row["Asset ID"]}) · {row["Issue"]}</div>'
                    f'<div class="bs-card-meta">{row["Partner Type Label"]} · {row["Zone ID"]} · {row["FOM"]} · USC: {usc_txt}{rep_tag}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )


def _render_service_table(df: pd.DataFrame) -> None:
    cols = [
        "Priority", "Partner ID", "Partner Type Label", "Asset Type", "Asset ID",
        "Status", "TAT Status", "TAT Hours Left", "Repeat Request",
        "Assigned USC", "FOM", "Zone ID", "Marked At", "USC Assigned At", "Picked At", "At WH At",
    ]
    present = [c for c in cols if c in df.columns]
    st.dataframe(df[present], width="stretch", hide_index=True, height=360)


def render_service_tab(df: pd.DataFrame, source_label: str, is_demo: bool) -> None:
    render_source_banner("Battery & Charger Service", source_label, is_demo)

    with st.expander("Upload your own Service Tasks CSV / Excel (optional)", expanded=False):
        up = st.file_uploader("Upload Service Tasks", type=["csv", "xlsx", "xls"], key="up_service")
        if up is not None:
            st.session_state["uploaded_service_df"] = read_uploaded_table(up)
            st.success("Loaded uploaded Service Tasks! Refreshing...")
            st.rerun()

    if df.empty:
        st.info("No service tasks match current filters.")
        return

    _render_service_kpis(df)
    st.markdown("")

    st_batt, st_chg, st_fom, st_repeat = st.tabs(["Batteries", "Chargers", "FOM-wise", "Repeat / New Requests"])
    with st_batt:
        bdf = df.loc[df["Asset Type"].str.lower() == "battery"]
        _render_pickups_to_chase(bdf)
        st.markdown("#### Battery Pickup Status Table")
        _render_service_table(bdf)

    with st_chg:
        cdf = df.loc[df["Asset Type"].str.lower() == "charger"]
        _render_pickups_to_chase(cdf)
        st.markdown("#### Charger Pickup Status Table")
        _render_service_table(cdf)

    with st_fom:
        st.markdown("#### FOM-wise Service Performance")
        fom_tbl = (
            df.groupby(["FOM", "Partner Type Label"])
            .agg(
                Total=("Task ID", "count"),
                Task_Not_Created=("Status", lambda s: int((s.str.lower() == "task not created").sum())),
                Picked=("Status", lambda s: int(s.str.lower().isin(["picked - to wh", "at warehouse"]).sum())),
                TAT_Breached=("TAT Status", lambda s: int((s == "TAT Breached").sum())),
                Repeat_Rows=("Repeat Request", lambda s: int(s.str.startswith("YES").sum())),
            )
            .reset_index()
        )
        st.dataframe(fom_tbl, width="stretch", hide_index=True)

        chart = (
            alt.Chart(df)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("FOM:N", title=""),
                y=alt.Y("count():Q", title="Tasks"),
                color=alt.Color("Status:N"),
                tooltip=["FOM", "Status", "count()"],
            )
            .properties(height=250)
        )
        st.altair_chart(chart, width="stretch")

    with st_repeat:
        st.markdown("#### Partners with Repeat / New Requests")
        rep_df = df.loc[df["Repeat Request"].str.startswith("YES")].copy()
        if rep_df.empty:
            st.success("No repeat requests detected under current filters.")
        else:
            st.warning(f"{rep_df['Partner ID'].nunique()} partner(s) raised multiple requests on the same asset category.")
            _render_service_table(rep_df)

    st.download_button(
        "Download Service Tasks CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"service_tasks_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
        mime="text/csv",
    )
