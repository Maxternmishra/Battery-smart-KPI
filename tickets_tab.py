"""Tab: Tickets Control Board — matches COCO Ops Control Tower video."""

from __future__ import annotations

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from services.sheets_client import read_uploaded_table
from tabs.ui_helpers import render_kpi_card, render_source_banner


def render_tickets_tab(df: pd.DataFrame, source_label: str, is_demo: bool) -> None:
    render_source_banner("Tickets Control Board", source_label, is_demo)

    with st.expander("Upload your own Tickets CSV / Excel (optional)", expanded=False):
        up = st.file_uploader("Upload Tickets", type=["csv", "xlsx", "xls"], key="up_tickets")
        if up is not None:
            st.session_state["uploaded_tickets_df"] = read_uploaded_table(up)
            st.success("Loaded uploaded Tickets! Refreshing...")
            st.rerun()

    if df.empty:
        st.info("No tickets match current filters.")
        return

    total = len(df)
    open_now = int((df["Status"].str.lower() != "closed").sum())
    p01_open = int((df["Priority"].isin(["P0", "P1"]) & (df["Status"].str.lower() != "closed")).sum())
    breached = int((df["SLA Status"] == "TAT Breached").sum())
    unassigned = int((df["Status"].str.lower() == "unassigned").sum())
    partners = df["Partner ID"].nunique()
    closed = df.loc[df["Status"].str.lower() == "closed"]
    closed_in_tat = round((closed["SLA Status"] == "Closed in TAT").mean() * 100, 1) if not closed.empty else 100.0

    cols = st.columns(7)
    cards = [
        ("TICKETS", total, f"{open_now} open · {len(closed)} closed", "#0f1b2d"),
        ("OPEN NOW", open_now, "active queue", "#2563eb"),
        ("P0 / P1 OPEN", p01_open, "high priority", "#dc2626" if p01_open else "#16a34a"),
        ("TAT BREACHED", breached, "missed SLA", "#dc2626" if breached else "#16a34a"),
        ("UNASSIGNED", unassigned, "needs USC", "#f59e0b" if unassigned else "#16a34a"),
        ("PARTNERS", partners, "unique IDs", "#7c3aed"),
        ("CLOSED IN TAT", f"{closed_in_tat:.0f}%", f"{len(closed)} closed", "#16a34a"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)

    st.markdown("")
    st.markdown("#### Act now (oldest open tickets first)")
    open_df = df.loc[df["Status"].str.lower() != "closed"].sort_values(["Priority", "Age (h)"], ascending=[True, False])
    if open_df.empty:
        st.success("Zero open tickets!")
    else:
        shown = open_df.head(6)
        for i in range(0, len(shown), 3):
            rcols = st.columns(3)
            for col, (_, row) in zip(rcols, shown.iloc[i : i + 3].iterrows()):
                is_crit = row["Priority"] == "P0" or row["SLA Status"] == "TAT Breached"
                cls, badge_cls = ("bs-alert-critical", "bs-badge-red") if is_crit else ("bs-alert-watch", "bs-badge-amber")
                left_txt = f"{row['TAT Left (h)']:.1f}h left" if pd.notna(row["TAT Left (h)"]) and row["TAT Left (h)"] >= 0 else "BREACHED"
                with col:
                    st.markdown(
                        f'<div class="bs-action-card {cls}">'
                        f'<div class="bs-card-top">'
                        f'<span class="bs-badge {badge_cls}">{row["Priority"]} · {row["Ticket ID"]}</span>'
                        f'<span style="font-size:11px;font-weight:700;color:#334155;">{left_txt}</span>'
                        f"</div>"
                        f'<div class="bs-card-title">{row["Partner ID"]} · {row["Station Name"]}</div>'
                        f'<div class="bs-card-sub">{row["Issue"]}</div>'
                        f'<div class="bs-card-meta">Status: {row["Status"]} · USC: {row["Assigned USC"] or "Unassigned"} · FOM: {row["FOM"]}</div>'
                        f"</div>",
                        unsafe_allow_html=True,
                    )

    tb_board, tb_insights = st.tabs(["Ticket board", "Insights"])
    with tb_board:
        show_cols = [
            "Priority", "Ticket ID", "Partner ID", "Partner Type Label", "Station Name",
            "Zone ID", "FOM", "Issue", "Status", "SLA Status", "Age (h)", "TAT Left (h)",
            "Assigned USC", "Created At", "Closed At",
        ]
        present = [c for c in show_cols if c in df.columns]
        st.dataframe(df[present], width="stretch", hide_index=True, height=380)
        st.download_button(
            "Download Tickets CSV",
            data=df[present].to_csv(index=False).encode("utf-8"),
            file_name=f"tickets_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )

    with tb_insights:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### Tickets by Priority & Status")
            ch1 = (
                alt.Chart(df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("Priority:N", title=""),
                    y=alt.Y("count():Q", title="Tickets"),
                    color=alt.Color("Status:N"),
                    tooltip=["Priority", "Status", "count()"],
                )
                .properties(height=250)
            )
            st.altair_chart(ch1, width="stretch")
        with c2:
            st.markdown("#### Tickets by FOM & SLA Status")
            ch2 = (
                alt.Chart(df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("FOM:N", title=""),
                    y=alt.Y("count():Q", title="Tickets"),
                    color=alt.Color("SLA Status:N"),
                    tooltip=["FOM", "SLA Status", "count()"],
                )
                .properties(height=250)
            )
            st.altair_chart(ch2, width="stretch")
