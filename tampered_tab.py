"""Tab 1 (LIVE): Tampered & Misplaced Battery Control Tower.

Sub-tabs:
1. Overview & Alerts     -> KPIs, Action Cards, OEM & Partner-Type charts, Tamper reason breakdown
2. Battery History (360) -> Full chronological move history (Partner, USC, Zone, FOM, timestamps)
3. Zone / FOM / Partner  -> Hierarchical risk leaderboard, USC involvement, WhatsApp escalation text
4. Add / Append Data     -> Single entry (auto-lookup), Safe FOM Raw append (deduped), Live Sheet sync
5. Full Table            -> All 28 canonical columns matching user's tracker + CSV download
"""

from __future__ import annotations

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from config import PARTNER_TYPE_LABELS, TAMPERED_COLUMNS
from services.analytics import (
    battery_360_history,
    build_action_alerts,
    generate_escalation_text,
    oem_breakdown,
    partner_risk_leaderboard,
    partner_type_breakdown,
    unique_batteries_df,
    usc_breakdown,
    zone_fom_breakdown,
)
from services.fom_engine import (
    append_fom_raw_safely,
    enrich_tampered_df,
    lookup_battery,
    normalize_id,
    normalize_oem,
)
from services.sheets_client import (
    read_uploaded_table,
    save_fom_raw_data,
    save_tampered_data,
)


def _render_kpi_card(label: str, value: str | int, sub: str, accent: str = "#16a34a") -> str:
    return (
        f'<div class="bs-kpi" style="border-top:3px solid {accent};">'
        f'<div class="bs-kpi-label">{label}</div>'
        f'<div class="bs-kpi-value">{value}</div>'
        f'<div class="bs-kpi-sub">{sub}</div>'
        f"</div>"
    )


def _render_kpis(filtered_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    base = unique_batteries_df(filtered_df)
    total_unique = len(base)
    total_rows = len(filtered_df)
    matched = int((base["Match Status"] == "MATCHED").sum()) if not base.empty else 0
    unmatched = total_unique - matched
    duplicates = int((filtered_df["Duplicate Check"] == "DUPLICATE").sum()) if not filtered_df.empty else 0
    partners = base["Last partner"].replace("", pd.NA).dropna().nunique() if not base.empty else 0
    normal_cnt = int((base["Partner Type (Auto)"] == "partnerSwapStation").sum()) if not base.empty else 0
    coco_cnt = int(base["Partner Type (Auto)"].isin(["bsSwapStation", "copoSwapStation"]).sum()) if not base.empty else 0
    multi_moves = (
        int((pd.to_numeric(base["Total Moves in Raw (Auto)"], errors="coerce").fillna(0) > 1).sum())
        if not base.empty
        else 0
    )

    oem_tbl = oem_breakdown(filtered_df)
    top_oem = f"{oem_tbl.iloc[0]['OEM']}" if not oem_tbl.empty else "-"
    top_oem_sub = f"{int(oem_tbl.iloc[0]['Count'])} ({oem_tbl.iloc[0]['Share %']}%)" if not oem_tbl.empty else "0 cases"

    cols = st.columns(8)
    cards = [
        ("UNIQUE BATTERIES", total_unique, f"{total_rows} total rows", "#0f1b2d"),
        ("MATCHED IN RAW", matched, f"{unmatched} unmatched", "#16a34a" if unmatched == 0 else "#dc2626"),
        ("TOP OEM", top_oem, top_oem_sub, "#2563eb"),
        ("NORMAL PARTNERS", normal_cnt, "partnerSwapStation", "#0284c7"),
        ("COCO / COPO", coco_cnt, "bs & copo stations", "#7c3aed"),
        ("PARTNERS HIT", partners, "distinct partner IDs", "#ea580c"),
        ("MULTI-MOVE", multi_moves, "2+ moves in FOM raw", "#d97706"),
        ("DUPLICATES / RAW", duplicates, f"{len(raw_df)} raw history rows", "#dc2626" if duplicates else "#16a34a"),
    ]
    for col, (lbl, val, sub, acc) in zip(cols, cards):
        with col:
            st.markdown(_render_kpi_card(lbl, val, sub, acc), unsafe_allow_html=True)


def _render_overview(filtered_df: pd.DataFrame) -> None:
    if filtered_df.empty:
        st.info("No tampered battery rows match the current filters.")
        return

    base = unique_batteries_df(filtered_df)

    # Portal-style Action Cards ("Cases to action")
    st.markdown("#### Cases to action")
    alerts = build_action_alerts(filtered_df)
    if not alerts:
        st.success("All batteries matched, no duplicates, and no repeat-offender alerts under current filters.")
    else:
        shown = alerts[:6]
        for i in range(0, len(shown), 3):
            row_cols = st.columns(3)
            for col, item in zip(row_cols, shown[i : i + 3]):
                css_cls = {
                    "critical": "bs-alert-critical",
                    "watch": "bs-alert-watch",
                    "info": "bs-alert-info",
                }.get(item["severity"], "bs-alert-info")
                badge_cls = {
                    "critical": "bs-badge-red",
                    "watch": "bs-badge-amber",
                    "info": "bs-badge-blue",
                }.get(item["severity"], "bs-badge-blue")
                with col:
                    st.markdown(
                        f'<div class="bs-action-card {css_cls}">'
                        f'<div class="bs-card-top"><span class="bs-badge {badge_cls}">{item["badge"]}</span></div>'
                        f'<div class="bs-card-title">{item["title"]}</div>'
                        f'<div class="bs-card-sub">{item["subtitle"]}</div>'
                        f'<div class="bs-card-meta">{item["meta"]}</div>'
                        f"</div>",
                        unsafe_allow_html=True,
                    )

    st.markdown("")
    # Charts row 1: OEM Breakdown + Partner Type Comparison
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown("#### Which OEM has the most tampered batteries?")
        oem_df = oem_breakdown(filtered_df)
        chart_oem = (
            alt.Chart(oem_df)
            .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
            .encode(
                x=alt.X("Count:Q", title="Unique Batteries"),
                y=alt.Y("OEM:N", sort="-x", title=""),
                color=alt.Color(
                    "OEM:N",
                    legend=None,
                    scale=alt.Scale(range=["#0f1b2d", "#16a34a", "#2563eb", "#ea580c", "#7c3aed"]),
                ),
                tooltip=["OEM", "Count", "Share %"],
            )
            .properties(height=230)
        )
        st.altair_chart(chart_oem, width="stretch")
        st.dataframe(oem_df, width="stretch", hide_index=True)

    with c2:
        st.markdown("#### Normal Partner vs COCO / COPO")
        pt_df = partner_type_breakdown(filtered_df)
        chart_pt = (
            alt.Chart(pt_df)
            .mark_arc(innerRadius=55)
            .encode(
                theta=alt.Theta("Count:Q"),
                color=alt.Color(
                    "Partner Type:N",
                    scale=alt.Scale(range=["#0284c7", "#16a34a", "#7c3aed", "#94a3b8"]),
                ),
                tooltip=["Partner Type", "Count", "Share %"],
            )
            .properties(height=230)
        )
        st.altair_chart(chart_pt, width="stretch")
        st.dataframe(pt_df, width="stretch", hide_index=True)

    # Charts row 2: Tamper Type + Warranty + Zone/FOM Summary
    c3, c4 = st.columns([1.1, 1.1])
    with c3:
        st.markdown("#### Tamper Type Breakdown")
        tt = (
            base.groupby(["_tamper_clean", "_oem_clean"])
            .size()
            .reset_index(name="Count")
            .rename(columns={"_tamper_clean": "Tamper Type", "_oem_clean": "OEM"})
        )
        chart_tt = (
            alt.Chart(tt)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                x=alt.X("Count:Q", title="Batteries"),
                y=alt.Y("Tamper Type:N", sort="-x", title=""),
                color=alt.Color("OEM:N", title="OEM"),
                tooltip=["Tamper Type", "OEM", "Count"],
            )
            .properties(height=260)
        )
        st.altair_chart(chart_tt, width="stretch")

    with c4:
        st.markdown("#### Zone & FOM Summary")
        zf = zone_fom_breakdown(filtered_df)
        st.dataframe(zf, width="stretch", hide_index=True, height=260)


def _render_battery_history(filtered_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    st.markdown("#### Battery 360° History (Partner · USC · Zone · Timestamp)")
    st.caption(
        "Kisi bhi Battery ID ya Serial no. ko select ya search karo — FOM raw history mein jitne bhi moves hain, "
        "chronological order mein (Move #1 → Latest Move) dikh jaayenge."
    )

    all_ids = sorted(
        set(filtered_df["Battery ID"].replace("", pd.NA).dropna().tolist())
        | set(raw_df["Battery ID"].replace("", pd.NA).dropna().tolist())
    )
    if not all_ids:
        st.info("No battery IDs available yet.")
        return

    c1, c2 = st.columns([1.2, 1])
    with c1:
        selected_id = st.selectbox("Select Battery ID", options=all_ids, index=0)
    with c2:
        manual_query = st.text_input("...or search by Serial no. / Battery ID", placeholder="e.g. INCBZB5145E0928 or B910553")

    query = manual_query.strip() if manual_query.strip() else selected_id
    history_df, summary = battery_360_history(raw_df, query)

    if history_df.empty:
        st.warning(f"`{query}` FOM raw history mein abhi nahi mila. 'Add / Append Data' sub-tab mein latest FOM file upload karo.")
        return

    # Tampered metadata card if battery is in tampered list
    tampered_hit = filtered_df.loc[
        (filtered_df["Normalized ID (Helper)"] == normalize_id(summary["battery_id"]))
        | (filtered_df["Serial no."].apply(normalize_id) == normalize_id(query))
    ]
    if not tampered_hit.empty:
        t_row = tampered_hit.iloc[0]
        reported_moves = pd.to_numeric(t_row.get("Total Moves in Raw (Auto)", 1), errors="coerce")
        reported_moves = 1 if pd.isna(reported_moves) else int(reported_moves)
        if reported_moves > summary["total_moves"]:
            st.info(
                f"Note: Original tampered sheet says **{reported_moves} moves in raw**, "
                f"lekin abhi local FOM history mein **{summary['total_moves']} move(s)** loaded hain. "
                "Full FOM raw sheet upload karte hi saare purane moves yahan auto-appear ho jaayenge!"
            )

    mcols = st.columns(6)
    mcols[0].metric("Battery ID", summary["battery_id"])
    mcols[1].metric("Total Moves (Loaded)", summary["total_moves"])
    mcols[2].metric("Partners Touched", summary["distinct_partners"])
    mcols[3].metric("USCs Touched", summary["distinct_uscs"])
    mcols[4].metric("Last Partner", summary["last_partner"])
    mcols[5].metric("Last Zone / FOM", f"{summary['last_zone']} · {summary['last_fom']}")

    if not tampered_hit.empty:
        t_row = tampered_hit.iloc[0]
        st.markdown(
            f'<div class="bs-action-card bs-alert-watch" style="margin:8px 0 14px 0;">'
            f'<div class="bs-card-top"><span class="bs-badge bs-badge-red">TAMPERED RECORD</span>'
            f'<span style="font-size:12px;color:#475569;">Reported: {t_row["Date"]} · Warranty: {t_row["_warranty_clean"]}</span></div>'
            f'<div class="bs-card-title">{t_row["_oem_clean"]} · {t_row["_tamper_clean"]}</div>'
            f'<div class="bs-card-sub">Serial: {t_row["Serial no."]} · Station: {t_row["Last station / location"] or "-"} · Route: {t_row["Route"] or "-"}</div>'
            f'<div class="bs-card-meta">Remarks: {t_row["Remarks"] or "No remarks"}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

    # Visual journey breadcrumb
    journey_steps = [
        f"Move {r['Move #']}: **{r['Employee ID'] or '?'}** ({r['Assigned To / USC'] or 'No USC'} · {r['Status'] or '-'} · {r['Request Created At'] or '-'})"
        for _, r in history_df.iterrows()
    ]
    st.markdown("**Journey Timeline:** " + " → ".join(journey_steps))
    st.dataframe(history_df, width="stretch", hide_index=True)


def _render_partner_fom_risk(filtered_df: pd.DataFrame) -> None:
    if filtered_df.empty:
        st.info("No data available under current filters.")
        return

    st.markdown("#### Partner Risk Leaderboard (Zone · FOM · Partner Type · OEMs)")
    lb = partner_risk_leaderboard(filtered_df)
    st.dataframe(lb, width="stretch", hide_index=True)

    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown("#### Zone → FOM Breakdown")
        st.dataframe(zone_fom_breakdown(filtered_df), width="stretch", hide_index=True)
    with c2:
        st.markdown("#### USC / TFE Coverage")
        st.dataframe(usc_breakdown(filtered_df), width="stretch", hide_index=True)

    # One-click escalation message generator
    if not lb.empty:
        st.markdown("#### One-Click Follow-Up Message (WhatsApp / FOM Escalation)")
        chosen_partner = st.selectbox("Select Partner", options=lb["Partner ID"].tolist(), key="esc_partner")
        row = lb.loc[lb["Partner ID"] == chosen_partner].iloc[0]
        st.code(generate_escalation_text(row), language="text")


def _render_add_append_data(tampered_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    st.markdown("#### Safe Data Entry & Daily FOM Append (No Duplicates, No Broken Formulas)")
    mode_a, mode_b, mode_c = st.tabs(
        ["➕ Single Tampered Entry", "📥 Append FOM Raw (CSV / Excel)", "🔗 Live Google Sheet Guide"]
    )

    with mode_a:
        st.caption(
            "Sirf **Serial no.** ya **Battery ID** daalo — system turant FOM raw history se "
            "`Last partner`, `USC`, `Zone`, `FOM`, `OEM`, `Partner Type`, `Status`, aur `Total Moves` auto-fill kar dega."
        )
        lookup_input = st.text_input(
            "Enter Serial no. OR Battery ID to auto-lookup",
            placeholder="e.g. B910553 or INCBZB5145E0928",
            key="lookup_new_batt",
        )
        found_info = lookup_battery(raw_df, lookup_input) if lookup_input.strip() else {"found": False}
        latest = found_info.get("latest", {}) if found_info.get("found") else {}

        if lookup_input.strip():
            norm_q = normalize_id(latest.get("Battery ID", lookup_input))
            already_in = (
                (tampered_df["Battery ID"].apply(normalize_id) == norm_q)
                | (tampered_df["Serial no."].apply(normalize_id) == normalize_id(lookup_input))
            ).any()
            if already_in:
                st.warning(f"Duplicate Warning: `{norm_q}` pehle se Tampered list mein maujood hai!")
            if found_info.get("found"):
                st.success(
                    f"MATCHED in FOM Raw ({found_info['total_moves']} move(s)) · "
                    f"Last Partner: **{latest.get('Employee ID', '-')}** · "
                    f"Zone: **{latest.get('Zone ID', '-')}** · "
                    f"FOM: **{latest.get('FOM', '-')}** · "
                    f"USC: **{latest.get('Assigned To / USC', '-')}** · "
                    f"OEM: **{latest.get('Source Manufacturer', '-')}**"
                )
            else:
                st.info("Not found in current FOM raw history yet — entry save ho jaayegi as `NOT FOUND` aur raw upload karte hi auto-match ho jaayegi.")

        with st.form("add_tampered_form", clear_on_submit=True):
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                entry_date = st.date_input("Date", value=datetime.now().date())
                serial_val = st.text_input("Serial no.", value=str(latest.get("Serial no.", "")))
                battery_val = st.text_input("Battery ID", value=str(latest.get("Battery ID", "")))
            with fc2:
                oem_default = normalize_oem(latest.get("Source Manufacturer", ""))
                oem_val = st.text_input("OEM", value="" if oem_default == "UNKNOWN" else oem_default)
                tamper_val = st.selectbox(
                    "Tamper type",
                    options=[
                        "Mitti / soil filled",
                        "Parts missing",
                        "OOW TAMPERED BATTERY can wire damage",
                        "OOW TAMPERED BATTERY",
                        "Tempered dead battery",
                        "Battery top cover burn can wire damage",
                        "Tempered battery",
                        "Water / moisture damage",
                        "Misplaced / missing",
                        "Other",
                    ],
                )
                warranty_val = st.selectbox(
                    "Warranty",
                    options=["Out of warranty", "In warranty", "Unknown", "Unspecified"],
                )
            with fc3:
                station_val = st.text_input(
                    "Last station / location",
                    value=str(latest.get("Last station / location", "Mundka 109")),
                )
                route_val = st.text_input("Route", value=str(latest.get("Route", "")))
                remarks_val = st.text_input("Remarks", placeholder="Optional physical inspection notes")

            submitted = st.form_submit_button("Save Tampered Entry", type="primary")
            if submitted:
                if not serial_val.strip() and not battery_val.strip():
                    st.error("Kam se kam Serial no. ya Battery ID dalna zaroori hai.")
                else:
                    new_row = {col: "" for col in TAMPERED_COLUMNS}
                    new_row.update(
                        {
                            "Date": entry_date.strftime("%d-%b-%Y"),
                            "Serial no.": serial_val.strip(),
                            "Battery ID": normalize_id(battery_val),
                            "OEM": normalize_oem(oem_val) if oem_val.strip() else "",
                            "Tamper type": tamper_val,
                            "Warranty": warranty_val,
                            "Last partner": str(latest.get("Employee ID", "")),
                            "Last station / location": station_val.strip(),
                            "Route": route_val.strip().upper(),
                            "Reported by": str(latest.get("Assigned To / USC", "")),
                            "Remarks": remarks_val.strip(),
                        }
                    )
                    updated_tampered = pd.concat(
                        [tampered_df, pd.DataFrame([new_row])],
                        ignore_index=True,
                    )
                    enriched = enrich_tampered_df(updated_tampered, raw_df)
                    save_tampered_data(enriched)
                    st.success("Entry saved & auto-enriched! Dashboard refresh ho raha hai...")
                    st.rerun()

    with mode_b:
        st.caption(
            "Roz ka naya FOM data (CSV/Excel) yahan upload karo. "
            "**Smart dedup key** (`Battery ID + Serial + Request Created At + Employee ID + Status`) "
            "sirf **naye unique moves** append karega — overlapping data paste karne se bhi koi issue nahi aayega!"
        )
        source_tag = st.text_input("Source Tag / Batch Label", value=f"FOM_{datetime.now().strftime('%d%b%Y')}")
        uploaded_raw = st.file_uploader(
            "Upload FOM Raw CSV or Excel",
            type=["csv", "xlsx", "xls"],
            key="fom_raw_uploader",
        )
        if uploaded_raw is not None:
            try:
                incoming_df = read_uploaded_table(uploaded_raw)
                st.write(f"Preview ({len(incoming_df)} rows detected):")
                st.dataframe(incoming_df.head(5), width="stretch", hide_index=True)

                if st.button("Safely Merge Into FOM Raw History", type="primary"):
                    merged, added, skipped = append_fom_raw_safely(raw_df, incoming_df, source_tag=source_tag)
                    save_fom_raw_data(merged)
                    re_enriched = enrich_tampered_df(tampered_df, merged)
                    save_tampered_data(re_enriched)
                    st.success(
                        f"Done! **{added} naye moves added**, **{skipped} duplicate rows skipped**. "
                        "Tampered sheet ke saare (Auto) columns refresh ho gaye!"
                    )
                    st.rerun()
            except Exception as exc:
                st.error(f"File read error: {exc}")

    with mode_c:
        st.markdown(
            """
            **Live Google Sheet se connect karne ke 2 simple tareeke:**

            1. **Quick Live Read (5-min auto-refresh — bina API key ke):**
               - Google Sheet mein **Share → Anyone with the link (Viewer)** karo.
               - Sheet URL se ID aur tab ka `gid` nikalo:
                 `https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv&gid=<TAB_GID>`
               - `config.py` ke `GOOGLE_SHEET_URLS["tampered"]` aur `GOOGLE_SHEET_URLS["fom_raw"]` mein paste kar do!
               - Dashboard har **5 minute** mein automatic live data fetch karega.

            2. **Private Sheet + 2-Way Write-Back (Google Service Account / `gspread`):**
               - Jab tum chaho ki dashboard se save ki hui tampered entries seedha Google Sheet mein bhi likhi jayein, tab hum `gspread` + `.streamlit/secrets.toml` add kar denge (next step mein).
            """
        )


def _render_full_table(filtered_df: pd.DataFrame) -> None:
    st.markdown("#### Full Tampered & Misplaced Table (All 28 Canonical Columns)")
    export_df = filtered_df[[c for c in TAMPERED_COLUMNS if c in filtered_df.columns]].copy()
    st.dataframe(export_df, width="stretch", hide_index=True, height=440)
    st.download_button(
        "Download Filtered CSV",
        data=export_df.to_csv(index=False).encode("utf-8"),
        file_name=f"tampered_batteries_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
        mime="text/csv",
    )


def render_tampered_tab(filtered_df: pd.DataFrame, full_tampered_df: pd.DataFrame, raw_df: pd.DataFrame) -> None:
    """Main entry point for Tab 1: Tampered & Misplaced Batteries."""
    _render_kpis(filtered_df, raw_df)
    st.markdown("")

    sub_overview, sub_history, sub_risk, sub_add, sub_table = st.tabs(
        [
            "Overview & Alerts",
            "Battery History (360°)",
            "Zone / FOM / Partner Risk",
            "Add / Append Data",
            "Full Table",
        ]
    )
    with sub_overview:
        _render_overview(filtered_df)
    with sub_history:
        _render_battery_history(filtered_df, raw_df)
    with sub_risk:
        _render_partner_fom_risk(filtered_df)
    with sub_add:
        _render_add_append_data(full_tampered_df, raw_df)
    with sub_table:
        _render_full_table(filtered_df)
