"""Executive Summary Control Tower — single-screen health across ALL ops tabs."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from services.analytics import oem_breakdown, unique_batteries_df
from services.ops_engines import build_fom_scorecard
from tabs.ui_helpers import render_kpi_card


def render_summary_tab(
    tampered_df: pd.DataFrame,
    service_df: pd.DataFrame,
    tfe_df: pd.DataFrame,
    tickets_df: pd.DataFrame,
    wh_df: pd.DataFrame,
    quiet_df: pd.DataFrame,
) -> None:
    t_base = unique_batteries_df(tampered_df) if not tampered_df.empty else pd.DataFrame()
    t_unique = len(t_base)
    t_unmatched = int((t_base["Match Status"] != "MATCHED").sum()) if not t_base.empty else 0

    s_open = int((~service_df["Status"].str.lower().isin(["picked - to wh", "at warehouse"])).sum()) if not service_df.empty else 0
    s_not_created = int((service_df["Status"].str.lower() == "task not created").sum()) if not service_df.empty else 0
    s_breached = int((service_df["TAT Status"] == "TAT Breached").sum()) if not service_df.empty else 0
    s_repeat = int(service_df["Repeat Request"].str.startswith("YES").sum()) if not service_df.empty else 0

    k_open = int((tickets_df["Status"].str.lower() != "closed").sum()) if not tickets_df.empty else 0
    k_p01 = int((tickets_df["Priority"].isin(["P0", "P1"]) & (tickets_df["Status"].str.lower() != "closed")).sum()) if not tickets_df.empty else 0
    closed_k = tickets_df.loc[tickets_df["Status"].str.lower() == "closed"] if not tickets_df.empty else pd.DataFrame()
    k_tat_pct = round((closed_k["SLA Status"] == "Closed in TAT").mean() * 100, 0) if not closed_k.empty else 100

    tfe_active = int((~tfe_df["Live Status"].str.contains("No live", case=False, na=False)).sum()) if not tfe_df.empty else 0
    tfe_noping = int(tfe_df["Live Status"].str.contains("No live", case=False, na=False).sum()) if not tfe_df.empty else 0
    tfe_ghost = int((tfe_df["Ghost Flag"] != "").sum()) if not tfe_df.empty else 0

    wh_pending = int((wh_df["WH Status"] == "Pending Inward").sum()) if not wh_df.empty else 0
    quiet_cnt = len(quiet_df) if not quiet_df.empty else 0

    cols = st.columns(8)
    cards = [
        ("TAMPERED (REAL)", t_unique, f"{t_unmatched} unmatched", "#0f1b2d"),
        ("OPEN PICKUPS", s_open, f"{s_not_created} task not created", "#ea580c"),
        ("PICKUP BREACHED", s_breached, f"{s_repeat} repeat req rows", "#dc2626" if s_breached else "#16a34a"),
        ("OPEN TICKETS", k_open, f"{k_p01} open P0/P1", "#2563eb"),
        ("CLOSED IN TAT", f"{int(k_tat_pct)}%", "tickets SLA health", "#16a34a"),
        ("TFE LIVE GPS", f"{tfe_active}/{len(tfe_df)}", f"{tfe_noping} no ping · {tfe_ghost} risk", "#0284c7"),
        ("WH PENDING INWARD", wh_pending, f"{len(wh_df)} tracked items", "#7c3aed"),
        ("QUIET STATIONS", quiet_cnt, "no swap ≥ 60 min", "#d97706"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)

    st.markdown("")
    st.markdown("#### Priority Focus Right Now")
    focus_cols = st.columns(3)
    alerts = [
        (
            "critical",
            "ACTION · PICKUPS",
            f"{s_not_created} pickup(s) without task · {s_breached} breached",
            "Create missing pickup tasks & chase assigned USCs immediately.",
            f"Repeat partner requests flagged: {s_repeat}",
        ),
        (
            "watch",
            "ACTION · TFE LOCATION",
            f"{tfe_noping} USC without live GPS · {tfe_ghost} ghost-pickup check",
            "Call USCs with missing live location before dispatching new pickups.",
            "300m hub proximity monitored on TFE Activities tab.",
        ),
        (
            "info",
            "ACTION · TAMPERED + QUIET",
            f"{t_unique} tampered batteries · {quiet_cnt} quiet stations",
            "Focus on P6017 (3), P1633 (2), P1802 (2) and stations quiet >60 min.",
            "Tampered tab uses 100% real data; connect live sheets for other tabs.",
        ),
    ]
    for col, (sev, badge, title, sub, meta) in zip(focus_cols, alerts):
        cls_map = {"critical": ("bs-alert-critical", "bs-badge-red"), "watch": ("bs-alert-watch", "bs-badge-amber"), "info": ("bs-alert-info", "bs-badge-blue")}
        card_cls, badge_cls = cls_map[sev]
        with col:
            st.markdown(
                f'<div class="bs-action-card {card_cls}">'
                f'<div class="bs-card-top"><span class="bs-badge {badge_cls}">{badge}</span></div>'
                f'<div class="bs-card-title">{title}</div>'
                f'<div class="bs-card-sub">{sub}</div>'
                f'<div class="bs-card-meta">{meta}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )

    st.markdown("")
    c1, c2 = st.columns([1.35, 1])
    with c1:
        st.markdown("#### FOM Scorecard (Cross-Tab Leaderboard)")
        sc = build_fom_scorecard(tampered_df, service_df, tickets_df)
        st.dataframe(sc, width="stretch", hide_index=True)

    with c2:
        st.markdown("#### Tampered OEM Share (Real Data)")
        oem_df = oem_breakdown(tampered_df)
        if not oem_df.empty:
            chart = (
                alt.Chart(oem_df)
                .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
                .encode(
                    x=alt.X("Count:Q", title="Batteries"),
                    y=alt.Y("OEM:N", sort="-x", title=""),
                    color=alt.Color("OEM:N", legend=None, scale=alt.Scale(range=["#0f1b2d", "#16a34a", "#2563eb"])),
                    tooltip=["OEM", "Count", "Share %"],
                )
                .properties(height=210)
            )
            st.altair_chart(chart, width="stretch")
        else:
            st.info("No tampered records under current filter.")
