"""Shared UI helpers for consistent Control Tower cards & source badges."""

from __future__ import annotations

import streamlit as st


def render_kpi_card(label: str, value: str | int, sub: str, accent: str = "#16a34a") -> str:
    return (
        f'<div class="bs-kpi" style="border-top:3px solid {accent};">'
        f'<div class="bs-kpi-label">{label}</div>'
        f'<div class="bs-kpi-value">{value}</div>'
        f'<div class="bs-kpi-sub">{sub}</div>'
        f"</div>"
    )


def render_source_banner(tab_name: str, source_label: str, is_demo: bool) -> None:
    if is_demo:
        st.markdown(
            f'<div class="bs-source-demo">'
            f'<b>DEMO / SAMPLE PREVIEW</b> — <span>{tab_name}</span> abhi ready-made sample data dikha raha hai. '
            f'Neeche <b>Upload CSV/Excel</b> se ya left sidebar <b>Live Google Sheet URLs</b> se apna real sheet connect karte hi live ho jaayega.'
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="bs-source-live">'
            f'<b>● LIVE DATA</b> — <span>{tab_name}</span> source: <b>{source_label}</b>'
            f"</div>",
            unsafe_allow_html=True,
        )
