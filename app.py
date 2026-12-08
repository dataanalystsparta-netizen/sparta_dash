"""
Sparta Executive Sales Dashboard — modern visual refresh.
Preserves projection calculations at fixed default weights, agent/month filters, KPI logic, hybrid sources, attendance/SPD, and interactive concise tables.

- New dropdown "Select Agent (Monthly table)" appears in the Monthly KPI section.
- Default: "All Agents" (entire team). Selecting an agent filters the monthly table
  to that agent's rows (both application and portal data, when available from the merged master dataset).
- CRM Inbound Cancelled records are identified from Inbound Status, reported separately, and excluded from all other stage categories.
- CRM Quality Rework is included in Quality Pending; Potential Opportunity Rejected is included in Quality Cancelled.
- CRM Provisioning Status is reported separately as Completed, Pending, and Cancelled; provisioning cancellations do not enter Committed/Live.
- CRM Connectivity: Committed counts in both Provisioning Completed and Committed Rem.; legacy rows remain unclassified for Provisioning.
- Executive KPI cards use a compact two-row, multi-column layout.
- Executive KPI cards sit above the full-width Monthly KPI Breakdown, with Concise, Full KPI and Sunburst views selectable in one panel.
- Monthly KPI and Performance Breakdown use concise Applications / Pending / Cancelled / Live / Awaiting downstream views with expandable detail.
- Hybrid record keys are filled per row, so legacy Sparta / Sparta2 records still reconcile when CRM rows already contain _RecordKey.
- Concise outcome tables use mutually exclusive application-level outcomes for both sources; Welcome Done with no later-stage status is shown separately as Awaiting downstream.
"""

import logging
import re
import time
from collections import Counter
from datetime import datetime
from html import escape
from typing import List

import numpy as np
import pandas as pd
import streamlit as st
try:
    import plotly.graph_objects as go
except Exception:  # Keep the dashboard usable if Plotly is unavailable.
    go = None
import streamlit.components.v1 as components
import gspread
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ----------------------------------------------------------
# Basic logging
# ----------------------------------------------------------
logger = logging.getLogger("sparta_dash")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

# ==========================================================
# PAGE CONFIG
# ==========================================================
st.set_page_config(
    page_title="Sparta Sales Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================================
# GLOBAL DESIGN SYSTEM — modern, responsive, readable
# Styling only: all existing dashboard logic and components remain intact.
# ==========================================================
st.markdown(
    """
<style>
:root {
    --sparta-ink: #142033;
    --sparta-muted: #64748b;
    --sparta-line: #dce5f0;
    --sparta-panel: #ffffff;
    --sparta-accent: #0f9f91;
    --sparta-accent-dark: #087f75;
    --sparta-soft-blue: #eef4ff;
}

html, body, [class*="css"], [data-testid="stAppViewContainer"] {
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    color: var(--sparta-ink);
}
[data-testid="stAppViewContainer"] {
    background: linear-gradient(180deg, #f8fafd 0%, #f3f6fb 100%);
}
[data-testid="stHeader"] { background: transparent; }
.block-container {
    max-width: 1760px;
    padding-top: 1.35rem;
    padding-bottom: 2.4rem;
    padding-left: clamp(1rem, 2vw, 2.25rem);
    padding-right: clamp(1rem, 2vw, 2.25rem);
}
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #f8fafc 0%, #eef3fa 100%);
    border-right: 1px solid #dfe7f1;
}
[data-testid="stSidebar"] > div:first-child { padding-top: 1.25rem; }

/* Clear section hierarchy */
[data-testid="stHeading"] h1 {
    color: #12213a;
    letter-spacing: -0.035em;
    font-weight: 820;
}
[data-testid="stHeading"] h2,
[data-testid="stHeading"] h3 {
    color: #15243b;
    letter-spacing: -0.02em;
    font-weight: 780;
}
[data-testid="stHeading"] h3 {
    margin-top: 1.25rem;
    margin-bottom: 0.75rem;
    padding: 0.1rem 0 0.55rem 0.8rem;
    border-left: 4px solid #0f9f91;
    border-bottom: 1px solid #e3eaf3;
    line-height: 1.35;
}
[data-testid="stMarkdownContainer"] p { color: #43536b; }
[data-testid="stCaptionContainer"] p { color: #64748b; font-size: 0.78rem; line-height: 1.45; }

/* Filters and form controls */
[data-testid="stSelectbox"] label,
[data-testid="stDateInput"] label,
[data-testid="stNumberInput"] label,
[data-testid="stCheckbox"] label,
[data-testid="stRadio"] label,
[data-testid="stMultiSelect"] label {
    color: #34445d;
    font-size: 0.82rem;
    font-weight: 680;
}
[data-baseweb="select"] > div,
[data-baseweb="input"] > div,
[data-testid="stDateInput"] input,
[data-testid="stNumberInput"] input {
    border-color: #d6e0ed !important;
    border-radius: 10px !important;
    background: #ffffff !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.025);
}
[data-baseweb="select"] > div:focus-within,
[data-baseweb="input"] > div:focus-within,
[data-testid="stDateInput"] input:focus,
[data-testid="stNumberInput"] input:focus {
    border-color: #55b9af !important;
    box-shadow: 0 0 0 3px rgba(15, 159, 145, 0.12) !important;
}
[data-testid="stCheckbox"] { padding-top: 0.16rem; padding-bottom: 0.16rem; }
[data-testid="stCheckbox"] label > span:first-child { border-radius: 5px; }
.stButton button, [data-testid="stDownloadButton"] button {
    border-radius: 10px;
    font-weight: 680;
    border: 1px solid #d5dfed;
    transition: transform 120ms ease, box-shadow 120ms ease, border-color 120ms ease;
}
.stButton button:hover, [data-testid="stDownloadButton"] button:hover {
    border-color: #78c9c1;
    box-shadow: 0 5px 14px rgba(15, 23, 42, 0.08);
    transform: translateY(-1px);
}

/* Messages, dividers, built-in metric fallback */
[data-testid="stAlert"] { border-radius: 12px; border: 1px solid #dce5f0; }
[data-testid="stDivider"] { margin-top: 1.8rem; margin-bottom: 1.55rem; }
hr { border-color: #dce5f0 !important; opacity: 0.9; }
[data-testid="stMetric"] {
    border: 1px solid #dce5f0;
    border-radius: 14px;
    padding: 0.8rem 0.55rem !important;
    background: #ffffff;
    box-shadow: 0 5px 18px rgba(15, 23, 42, 0.045);
    text-align: center !important;
}
[data-testid="stMetricLabel"] {
    font-size: 0.66rem !important;
    font-weight: 750 !important;
    color: #5c6b80;
    text-transform: uppercase;
    letter-spacing: 0.055em;
}
[data-testid="stMetricValue"] { color: #13233c; font-weight: 820; }

/* Responsive spacing on smaller screens */
@media (max-width: 900px) {
    .block-container { padding-top: 0.8rem; }
    [data-testid="stHeading"] h3 { font-size: 1.05rem; }
}

/* Purpose-built executive UI components */
.sparta-section-heading { margin:1.35rem 0 .7rem; display:flex; flex-direction:column; gap:.16rem; }
.sparta-section-eyebrow { color:#0f9f91; font-size:.64rem; line-height:1.2; font-weight:850; letter-spacing:.15em; text-transform:uppercase; }
.sparta-section-title { color:#12213a; font-size:clamp(1.08rem,1.55vw,1.38rem); line-height:1.2; letter-spacing:-.035em; font-weight:850; }
.sparta-section-description { color:#68788d; font-size:.78rem; line-height:1.45; }
[data-testid="stVerticalBlockBorderWrapper"] { border:1px solid #dce5f0 !important; border-radius:17px !important; background:rgba(255,255,255,.86) !important; box-shadow:0 7px 22px rgba(15,23,42,.035) !important; }
.sparta-kpi-group { --group-accent:#0f9f91; margin:.28rem 0 .45rem; padding:.5rem .65rem .58rem; border:1px solid #dce5f0; border-top:2px solid var(--group-accent); border-radius:12px; background:linear-gradient(145deg,#fff 0%,#fbfdff 100%); box-shadow:0 3px 10px rgba(15,23,42,.025); }
.sparta-kpi-group.quality { --group-accent:#2563eb; }
.sparta-kpi-group.welcome { --group-accent:#7c3aed; }
.sparta-kpi-group.provisioning { --group-accent:#0d9488; }
.sparta-kpi-group.inbound { --group-accent:#9a3412; }
.sparta-kpi-group.live { --group-accent:#0f9f91; }
.sparta-kpi-group-head { display:flex; align-items:center; gap:.45rem; margin-bottom:.38rem; }
.sparta-kpi-group-mark { flex:0 0 25px; width:25px; height:25px; display:flex; align-items:center; justify-content:center; border-radius:8px; color:var(--group-accent); background:#edf5ff; font-size:.68rem; font-weight:900; }
.sparta-kpi-group-title { color:#172942; font-size:.78rem; line-height:1.12; font-weight:850; letter-spacing:-.015em; }
.sparta-kpi-group-subtitle { color:#8491a3; font-size:.54rem; font-weight:750; letter-spacing:.09em; text-transform:uppercase; margin-bottom:.08rem; }
.sparta-kpi-grid { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:.32rem; }
.sparta-kpi-grid.grid-3 { grid-template-columns:repeat(3,minmax(0,1fr)); }
.sparta-kpi-grid.grid-2 { grid-template-columns:repeat(2,minmax(0,1fr)); }
.sparta-kpi-grid.grid-1 { grid-template-columns:minmax(0,1fr); }
.sparta-kpi-grid.grid-5 { grid-template-columns:repeat(5,minmax(0,1fr)); }
.sparta-outcome-summary-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.65rem; margin:.4rem 0 .75rem; }
.sparta-outcome-summary { min-width:0; padding:.65rem .85rem; border:1px solid #e3eaf3; border-left:3px solid var(--outcome-accent); border-radius:11px; background:var(--outcome-tint); }
.sparta-outcome-label { color:#5f6f84; font-size:.65rem; font-weight:850; letter-spacing:.08em; text-transform:uppercase; }
.sparta-outcome-value { color:#14233b; margin-top:.12rem; font-size:1.35rem; line-height:1.05; font-weight:900; letter-spacing:-.04em; font-variant-numeric:tabular-nums; }
.sparta-outcome-share { color:var(--outcome-accent); margin-top:.14rem; font-size:.65rem; font-weight:750; }
.sparta-kpi-tile { min-width:0; padding:.4rem .5rem .38rem; border:1px solid #e6edf5; border-left:2px solid var(--tile-accent,#94a3b8); border-radius:8px; background:var(--tile-tint,#f8fafc); transition:border-color 140ms ease; }
.sparta-kpi-tile:hover { border-color:#cdd9e8; }
.sparta-kpi-label { color:#66758a; font-size:.56rem; line-height:1.18; font-weight:800; letter-spacing:.025em; text-transform:uppercase; white-space:normal; }
.sparta-kpi-value { color:#14233b; margin-top:.16rem; font-size:clamp(1rem,1.25vw,1.18rem); line-height:1; font-weight:880; letter-spacing:-.045em; font-variant-numeric:tabular-nums; }
.sparta-kpi-detail { color:var(--tile-accent,#64748b); margin-top:.14rem; font-size:.55rem; line-height:1.15; font-weight:700; }
[data-testid="stRadio"] > label { color:#586a80; font-size:.77rem; font-weight:750; }
[data-testid="stRadio"] [role="radiogroup"] { gap:.42rem; }
[data-testid="stRadio"] [role="radiogroup"] label { border:1px solid #dce5f0; border-radius:10px; padding:.43rem .7rem; background:#fff; }
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) { border-color:#7bcfc5; background:#effdfa; }
@media (max-width:1100px) { .sparta-kpi-grid,.sparta-kpi-grid.grid-3,.sparta-kpi-grid.grid-5 { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media (max-width:640px) { .sparta-kpi-group { padding:.42rem; border-radius:10px; } .sparta-kpi-grid,.sparta-kpi-grid.grid-3,.sparta-kpi-grid.grid-5 { grid-template-columns:repeat(2,minmax(0,1fr)); }
.sparta-outcome-summary-grid { grid-template-columns:repeat(3,minmax(0,1fr)); gap:.35rem; } .sparta-outcome-summary { padding:.55rem; } .sparta-outcome-value { font-size:1.1rem; }
.sparta-kpi-grid.grid-1 { grid-template-columns:minmax(0,1fr); } .sparta-kpi-grid.grid-2 { grid-template-columns:repeat(2,minmax(0,1fr)); } .sparta-kpi-tile { padding:.34rem .38rem; } .sparta-kpi-value { font-size:1rem; } .sparta-section-heading { margin-top:1rem; } }

/* Dashboard hero */
.sparta-hero {
    position: relative;
    overflow: hidden;
    border: 1px solid rgba(219, 234, 254, 0.22);
    border-radius: 22px;
    margin: 0 0 1.2rem 0;
    padding: 1.45rem 1.6rem 1.3rem 1.6rem;
    color: #f8fafc;
    background: radial-gradient(circle at 88% 0%, rgba(45, 212, 191, 0.25), transparent 26%),
                linear-gradient(118deg, #101a2d 0%, #183252 56%, #0d625f 100%);
    box-shadow: 0 14px 35px rgba(15, 23, 42, 0.12);
}
.sparta-hero::after {
    content: "";
    position: absolute;
    width: 260px;
    height: 260px;
    right: -115px;
    bottom: -190px;
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 50%;
    box-shadow: 0 0 0 28px rgba(255,255,255,0.025), 0 0 0 58px rgba(255,255,255,0.02);
    pointer-events: none;
}
.sparta-hero-top {
    display: flex;
    align-items: center;
    gap: 0.9rem;
    position: relative;
    z-index: 1;
}
.sparta-brand-mark {
    flex: 0 0 48px;
    width: 48px;
    height: 48px;
    display: flex;
    justify-content: center;
    align-items: center;
    color: #eafffb;
    font-size: 1.24rem;
    font-weight: 900;
    border-radius: 14px;
    border: 1px solid rgba(153, 246, 228, 0.45);
    background: linear-gradient(135deg, rgba(45,212,191,0.28), rgba(59,130,246,0.22));
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.15);
}
.sparta-hero-copy { min-width: 0; }
.sparta-eyebrow {
    color: #8ee6db;
    font-size: 0.67rem;
    font-weight: 800;
    letter-spacing: 0.17em;
    text-transform: uppercase;
    margin-bottom: 0.22rem;
}
.sparta-hero-title {
    color: #ffffff;
    font-size: clamp(1.45rem, 2.3vw, 2.05rem);
    line-height: 1.12;
    font-weight: 850;
    letter-spacing: -0.04em;
}
.sparta-hero-status {
    margin-left: auto;
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.45rem 0.72rem;
    border: 1px solid rgba(167, 243, 208, 0.27);
    border-radius: 999px;
    white-space: nowrap;
    color: #d5fff5;
    background: rgba(15, 118, 110, 0.26);
    font-size: 0.68rem;
    letter-spacing: 0.045em;
    font-weight: 780;
}
.sparta-status-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
    background: #5eead4;
    box-shadow: 0 0 0 4px rgba(94,234,212,0.12);
}
.sparta-hero-bottom {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.85rem;
    margin-top: 1rem;
    padding-top: 0.85rem;
    border-top: 1px solid rgba(226, 232, 240, 0.14);
    position: relative;
    z-index: 1;
}
.sparta-hero-description { color: #c5d4e8; font-size: 0.88rem; margin: 0; }
.sparta-funnel-chips { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; }
.sparta-funnel-chip {
    color: #e2e8f0;
    border: 1px solid rgba(226, 232, 240, 0.19);
    border-radius: 7px;
    padding: 0.28rem 0.52rem;
    background: rgba(255,255,255,0.055);
    font-size: 0.68rem;
    font-weight: 670;
}
@media (max-width: 640px) {
    .sparta-hero { padding: 1.1rem; border-radius: 16px; }
    .sparta-hero-status { display: none; }
    .sparta-hero-bottom { align-items: flex-start; }
    .sparta-brand-mark { width: 42px; height: 42px; flex-basis: 42px; }
}

/* Additional premium polish for the refreshed executive layout */
.sparta-section-heading { margin:1.15rem 0 .72rem; padding-bottom:.48rem; border-bottom:1px solid #e5ebf3; }
.sparta-section-eyebrow { color:#0d9488; letter-spacing:.17em; }
.sparta-section-title { font-size:clamp(1.12rem,1.55vw,1.42rem); }
.sparta-kpi-group { min-height:100%; margin:.18rem 0 .42rem; padding:.62rem .66rem .68rem; border-color:#d8e2ee; background:linear-gradient(155deg,#ffffff 0%,#f9fbfe 100%); box-shadow:0 7px 20px rgba(15,23,42,.045); }
.sparta-kpi-group-head { min-height:31px; margin-bottom:.48rem; }
.sparta-kpi-grid { gap:.38rem; }
.sparta-kpi-tile { min-height:62px; padding:.47rem .52rem .42rem; border-color:#e2eaf3; border-radius:9px; }
.sparta-kpi-label { font-size:.58rem; letter-spacing:.035em; }
.sparta-kpi-value { font-size:clamp(1.02rem,1.22vw,1.22rem); }
.sparta-layout-divider { height:1px; margin:1.05rem 0 .4rem; background:linear-gradient(90deg,transparent,#dbe5f0 10%,#dbe5f0 90%,transparent); }
[data-testid="stVerticalBlockBorderWrapper"] { border-color:#d9e3ef !important; box-shadow:0 8px 24px rgba(15,23,42,.045) !important; }
[data-testid="stRadio"] [role="radiogroup"] label { transition:background .14s ease,border-color .14s ease,box-shadow .14s ease; }
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) { border-color:#55b8ad; background:linear-gradient(180deg,#effdfa,#e7f8f5); box-shadow:0 2px 7px rgba(15,159,145,.08); }
[data-testid="stSidebar"] { box-shadow:5px 0 22px rgba(15,23,42,.025); }
.stButton button, [data-testid="stDownloadButton"] button { border-radius:11px; }
@media (max-width:1250px) {
  .sparta-kpi-grid,.sparta-kpi-grid.grid-3,.sparta-kpi-grid.grid-5 { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media (max-width:780px) {
  .sparta-section-heading { margin-top:.85rem; }
  .sparta-kpi-group { padding:.48rem; }
}

</style>
""",
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="sparta-hero">
      <div class="sparta-hero-top">
        <div class="sparta-brand-mark">S</div>
        <div class="sparta-hero-copy">
          <div class="sparta-eyebrow">Sparta · Performance Intelligence</div>
          <div class="sparta-hero-title">Executive Sales Dashboard</div>
        </div>
        <div class="sparta-hero-status"><span class="sparta-status-dot"></span> HYBRID DATA VIEW</div>
      </div>
      <div class="sparta-hero-bottom">
        <p class="sparta-hero-description">Applications, conversion, pipeline progress and sales productivity in one view.</p>
        <div class="sparta-funnel-chips">
          <span class="sparta-funnel-chip">Applications</span>
          <span class="sparta-funnel-chip">Quality</span>
          <span class="sparta-funnel-chip">Welcome</span>
          <span class="sparta-funnel-chip">Provisioning</span>
          <span class="sparta-funnel-chip">Committed / Live</span>
        </div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

def render_section_heading(eyebrow: str, title: str, description: str = "") -> None:
    """Render a consistent, compact section heading."""
    desc_html = f'<div class="sparta-section-description">{escape(description)}</div>' if description else ""
    st.markdown(
        f"""<div class="sparta-section-heading">
            <div class="sparta-section-eyebrow">{escape(eyebrow)}</div>
            <div class="sparta-section-title">{escape(title)}</div>
            {desc_html}
        </div>""",
        unsafe_allow_html=True,
    )


def classify_table_column(column: str, first_column: str = "", monthly: bool = False) -> str:
    """Map a displayed metric to its grouped-header compartment."""
    label = str(column)
    upper = label.upper()
    if monthly and label == "MONTH":
        return "PERIOD"
    if first_column and label == first_column and not monthly:
        return "TEAM MEMBER"
    if upper in {"APPLICATIONS", "TOTAL PRESENT", "SPD"}:
        return "ACTIVITY"
    if "PROJECTED" in upper or "FORECAST" in upper:
        return "FORECAST"
    if "INBOUND CANCELLED" in upper:
        return "INBOUND"
    if upper.startswith("QA") or "QUALITY" in upper:
        return "QUALITY"
    if "WELCOME" in upper:
        return "WELCOME"
    if "PROVISIONING" in upper:
        return "PROVISIONING"
    if "COMMITTED" in upper or upper.startswith("LIVE") or "LIVE CONVERSION" in upper:
        return "COMMITTED / LIVE"
    return "OVERVIEW"


def render_grouped_table_header(columns, header_styles=None, *, monthly: bool = False) -> str:
    """Build a two-tier HTML table header while keeping every metric sortable."""
    header_styles = header_styles or {}
    columns = list(columns)
    first_column = columns[0] if columns and not monthly else ""
    group_labels = [classify_table_column(c, first_column, monthly) for c in columns]
    groups = []
    for label in group_labels:
        if groups and groups[-1][0] == label:
            groups[-1] = (label, groups[-1][1] + 1)
        else:
            groups.append((label, 1))

    html_parts = ['<thead><tr class="group-header-row">']
    if monthly:
        html_parts.append('<th class="expand-head" rowspan="2" aria-label="Expand monthly details"></th>')
    for label, span in groups:
        slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
        html_parts.append(f'<th class="metric-group metric-group-{slug}" colspan="{span}">{escape(label)}</th>')
    html_parts.append('</tr><tr class="column-header-row">')
    for idx, column in enumerate(columns):
        style = header_styles.get(column, "background-color:#f8fafc;color:#475569;")
        cell_index = idx + 1 if monthly else idx
        html_parts.append(f'<th data-col-index="{cell_index}" style="{style}">{escape(str(column))}</th>')
    html_parts.append('</tr></thead>')
    return "".join(html_parts)


# ==========================================================
# CONFIG / CONSTANTS
# ==========================================================
SPREADSHEET_ID: str = st.secrets.get("SPREADSHEET_ID", "1R1nXJHnmsHQhisEDronG-DMo5tWeI3Ysh8TyQmKQ2fQ")
APPLICATION_SHEET: str = st.secrets.get("APPLICATION_SHEET", "Sparta")
LIVE_SHEET: str = st.secrets.get("LIVE_SHEET", "Sparta2")
SCOPES: List[str] = ["https://www.googleapis.com/auth/spreadsheets.readonly"]

# ==========================================================
# HYBRID DATA SOURCE CONFIGURATION
# ==========================================================
# Historical / legacy (Excel-backed) data is authoritative through
# 16-Sep-2026 inclusive. CRM is authoritative from 17-Sep-2026 onward.
SOURCE_CUTOFF_DATE = pd.Timestamp("2026-09-16")
CRM_START_DATE = pd.Timestamp("2026-09-17")

CRM_MIRROR_WORKSHEET_GID = int(
    st.secrets.get("CRM_MIRROR_WORKSHEET_GID", "1647226826")
)

# Daily attendance source used for SPD calculations.
ATTENDANCE_WORKSHEET_GID = int(
    st.secrets.get("ATTENDANCE_WORKSHEET_GID", "1036958145")
)

DATA_CACHE_TTL = int(st.secrets.get("DATA_CACHE_TTL_SECONDS", 300))

API_REQUIRED_COLUMNS = [
    "Sale Date",
    "Advisor (Created Username)",
    "Customer Name",
    "Phone Number",
    "Quality Status",
    "Quality Remarks (Quality Comments)",
    "Welcome Call Status",
    "Welcome Call Remarks (Welcome Comments)",
    "Provisioning Status",
    "Provisioning Remarks (Provisioning Comments)",
    "Committed (Live) Status (Onboarding Status)",
    "LetterStatus (Dispatch Status)",
    "Confirmation Status",
    "Confirmation Comment",
    "Cancellation Reason - quality",
    "Cancellation Reason - welcome",
    "Cancellation/Rejection Reason - Provisioning",
    "Cancellation/Rejection Reason - Dispatch",
    "Cancellation/Rejection Reason - Confirmation",
    "Cancellation/Rejection Reason - Onboarding",
    "Cancellation/Rejection Reason - Potential Opportunity",
    "Inbound Status",
]

NEW_ADVISORS = ["Dollyk","Nisha","Akash2026","Rabichandra","Prichim"]
CUSTOMER_SERVICE_ADVISORS = ["Aman", "Ravi Inbound", "Santosh Joshi", "Vijender", "Laxmi Narayan","Alex","Shailendra"]
LEFT_ADVISORS = [
    "Gaurav", "Guru", "Niki", "Shaheen", "Manmeet", "Gungun", "Rani", "Archana", "Deepali", "Sushanshu",
    "Supreme", "Tokivi", "Sangeeta", "Vijay", "Khushbu", "Kushal", "Nishant", "Pawan", "Mehak", "Khushboo", "Ashima",
    "Aarti", "Abhay", "Diwakar", "Manshay", "Khusboo", "Manmet", "Lakshay", "Sneha", "Swarali", "Monica", "Paras",
    "Veer", "Yash", "Sudhanshu", "Rishabh", "Krrish", "Anshu", "Edwin", "Sravan", "Seema","Shivams","Ayushi","Tushar"
]

NEW_ADVISORS_SET = {a.strip().lower() for a in NEW_ADVISORS}
CS_ADVISORS_SET = {a.strip().lower() for a in CUSTOMER_SERVICE_ADVISORS}
LEFT_ADVISORS_SET = {a.strip().lower() for a in LEFT_ADVISORS}

# ==========================================================
# Google Sheets client (cached resource)
# ==========================================================
@st.cache_resource
def get_google_service():
    if "gcp_service_account" not in st.secrets:
        raise RuntimeError("Missing gcp_service_account in Streamlit secrets.")
    credentials = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=SCOPES)
    service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
    logger.info("Google Sheets client created")
    return service


@st.cache_resource
def get_crm_gspread_client():
    """Cached gspread client for the dedicated CRM mirror worksheet."""
    if "gcp_service_account" not in st.secrets:
        raise RuntimeError("Missing gcp_service_account in Streamlit secrets.")
    credentials = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"],
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    return gspread.authorize(credentials)

def load_sheet(sheet_name: str, max_retries: int = 3, backoff: float = 1.0) -> pd.DataFrame:
    service = get_google_service()
    for attempt in range(1, max_retries + 1):
        try:
            result = service.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range=sheet_name).execute()
            values = result.get("values", [])
            if not values:
                return pd.DataFrame()
            headers, rows = values[0], values[1:]
            max_cols = len(headers)
            cleaned_rows = [
                r + [""] * (max_cols - len(r)) if len(r) < max_cols else r[:max_cols]
                for r in rows
            ]
            df = pd.DataFrame(cleaned_rows, columns=headers)
            logger.info("Loaded sheet '%s' with %d rows", sheet_name, len(df))
            return df
        except HttpError as e:
            logger.warning("HttpError reading sheet %s (attempt %d/%d): %s", sheet_name, attempt, max_retries, e)
        except Exception as e:
            logger.exception("Unexpected error reading sheet %s (attempt %d/%d): %s", sheet_name, attempt, max_retries, e)
        if attempt < max_retries:
            time.sleep(backoff * (2 ** (attempt - 1)))
    raise RuntimeError(f"Failed to load sheet {sheet_name} after {max_retries} attempts")

@st.cache_data(ttl=300, show_spinner=False)
def load_sheet_cached(sheet_name: str) -> pd.DataFrame:
    return load_sheet(sheet_name)

# ==========================================================
# DATA CLEANING & VECTORIZED CATEGORIZATION
# ==========================================================
PHONE_RE = re.compile(r"\D")

def clean_phone(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.replace(PHONE_RE, "", regex=True).str.lstrip("0").str.strip()

def parse_mixed_dates_value(val) -> pd.Timestamp:
    if pd.isna(val) or str(val).strip().lower() in {"", "(blank)", "nan", "none"}:
        return pd.NaT
    val_str = str(val).strip()
    iso_match = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", val_str)
    if iso_match:
        year, month, day = iso_match.groups()
        try:
            return pd.Timestamp(year=int(year), month=int(month), day=int(day))
        except ValueError:
            pass
    uk_match = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})", val_str)
    if uk_match:
        day, month, year = uk_match.groups()
        try:
            return pd.Timestamp(year=int(year), month=int(month), day=int(day))
        except ValueError:
            pass
    return pd.to_datetime(val_str, errors="coerce", dayfirst=True)

def parse_date_series(series: pd.Series) -> pd.Series:
    return series.apply(parse_mixed_dates_value)

def format_date_ddmmyyyy(series: pd.Series) -> pd.Series:
    parsed = parse_date_series(series)
    return parsed.dt.strftime("%d/%m/%Y").fillna("")

def categorize_quality_status_series(s: pd.Series) -> pd.Series:
    s_norm = s.fillna("").astype(str).str.strip().str.lower()
    pending_mask = s_norm.isin(["", "(blank)", "nan", "none"])
    approved_mask = s_norm.str.contains("appr", na=False)
    rework_mask = s_norm.str.contains("rework", na=False)
    cancelled_mask = s_norm.str.contains(r"cancel|reject|hold|duplicat|inbound|n/a|rec in accessible", na=False)
    return pd.Series(
        np.select(
            [pending_mask, approved_mask, rework_mask, cancelled_mask],
            ["Pending", "Approved", "Rework", "Cancelled"],
            default="Cancelled"
        ),
        index=s.index,
    )

def categorize_welcome_status_series(s: pd.Series) -> pd.Series:
    """Classify legacy Welcome statuses, including explicitly cancelled outcomes.

    Received Paperwork, Ringing, Wrong no. and Duplicate are cancellation
    outcomes even though some of their words were previously caught by the
    broader pending patterns (paperwork / ring / wrong).
    """
    s_norm = (
        s.fillna("").astype(str).str.strip().str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )
    blank_mask = s_norm.isin(["", "(blank)", "nan", "none"])
    explicit_cancelled_mask = s_norm.str.contains(
        r"received\s+paperwork|\bringing\b|\bwrong\s*(?:no\.?|number|#)\b|\bduplicate\b",
        na=False,
    )
    pending_mask = blank_mask | s_norm.str.contains(r"pending|follow|paperwork|wrong|ring", na=False)
    done_mask = s_norm.str.contains("done", na=False)
    cancelled_mask = explicit_cancelled_mask | s_norm.str.contains(r"cancel|reject|hold", na=False)
    # Explicit cancellation values must take precedence over broad pending
    # keyword matches such as "paperwork", "wrong" and "ring".
    return pd.Series(
        np.select(
            [cancelled_mask, done_mask, pending_mask],
            ["Cancelled", "Done", "Pending"],
            default="Pending",
        ),
        index=s.index,
    )

def categorize_portal_status_series(s: pd.Series) -> pd.Series:
    s_norm = s.fillna("").astype(str).str.strip().str.lower()
    committed_mask = s_norm.isin(["", "(blank)", "nan", "none"]) | s_norm.str.contains(r"commit|in progress|processing", na=False)
    cancelled_mask = s_norm.str.contains(r"cancel|reject", na=False)
    live_mask = s_norm.str.contains(r"live|pending|active|completed", na=False)
    return pd.Series(
        np.select([cancelled_mask, live_mask, committed_mask], ["Cancelled", "Live", "Committed"], default="Committed"),
        index=s.index,
    )


# ---------------------------------------------------------------------------
# CRM-SPECIFIC STATUS SEMANTICS
# ---------------------------------------------------------------------------
# The CRM mirror uses different terminology from the legacy Excel / Sparta
# sheets. The legacy categorisers above are intentionally left untouched.


def is_crm_inbound_cancelled_series(s: pd.Series) -> pd.Series:
    """Identify standalone CRM inbound cancellations from the Inbound Status field."""
    normalized = (
        s.fillna("").astype(str).str.strip().str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )
    return normalized.isin({"inbound cancel", "inbound cancelled", "inbound canceled"})


def categorize_crm_quality_status_series(s: pd.Series) -> pd.Series:
    """Map CRM Quality Status values into Approved / Pending / Cancelled.

    CRM Rework is still awaiting a final quality decision, so it is included in
    Pending. Potential Opportunity Rejected is included in Cancelled. Inbound
    cancellations are removed from this stage separately using Inbound Status.
    """
    s_norm = s.fillna("").astype(str).str.strip().str.lower()
    pending_mask = s_norm.str.contains(
        r"^qa[- ]?pending$|^pending$|rework", na=False
    )
    approved_mask = s_norm.str.contains(r"qa[- ]?approved|approved", na=False)
    cancelled_mask = s_norm.str.contains(
        r"qa[- ]?reject|reject|cancel|hold|duplicate|n/a|rec in accessible",
        na=False,
    )

    return pd.Series(
        np.select(
            [pending_mask, approved_mask, cancelled_mask],
            ["Pending", "Approved", "Cancelled"],
            default="Cancelled",
        ),
        index=s.index,
    )

def categorize_crm_welcome_status_series(s: pd.Series) -> pd.Series:
    """Map CRM Welcome Call Status values to Done / Cancelled / Pending.

    CRM blanks are intentionally left uncategorized. Received Paperwork,
    Ringing, Wrong no. and Duplicate are explicit cancellation outcomes and
    take precedence over the broader pending keyword patterns.
    """
    s_norm = (
        s.fillna("").astype(str).str.strip().str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )

    blank_mask = s_norm.isin(["", "(blank)", "nan", "none"])
    explicit_cancelled_mask = s_norm.str.contains(
        r"received\s+paperwork|\bringing\b|\bwrong\s*(?:no\.?|number|#)\b|\bduplicate\b",
        na=False,
    )
    pending_mask = (~blank_mask) & s_norm.str.contains(
        r"pending|follow[- ]?up|paperwork|wrong|ring|chasing|think",
        na=False,
    )
    done_mask = s_norm.str.contains(r"approved|done|complete", na=False)
    cancelled_mask = explicit_cancelled_mask | s_norm.str.contains(
        r"reject|cancel|declin|change of mind|hold",
        na=False,
    )

    return pd.Series(
        np.select(
            [blank_mask, cancelled_mask, pending_mask, done_mask],
            ["", "Cancelled", "Pending", "Done"],
            default="",
        ),
        index=s.index,
    )


def categorize_crm_provisioning_status_series(s: pd.Series) -> pd.Series:
    """Map CRM Provisioning Status to Completed / Pending / Cancelled.

    Completed: Connectivity: Committed, Connectivity: Order Provisioned.
    Pending: Pending, Order Delayed, or Send For Rework (including mixed VoIP
    values such as "Send For Rework | VoIP: Pending").
    Cancelled: To Be Cancelled or Order Cancelled.

    Unknown/blank values remain blank, and legacy records are not classified.
    """
    normalized = (
        s.fillna("").astype(str).str.strip().str.lower()
        .str.replace("–", "-", regex=False)
        .str.replace("—", "-", regex=False)
    )
    cancelled_mask = normalized.str.contains(
        r"to\s*be\s*cancelled|to\s*be\s*canceled|order\s*cancelled|order\s*canceled|\bcancelled\b|\bcanceled\b",
        na=False,
    )
    pending_mask = normalized.str.contains(
        r"\bpending\b|\bdelayed\b|send\s+for\s+rework|\brework\b",
        na=False,
    )
    completed_mask = normalized.str.contains(
        r"\bcommitted\b|\bprovisioned\b",
        na=False,
    )
    return pd.Series(
        np.select(
            [cancelled_mask, pending_mask, completed_mask],
            ["Cancelled", "Pending", "Completed"],
            default="",
        ),
        index=s.index,
    )


def derive_crm_portal_status(row: pd.Series) -> str:
    """Map CRM downstream status without double-counting earlier cancellations.

    Inbound Cancelled is handled outside the downstream funnel. A cancellation
    first recorded in Provisioning is counted only in Provisioning and therefore
    receives no Committed/Live portal classification. Later-stage outcomes retain
    the existing Committed / Live / Cancelled rules.
    """
    if bool(row.get("Inbound Cancelled", False)):
        return ""

    onboarding = clean_reason_text(
        row.get("Committed (Live) Status (Onboarding Status)", "")
    ).strip().lower()
    provisioning = clean_reason_text(row.get("Provisioning Status", "")).strip().lower()
    dispatch = clean_reason_text(row.get("LetterStatus (Dispatch Status)", "")).strip().lower()
    confirmation = clean_reason_text(row.get("Confirmation Status", "")).strip().lower()

    def norm(value: str) -> str:
        return re.sub(r"\s+", " ", str(value or "").replace("–", "-").replace("—", "-")).strip().lower()

    onboarding = norm(onboarding)
    provisioning = norm(provisioning)
    dispatch = norm(dispatch)
    confirmation = norm(confirmation)

    # Provisioning is an earlier stage than Committed / Live. If an order is
    # cancelled here, do not also count it as Committed Cancelled or Live Cancelled.
    provisioning_cancelled = bool(re.search(
        r"to\s*be\s+cancelled|to\s*be\s+canceled|order\s*cancelled|order\s*canceled|\bcancelled\b|\bcanceled\b",
        provisioning,
        re.IGNORECASE,
    ))
    if provisioning_cancelled:
        return ""

    # Confirmation cancellation remains a separate downstream outcome only
    # when the application was not already cancelled during Provisioning.
    if confirmation in {"to be cancelled", "to be canceled"}:
        return "Committed Cancelled"

    # Current later-stage status fields drive downstream cancellation. Historical
    # cancellation-reason text is deliberately not used for classification.
    status_text = " | ".join([dispatch, confirmation, onboarding])
    if re.search(
        r"\border\s*cancelled\b|\border\s*canceled\b|\bcancelled\b|\bcanceled\b|\brejected\b|\breject\b|\brejection\b",
        status_text,
        re.IGNORECASE,
    ):
        return "Cancelled"

    # Onboarding Approved and Port-Pending are Live. Onboarding Pending and
    # Missed Appointment belong to the Committed Rem. / Onboarding Pending bucket.
    if onboarding in {"onboarding approved", "port-pending", "port pending"}:
        return "Live"
    if onboarding in {"onboarding pending", "missed appointment"}:
        return "Committed"

    if re.search(r"\b(live|active|completed)\b", onboarding, re.IGNORECASE):
        return "Live"

    # Confirmation Approved / Followup / Pending are committed-pipeline signals.
    if re.search(r"\bconfirmation\s+(approved|follow[- ]?up|pending)\b", confirmation):
        return "Committed"

    # Provisioning Committed and successful dispatch also enter Committed Rem.
    # This intentionally allows a record to appear in both Provisioning Completed
    # and Committed Rem., as requested.
    committed_text = " | ".join([provisioning, dispatch, confirmation, onboarding])
    if re.search(
        r"connectivity:\s*committed|\bcommitted\b|\bprocessed\b|re[ -]?processed|in\s+progress|dispatch\s+approved",
        committed_text,
        re.IGNORECASE,
    ):
        return "Committed"

    return ""

def build_crm_portal_frame(api: pd.DataFrame) -> pd.DataFrame:
    """Build the CRM equivalent of the legacy Sparta2 frame."""
    if api.empty:
        return pd.DataFrame()

    portal = pd.DataFrame(index=api.index)
    portal["Sale Date"] = api["Sale Date Clean"].dt.strftime("%d/%m/%Y")
    portal["Sale Date Clean"] = api["Sale Date Clean"]
    portal["Telephone No."] = api["Telephone No."]
    portal["Live Date"] = ""
    # CRM-specific display column: preserve the exact Onboarding Status value.
    portal["Final Status"] = api[
        "Committed (Live) Status (Onboarding Status)"
    ].fillna("").astype(str).str.strip()
    portal["Portal Status"] = portal["Final Status"]
    portal["Letter Status"] = api[
        "LetterStatus (Dispatch Status)"
    ].fillna("").astype(str).str.strip()
    portal["Call Status"] = api[
        "Confirmation Status"
    ].fillna("").astype(str).str.strip()
    # Preserve the exact CRM confirmation value for Committed / onboarding detail.
    portal["Confirmation Status"] = api[
        "Confirmation Status"
    ].fillna("").astype(str).str.strip()
    portal["Comments"] = api["Confirmation Comment"].apply(clean_reason_text)
    portal["Voice of Customer"] = ""
    portal["Portal Cancellation"] = api.apply(
        combine_crm_cancellation_reasons, axis=1
    )
    portal["Provisioning Status"] = api[
        "Provisioning Status"
    ].fillna("").astype(str).str.strip()
    portal["Provisioning Remarks"] = api[
        "Provisioning Remarks (Provisioning Comments)"
    ].apply(clean_reason_text)
    portal["Dashboard Month"] = api["Sale Date Clean"].dt.strftime("%B %Y")
    portal["Standardized Date"] = portal["Sale Date"]
    portal["Portal Status Clean"] = api.apply(derive_crm_portal_status, axis=1)
    portal["Advisor"] = api["Advisor"]
    portal["Source"] = "CRM"
    portal["_RecordKey"] = api["_RecordKey"]

    # Unlike Sparta2, CRM contains the entire application population. Only
    # rows with an actual downstream pipeline state become portal rows.
    # Inbound-cancelled records are deliberately excluded from all downstream
    # categories even if other CRM status fields are populated.
    portal = portal[portal["Portal Status Clean"] != ""].copy()
    inbound_mask = api.get(
        "Inbound Cancelled", pd.Series(False, index=api.index)
    ).fillna(False).astype(bool)
    portal = portal.loc[~inbound_mask.reindex(portal.index).fillna(False)].copy()
    return portal.reset_index(drop=True)


def get_raw_breakdown(df: pd.DataFrame, raw_col: str, clean_col: str, target_val: str):
    if raw_col not in df.columns or clean_col not in df.columns:
        return []
    mask = df[clean_col] == target_val
    raw_values = df.loc[mask, raw_col].fillna("(blank)").astype(str).str.strip().replace("", "(blank)")
    if raw_values.empty:
        return []
    counts = raw_values.value_counts()
    return [(str(rv), int(cnt)) for rv, cnt in counts.items()]

def format_raw_breakdown(df: pd.DataFrame, raw_col: str, clean_col: str, target_val: str) -> str:
    breakdown = get_raw_breakdown(df, raw_col, clean_col, target_val)
    if not breakdown:
        return ""
    lines = [f"{raw}: {count}" for raw, count in breakdown]
    total = sum(count for _, count in breakdown)
    return "Raw Status Breakdown\n" + "\n".join(lines) + f"\nTotal: {total}"


# ==========================================================
# DATA LOADING
# ==========================================================

@st.cache_data(ttl=DATA_CACHE_TTL, show_spinner=False)
def load_sparta() -> pd.DataFrame:
    """Load the legacy / Excel-backed application history from Sparta."""
    df = load_sheet_cached(APPLICATION_SHEET)
    if df.empty:
        return df

    rename_map = {
        "Advisor": "Advisor",
        "Quality Officer": "Quality Officer",
        "Welcome Call By": "Welcome Call By",
        "Sale Date": "Sale Date",
        "Customer Name": "Customer Name",
        "CLI": "Telephone No.",
        "Quality Date": "Quality Date",
        "Quality Status": "Quality Status",
        "Quality Remarks": "Quality Remarks",
        "Welcome call Remarks": "Welcome Remarks",
        "Status": "Welcome Status",
        "Cancellation Sub-text": "Welcome Cancellation",
        "WCD date": "Welcome Date",
        "Provisioning": "Provisioning Status",
        "Prov Date": "Provisioning Date",
        "Current Provider": "Current Provider",
        "Packageoffered": "Package",
        "Dashboard_Month": "Dashboard Month",
        "Standardized_Date": "Standardized Date",
    }

    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    keep_columns = [c for c in rename_map.values() if c in df.columns]
    df = df[keep_columns].copy()

    if "Telephone No." in df.columns:
        df["Telephone No."] = clean_phone(df["Telephone No."])

    if "Sale Date" in df.columns:
        df["Sale Date Clean"] = parse_date_series(df["Sale Date"])
        df["Sale Date"] = format_date_ddmmyyyy(df["Sale Date"])

    for col in ["Quality Date", "Welcome Date", "Provisioning Date", "Standardized Date"]:
        if col in df.columns:
            df[col] = format_date_ddmmyyyy(df[col])

    if "Quality Status" in df.columns:
        df["Quality Status Clean"] = categorize_quality_status_series(df["Quality Status"])

    if "Welcome Status" in df.columns:
        df["Welcome Status Clean"] = categorize_welcome_status_series(df["Welcome Status"])

    return df


@st.cache_data(ttl=DATA_CACHE_TTL, show_spinner=False)
def load_sparta2() -> pd.DataFrame:
    """Load the legacy / Excel-backed portal history from Sparta2."""
    df = load_sheet_cached(LIVE_SHEET)
    if df.empty:
        return df

    # Preserve the advisor identifier if the source worksheet exposes Agent or Advisor.
    # Prefer an existing Advisor column if both are present to avoid duplicate columns.
    if "Agent" in df.columns and "Advisor" not in df.columns:
        df = df.rename(columns={"Agent": "Advisor"})
    elif "Agent" in df.columns and "Advisor" in df.columns:
        df = df.drop(columns=["Agent"])

    rename_map = {
        "Sale Date": "Sale Date",
        "Telephone No.": "Telephone No.",
        "Committed Date": "Live Date",
        "Status": "Portal Status",
        "LetterStatus": "Letter Status",
        "CallStatus": "Call Status",
        "Comments": "Comments",
        "Voice of Customer": "Voice of Customer",
        "Cancellation Reason": "Portal Cancellation",
        "Dashboard_Month": "Dashboard Month",
        "Standardized_Date": "Standardized Date",
        "Advisor": "Advisor",
    }

    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    keep_columns = [c for c in rename_map.values() if c in df.columns]
    df = df[keep_columns].copy()

    if "Telephone No." in df.columns:
        df["Telephone No."] = clean_phone(df["Telephone No."])

    if "Sale Date" in df.columns:
        df["Sale Date Clean"] = parse_date_series(df["Sale Date"])
        df["Sale Date"] = format_date_ddmmyyyy(df["Sale Date"])

    for date_col in ["Live Date", "Standardized Date"]:
        if date_col in df.columns:
            df[date_col] = format_date_ddmmyyyy(df[date_col])

    if "Portal Status" in df.columns:
        df["Portal Status Clean"] = categorize_portal_status_series(df["Portal Status"])

    return df


def clean_reason_text(value) -> str:
    if pd.isna(value):
        return ""
    value = str(value).replace("<br>", " | ").replace("<br/>", " | ")
    value = re.sub(r"\s+", " ", value).strip()
    if value.lower() in {"nan", "none", "null", "nat"}:
        return ""
    return value


def normalized_phone_value(value) -> str:
    """Normalize CRM phone values consistently within the CRM source."""
    if pd.isna(value):
        return ""
    value = str(value).strip()
    if not value or value.lower() in {"nan", "none", "null", "nat"}:
        return ""
    value = re.sub(r"\.0+$", "", value)
    digits = re.sub(r"\D", "", value)
    if not digits:
        return ""
    if digits.startswith("44") and len(digits) in {11, 12}:
        digits = "0" + digits[2:]
    return digits


def canonicalize_crm_advisor(raw_name) -> str:
    """Map CRM usernames to dashboard advisor names where there is a safe match."""
    raw = str(raw_name).strip()
    if not raw or raw.lower() in {"nan", "none", "null", "nat"}:
        return ""

    aliases = {
        "subhodeeproy": "Subhodeep",
        "priyanshurathee": "Priyanshu",
        "kunalupreti": "Kunal",
    }

    compact = re.sub(r"[^a-z0-9]", "", raw.lower())
    if compact in aliases:
        return aliases[compact]

    known_names = list(dict.fromkeys(
        NEW_ADVISORS + CUSTOMER_SERVICE_ADVISORS + LEFT_ADVISORS
    ))

    for name in known_names:
        if compact == re.sub(r"[^a-z0-9]", "", name.lower()):
            return name

    prefix_matches = []
    for name in known_names:
        name_compact = re.sub(r"[^a-z0-9]", "", name.lower())
        if len(name_compact) >= 5 and len(compact) >= len(name_compact):
            if compact.startswith(name_compact):
                prefix_matches.append(name)

    if len(prefix_matches) == 1:
        return prefix_matches[0]

    return raw.title()


def get_first_existing_column(df: pd.DataFrame, candidates: List[str]) -> str:
    for candidate in candidates:
        if candidate in df.columns:
            return candidate
    return ""


def combine_crm_cancellation_reasons(row: pd.Series) -> str:
    fields = [
        ("Quality", "Cancellation Reason - quality"),
        ("Welcome", "Cancellation Reason - welcome"),
        ("Provisioning", "Cancellation/Rejection Reason - Provisioning"),
        ("Dispatch", "Cancellation/Rejection Reason - Dispatch"),
        ("Confirmation", "Cancellation/Rejection Reason - Confirmation"),
        ("Onboarding", "Cancellation/Rejection Reason - Onboarding"),
        ("Potential Opportunity", "Cancellation/Rejection Reason - Potential Opportunity"),
    ]
    parts = []
    for label, column in fields:
        if column in row.index:
            value = clean_reason_text(row[column])
            if value:
                parts.append(f"{label}: {value}")
    return " | ".join(parts)


def make_source_record_key(date_value, phone_value) -> str:
    parsed = parse_mixed_dates_value(date_value)
    phone = normalized_phone_value(phone_value)
    if pd.isna(parsed) or not phone:
        return ""
    return f"{pd.Timestamp(parsed).strftime('%Y-%m-%d')}|{phone}"


def fetch_crm_mirror():
    """Read the CRM Excel mirror from the dedicated Google worksheet."""
    try:
        client = get_crm_gspread_client()
        crm_ws = client.open_by_key(SPREADSHEET_ID).get_worksheet_by_id(
            CRM_MIRROR_WORKSHEET_GID
        )
        values = crm_ws.get_all_records()
        crm_df = pd.DataFrame(values)
        fetched_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if crm_df.empty:
            return crm_df, fetched_at, "CRM mirror sheet is empty"

        crm_df.columns = [
            str(c).replace("\ufeff", "").strip()
            for c in crm_df.columns
        ]

        missing = [c for c in API_REQUIRED_COLUMNS if c not in crm_df.columns]
        if missing:
            return (
                pd.DataFrame(),
                fetched_at,
                "CRM mirror is missing required columns: " + ", ".join(missing),
            )

        return crm_df, fetched_at, ""
    except Exception as exc:
        logger.exception("CRM mirror load failed: %s", exc)
        return pd.DataFrame(), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), str(exc)


def normalize_crm_records(crm_df: pd.DataFrame):
    """Convert CRM mirror rows into the executive dashboard's two frames."""
    if crm_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    api = crm_df.copy()

    for col in API_REQUIRED_COLUMNS:
        if col not in api.columns:
            api[col] = ""

    # CRM source becomes authoritative from 17-Sep-2026 onward.
    api["Sale Date Clean"] = api["Sale Date"].apply(parse_mixed_dates_value)
    api = api[api["Sale Date Clean"] >= CRM_START_DATE].copy()

    if api.empty:
        return pd.DataFrame(), pd.DataFrame()

    api["Advisor"] = api["Advisor (Created Username)"].apply(canonicalize_crm_advisor)
    api["Customer Name"] = api["Customer Name"].fillna("").astype(str).str.strip()
    api["Telephone No."] = api["Phone Number"].apply(normalized_phone_value)
    api["Inbound Cancelled"] = is_crm_inbound_cancelled_series(api["Inbound Status"])
    api["_RecordKey"] = [
        make_source_record_key(d, p)
        for d, p in zip(api["Sale Date Clean"], api["Telephone No."])
    ]

    # Stable Sale Date + Phone key is required for downstream reconciliation.
    api = api[api["_RecordKey"] != ""].copy()
    api = api.drop_duplicates(subset=["_RecordKey"], keep="last").reset_index(drop=True)

    quality_owner_col = get_first_existing_column(
        api,
        [
            "Quality Officer",
            "Quality Officer (Username)",
            "Quality Officer (Created Username)",
            "Quality Officer Username",
        ],
    )
    welcome_owner_col = get_first_existing_column(
        api,
        [
            "Welcome Call By",
            "Welcome Call By (Username)",
            "Welcome Caller",
            "Welcome Call Username",
        ],
    )

    if quality_owner_col:
        quality_owner = api[quality_owner_col].fillna("").astype(str).str.strip()
    else:
        quality_owner = pd.Series([""] * len(api), index=api.index)

    if welcome_owner_col:
        welcome_owner = api[welcome_owner_col].fillna("").astype(str).str.strip()
    else:
        welcome_owner = pd.Series([""] * len(api), index=api.index)

    # --------------------------- APPLICATION FRAME -------------------------
    app = pd.DataFrame(index=api.index)
    app["Advisor"] = api["Advisor"]
    app["Quality Officer"] = quality_owner
    app["Welcome Call By"] = welcome_owner
    app["Sale Date"] = api["Sale Date Clean"].dt.strftime("%d/%m/%Y")
    app["Sale Date Clean"] = api["Sale Date Clean"]
    app["Customer Name"] = api["Customer Name"]
    app["Telephone No."] = api["Telephone No."]
    app["Quality Status"] = api["Quality Status"].fillna("").astype(str).str.strip()
    app["Quality Remarks"] = api[
        "Quality Remarks (Quality Comments)"
    ].apply(clean_reason_text)
    app["Welcome Status"] = api["Welcome Call Status"].fillna("").astype(str).str.strip()
    app["Inbound Status"] = api["Inbound Status"].fillna("").astype(str).str.strip()
    app["Inbound Status Clean"] = np.where(
        api["Inbound Cancelled"].fillna(False).astype(bool), "Inbound Cancelled", ""
    )
    app["Welcome Remarks"] = api[
        "Welcome Call Remarks (Welcome Comments)"
    ].apply(clean_reason_text)
    app["Welcome Cancellation"] = ""
    app["Provisioning Status"] = api[
        "Provisioning Status"
    ].fillna("").astype(str).str.strip()
    app["Provisioning Status Clean"] = categorize_crm_provisioning_status_series(
        app["Provisioning Status"]
    )
    app["Provisioning Date"] = ""
    app["Quality Date"] = ""
    app["Welcome Date"] = ""
    app["Current Provider"] = ""
    app["Package"] = ""
    app["Dashboard Month"] = api["Sale Date Clean"].dt.strftime("%B %Y")
    app["Standardized Date"] = app["Sale Date"]
    # CRM-only source field: exact onboarding/final status from CRM.
    app["Final Status"] = api[
        "Committed (Live) Status (Onboarding Status)"
    ].fillna("").astype(str).str.strip()

    # CRM terminology is normalized explicitly here.
    app["Quality Status Clean"] = categorize_crm_quality_status_series(
        app["Quality Status"]
    )
    app["Welcome Status Clean"] = categorize_crm_welcome_status_series(
        app["Welcome Status"]
    )
    app["Inbound Cancelled"] = api["Inbound Cancelled"].fillna(False).astype(bool)
    # Inbound cancellation is a standalone outcome. Keep the application in
    # Applications, but remove it from every other stage bucket.
    inbound_mask = app["Inbound Cancelled"]
    for clean_column in [
        "Quality Status Clean", "Welcome Status Clean", "Provisioning Status Clean"
    ]:
        app.loc[inbound_mask, clean_column] = ""

    app["Source"] = "CRM"
    app["_RecordKey"] = api["_RecordKey"]

    # ----------------------------- PORTAL FRAME ----------------------------
    portal = build_crm_portal_frame(api)

    return app.reset_index(drop=True), portal.reset_index(drop=True)


@st.cache_data(ttl=DATA_CACHE_TTL, show_spinner=False)
def load_hybrid_data():
    """
    Load the two sources independently and enforce the explicit date boundary.

    Legacy / Excel-backed source: Sale Date <= 16-Sep-2026
    CRM source: Sale Date >= 17-Sep-2026
    """
    # ------------------------- LEGACY / EXCEL -------------------------
    legacy_app = load_sparta()
    legacy_portal = load_sparta2()

    if "Sale Date Clean" in legacy_app.columns:
        legacy_app = legacy_app[
            legacy_app["Sale Date Clean"].notna()
            & (legacy_app["Sale Date Clean"] <= SOURCE_CUTOFF_DATE)
        ].copy()
    else:
        legacy_app = legacy_app.iloc[0:0].copy()

    if "Sale Date Clean" in legacy_portal.columns:
        legacy_portal = legacy_portal[
            legacy_portal["Sale Date Clean"].notna()
            & (legacy_portal["Sale Date Clean"] <= SOURCE_CUTOFF_DATE)
        ].copy()
    else:
        legacy_portal = legacy_portal.iloc[0:0].copy()

    legacy_app["Source"] = "Excel / Legacy"
    legacy_portal["Source"] = "Excel / Legacy"

    # ------------------------------- CRM -------------------------------
    crm_raw, crm_fetched_at, crm_error = fetch_crm_mirror()
    crm_app, crm_portal = normalize_crm_records(crm_raw)

    app_df = pd.concat([legacy_app, crm_app], ignore_index=True, sort=False)
    portal_df = pd.concat([legacy_portal, crm_portal], ignore_index=True, sort=False)

    # Keep the CRM-specific flag available even when the CRM source is empty
    # or temporarily unavailable, so legacy-only performance tables still run.
    if "Inbound Cancelled" not in app_df.columns:
        app_df["Inbound Cancelled"] = False
    else:
        app_df["Inbound Cancelled"] = app_df["Inbound Cancelled"].fillna(False).astype(bool)
    if "Inbound Status" not in app_df.columns:
        app_df["Inbound Status"] = ""
    else:
        app_df["Inbound Status"] = app_df["Inbound Status"].fillna("").astype(str).str.strip()
    if "Inbound Status Clean" not in app_df.columns:
        app_df["Inbound Status Clean"] = ""
    else:
        app_df["Inbound Status Clean"] = app_df["Inbound Status Clean"].fillna("").astype(str).str.strip()

    # CRM-only stage: legacy / Excel rows intentionally remain blank.
    if "Provisioning Status Clean" not in app_df.columns:
        app_df["Provisioning Status Clean"] = ""
    else:
        app_df["Provisioning Status Clean"] = (
            app_df["Provisioning Status Clean"].fillna("").astype(str).str.strip()
        )

    if "Sale Date Clean" in app_df.columns:
        app_df["Sale Date Clean"] = pd.to_datetime(
            app_df["Sale Date Clean"], errors="coerce"
        )
    if "Sale Date Clean" in portal_df.columns:
        portal_df["Sale Date Clean"] = pd.to_datetime(
            portal_df["Sale Date Clean"], errors="coerce"
        )

    if "Telephone No." in app_df.columns:
        app_df["Telephone No."] = (
            app_df["Telephone No."].fillna("").astype(str).str.strip()
        )
    if "Telephone No." in portal_df.columns:
        portal_df["Telephone No."] = (
            portal_df["Telephone No."].fillna("").astype(str).str.strip()
        )

    source_status = {
        "cutoff": "16 Sep 2026",
        "crm_start": "17 Sep 2026",
        "legacy_app_rows": int(len(legacy_app)),
        "legacy_portal_rows": int(len(legacy_portal)),
        "crm_app_rows": int(len(crm_app)),
        "crm_portal_rows": int(len(crm_portal)),
        "crm_mirror_rows": int(len(crm_raw)),
        "crm_fetched_at": crm_fetched_at,
        "crm_error": crm_error,
    }

    return app_df.reset_index(drop=True), portal_df.reset_index(drop=True), source_status



# ==========================================================
# ATTENDANCE / SPD DATA
# ==========================================================

def normalize_person_key(value) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())


def normalize_attendance_value(value) -> float:
    """Map 0, 0.5, 1 and UL into FTE-days; UL is treated as 0."""
    if pd.isna(value):
        return 0.0
    text = str(value).strip().lower()
    if text in {"", "nan", "none", "null", "nat", "ul", "unauthorised leave"}:
        return 0.0
    try:
        numeric = float(text)
    except Exception:
        return 0.0
    if numeric <= 0:
        return 0.0
    if numeric >= 1:
        return 1.0
    return 0.5


def build_attendance_agent_mapping(attendance_names, dashboard_agents):
    """Match attendance names to dashboard Advisor names."""
    attendance_names = [
        str(x).strip() for x in attendance_names
        if str(x).strip() and str(x).strip().lower() not in {"nan", "none"}
    ]
    dashboard_agents = [
        str(x).strip() for x in dashboard_agents
        if str(x).strip() and str(x).strip().lower() not in {"nan", "none", "unassigned"}
    ]

    explicit_aliases = {
        "frogh": "Frogh Hassani",
        "krrish": "Krrish Sadana",
        "animesh": "Animesh Mishra",
    }

    att_by_key = {normalize_person_key(x): x for x in attendance_names if normalize_person_key(x)}
    mapping = {}

    for advisor in dashboard_agents:
        adv_key = normalize_person_key(advisor)
        if not adv_key:
            continue

        alias_target = explicit_aliases.get(adv_key)
        if alias_target:
            alias_key = normalize_person_key(alias_target)
            if alias_key in att_by_key:
                mapping[advisor] = att_by_key[alias_key]
                continue

        if adv_key in att_by_key:
            mapping[advisor] = att_by_key[adv_key]
            continue

        candidates = []
        for attendance_name in attendance_names:
            att_key = normalize_person_key(attendance_name)
            if att_key and (att_key.startswith(adv_key) or adv_key.startswith(att_key)):
                candidates.append(attendance_name)

        if len(candidates) == 1:
            mapping[advisor] = candidates[0]

    return mapping


@st.cache_data(ttl=DATA_CACHE_TTL, show_spinner=False)
def load_attendance_data():
    """
    Load attendance from worksheet GID 1036958145.

    Attendance values:
        0   = absent
        0.5 = half-day
        1   = present
        UL  = 0 for SPD calculations
    """
    try:
        client = get_crm_gspread_client()
        worksheet = client.open_by_key(SPREADSHEET_ID).get_worksheet_by_id(
            ATTENDANCE_WORKSHEET_GID
        )
        values = worksheet.get_all_records()
        attendance = pd.DataFrame(values)

        if attendance.empty:
            return pd.DataFrame()

        attendance.columns = [
            str(c).replace("\ufeff", "").strip()
            for c in attendance.columns
        ]

        required = {"Name", "Date", "Attendance"}
        missing = sorted(required.difference(attendance.columns))
        if missing:
            logger.warning(
                "Attendance sheet is missing required columns: %s",
                ", ".join(missing),
            )
            return pd.DataFrame()

        if "Working Days" not in attendance.columns:
            attendance["Working Days"] = np.nan

        attendance["Date Clean"] = attendance["Date"].apply(parse_mixed_dates_value)
        attendance["Attendance Value"] = attendance["Attendance"].apply(
            normalize_attendance_value
        )
        attendance["Name"] = attendance["Name"].fillna("").astype(str).str.strip()
        attendance["Agent Key"] = attendance["Name"].apply(normalize_person_key)
        attendance["Month Period"] = attendance["Date Clean"].dt.to_period("M")
        attendance["Working Days"] = pd.to_numeric(
            attendance["Working Days"], errors="coerce"
        )
        attendance = attendance.dropna(subset=["Date Clean"]).copy()

        # Prevent duplicate rows for the same agent/date from inflating SPD.
        attendance = (
            attendance.sort_values(["Agent Key", "Date Clean"])
            .groupby(["Agent Key", "Date Clean"], as_index=False)
            .agg(
                Name=("Name", "last"),
                Attendance_Value=("Attendance Value", "max"),
                Month_Period=("Month Period", "last"),
                Working_Days=("Working Days", "max"),
            )
            .rename(columns={
                "Attendance_Value": "Attendance Value",
                "Month_Period": "Month Period",
                "Working_Days": "Working Days",
            })
        )

        # Keep the exact attendance schema expected by the SPD helpers.
        if "Working Days" not in attendance.columns:
            attendance["Working Days"] = np.nan

        return attendance.reset_index(drop=True)

    except Exception as exc:
        logger.exception("Attendance sheet load failed: %s", exc)
        return pd.DataFrame()


def get_month_working_days(attendance_df: pd.DataFrame, period) -> int:
    if attendance_df.empty or period is None:
        return 0
    month_df = attendance_df[attendance_df["Month Period"] == period].copy()
    if month_df.empty:
        return 0
    working_col = "Working Days" if "Working Days" in month_df.columns else (
        "Working_Days" if "Working_Days" in month_df.columns else ""
    )
    if working_col:
        wd = pd.to_numeric(month_df[working_col], errors="coerce").dropna()
        if not wd.empty:
            return int(round(float(wd.max())))
    # Robust fallback: count distinct attendance dates for the month.
    return int(month_df["Date Clean"].dt.normalize().nunique())


def attach_attendance_advisors(attendance_df: pd.DataFrame, master_df: pd.DataFrame):
    if attendance_df.empty or master_df.empty or "Advisor" not in master_df.columns:
        return attendance_df.copy(), {}

    dashboard_agents = (
        master_df["Advisor"]
        .dropna()
        .astype(str)
        .str.strip()
        .replace("", np.nan)
        .dropna()
        .unique()
        .tolist()
    )

    advisor_to_attendance = build_attendance_agent_mapping(
        attendance_df["Name"].dropna().unique().tolist(),
        dashboard_agents,
    )

    reverse_mapping = {
        normalize_person_key(attendance_name): advisor
        for advisor, attendance_name in advisor_to_attendance.items()
    }

    out = attendance_df.copy()
    out["Dashboard Advisor"] = out["Agent Key"].map(reverse_mapping).fillna("")
    return out, advisor_to_attendance


def get_team_month_spd(
    attendance_df: pd.DataFrame,
    period,
    applications: int,
    selected_agent: str = "All Agents",
):
    """
    Monthly SPD uses only the summed Attendance Value as the denominator.

    All Agents:
        applications / sum of Attendance Value for the month

    Selected agent:
        applications / sum of Attendance Value for that agent in the month
    """
    if applications <= 0 or attendance_df.empty or period is None:
        return 0.0, 0.0

    month_att = attendance_df[attendance_df["Month Period"] == period].copy()
    if month_att.empty:
        return 0.0, 0.0

    if selected_agent != "All Agents":
        selected_key = normalize_person_key(selected_agent)
        month_att = month_att[
            month_att["Dashboard Advisor"].apply(normalize_person_key) == selected_key
        ].copy()

    # The attendance column itself is the denominator.
    denominator = float(month_att["Attendance Value"].sum())

    return (
        applications / denominator if denominator > 0 else 0.0,
        denominator,
    )


def get_daily_spd(
    attendance_df: pd.DataFrame,
    day,
    applications: int,
    selected_agent: str = "All Agents",
):
    """
    Daily SPD uses the summed Attendance Value as the denominator.

    All Agents:
        applications / sum of attendance values for the day

    Selected agent:
        applications / that agent's attendance value for the day
    """
    if applications <= 0 or attendance_df.empty or pd.isna(day):
        return 0.0, 0.0

    day_ts = pd.Timestamp(day).normalize()
    day_att = attendance_df[
        attendance_df["Date Clean"].dt.normalize() == day_ts
    ].copy()

    if day_att.empty:
        return 0.0, 0.0

    if selected_agent != "All Agents":
        selected_key = normalize_person_key(selected_agent)
        day_att = day_att[
            day_att["Dashboard Advisor"].apply(normalize_person_key) == selected_key
        ].copy()

    denominator = float(day_att["Attendance Value"].sum())

    return (
        applications / denominator if denominator > 0 else 0.0,
        denominator,
    )


with st.spinner("Loading historical + CRM data..."):
    try:
        sparta_df, sparta2_df, source_status = load_hybrid_data()
    except Exception as e:
        st.error("Failed to load the dashboard data. See logs for details.")
        logger.exception("Failed to load hybrid dashboard data: %s", e)
        st.stop()


@st.cache_data(ttl=DATA_CACHE_TTL, show_spinner=False)
def build_master_dataframe(app_df: pd.DataFrame, portal_df: pd.DataFrame) -> pd.DataFrame:
    """
    Merge application and portal records on Sale Date + normalized phone.

    Exact composite-key matching remains the primary rule. Two safe legacy-only
    reconciliation safeguards are applied before the merge:
      1. If a legacy phone appears exactly once in Sparta and exactly once in
         Sparta2, allow a phone-only fallback when the Sale Date differs.
         Ambiguous/reused phone numbers are never matched this way.
      2. If Sparta2 contains duplicate composite keys, retain the most advanced
         downstream status for the application (Live > Committed > Cancelled >
         other), rather than arbitrarily keeping the last row and potentially
         discarding a valid Live status.

    CRM records remain strictly matched on Sale Date + normalized phone.
    """
    apps = app_df.copy()
    portal = portal_df.copy()

    def ensure_record_keys(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        if "_RecordKey" not in frame.columns:
            frame["_RecordKey"] = ""

        existing = frame["_RecordKey"].fillna("").astype(str).str.strip()
        missing_mask = existing.eq("")
        if missing_mask.any():
            sale_dates = frame.get(
                "Sale Date Clean",
                pd.Series(index=frame.index, dtype="datetime64[ns]"),
            )
            phone_values = frame.get(
                "Telephone No.",
                pd.Series([""] * len(frame), index=frame.index, dtype=object),
            )
            generated_keys = [
                make_source_record_key(date_value, phone_value)
                for date_value, phone_value in zip(
                    sale_dates.loc[missing_mask], phone_values.loc[missing_mask]
                )
            ]
            frame.loc[missing_mask, "_RecordKey"] = generated_keys

        frame["_RecordKey"] = frame["_RecordKey"].fillna("").astype(str).str.strip()
        return frame

    apps = ensure_record_keys(apps)
    portal = ensure_record_keys(portal)

    # Conservative fallback for legacy-only records where the phone number is
    # unique in BOTH source datasets but the Sale Date differs. A phone used for
    # more than one application or portal record is deliberately not remapped.
    app_source = apps.get("Source", pd.Series("", index=apps.index)).fillna("").astype(str).str.strip().str.lower()
    portal_source = portal.get("Source", pd.Series("", index=portal.index)).fillna("").astype(str).str.strip().str.lower()
    legacy_app_mask = app_source.eq("excel / legacy")
    legacy_portal_mask = portal_source.eq("excel / legacy")

    apps["__PhoneJoinKey"] = apps.get(
        "Telephone No.", pd.Series("", index=apps.index)
    ).apply(normalized_phone_value)
    portal["__PhoneJoinKey"] = portal.get(
        "Telephone No.", pd.Series("", index=portal.index)
    ).apply(normalized_phone_value)

    app_phone_counts = apps.loc[
        legacy_app_mask & apps["__PhoneJoinKey"].ne("") & apps["_RecordKey"].ne("")
    ].groupby("__PhoneJoinKey").size()
    portal_phone_counts = portal.loc[
        legacy_portal_mask & portal["__PhoneJoinKey"].ne("") & portal["_RecordKey"].ne("")
    ].groupby("__PhoneJoinKey").size()

    unique_legacy_phones = set(
        app_phone_counts[app_phone_counts.eq(1)].index
    ).intersection(
        set(portal_phone_counts[portal_phone_counts.eq(1)].index)
    )
    app_key_by_unique_phone = (
        apps.loc[legacy_app_mask & apps["__PhoneJoinKey"].isin(unique_legacy_phones)]
        .set_index("__PhoneJoinKey")["_RecordKey"]
        .to_dict()
    )

    fallback_candidate_mask = (
        legacy_portal_mask
        & portal["__PhoneJoinKey"].isin(unique_legacy_phones)
        & portal["_RecordKey"].ne("")
    )
    fallback_new_keys = portal.loc[fallback_candidate_mask, "__PhoneJoinKey"].map(app_key_by_unique_phone)
    fallback_remap_mask = pd.Series(False, index=portal.index, dtype=bool)
    fallback_candidate_index = portal.index[fallback_candidate_mask]
    if len(fallback_candidate_index):
        fallback_valid = fallback_new_keys.notna() & portal.loc[
            fallback_candidate_index, "_RecordKey"
        ].ne(fallback_new_keys)
        fallback_remap_mask.loc[fallback_candidate_index] = fallback_valid.to_numpy()
    fallback_remap_count = int(fallback_remap_mask.sum())
    if fallback_remap_count:
        portal.loc[fallback_remap_mask, "_RecordKey"] = fallback_new_keys.loc[
            fallback_remap_mask[fallback_remap_mask].index
        ]

    portal_valid = portal[portal["_RecordKey"].ne("")].copy()
    duplicate_portal_key_rows = int(
        portal_valid.duplicated("_RecordKey", keep=False).sum()
    ) if not portal_valid.empty else 0
    app_duplicate_key_rows = int(
        apps.loc[apps["_RecordKey"].ne(""), "_RecordKey"].duplicated(keep=False).sum()
    )

    # Match repeated composite keys one-to-one instead of dropping every
    # duplicate except the last. If Sparta2 has more rows for a key than Sparta
    # has applications, retain the last N portal rows (the source's latest row
    # order) for the N available application rows. This avoids a cartesian join
    # while preserving distinct same-day applications whenever both sheets
    # contain corresponding duplicate keys.
    apps["__JoinOccurrence"] = apps.groupby("_RecordKey", sort=False).cumcount()
    if not portal_valid.empty:
        portal_valid["__PortalOriginalOrder"] = np.arange(len(portal_valid))
        app_key_counts = apps.loc[apps["_RecordKey"].ne("")].groupby("_RecordKey").size()
        portal_valid["__ApplicationCountForKey"] = (
            portal_valid["_RecordKey"].map(app_key_counts).fillna(0).astype(int)
        )
        portal_valid["__PortalRowsFromStart"] = portal_valid.groupby(
            "_RecordKey", sort=False
        ).cumcount()
        portal_valid["__PortalRowsFromEnd"] = portal_valid.iloc[::-1].groupby(
            "_RecordKey", sort=False
        ).cumcount().iloc[::-1].to_numpy()
        portal_valid = portal_valid[
            portal_valid["__PortalRowsFromEnd"] < portal_valid["__ApplicationCountForKey"]
        ].copy()
        portal_valid["__JoinOccurrence"] = portal_valid.groupby(
            "_RecordKey", sort=False
        ).cumcount()
        portal_valid = portal_valid.drop(
            columns=[
                "__PortalOriginalOrder", "__ApplicationCountForKey",
                "__PortalRowsFromStart", "__PortalRowsFromEnd",
            ]
        )

    if not portal_valid.empty:
        merged = apps.merge(
            portal_valid,
            on=["_RecordKey", "__JoinOccurrence"],
            how="left",
            suffixes=("", "_portal"),
            validate="one_to_one",
        )
    else:
        merged = apps.copy()


    # Internal helper must not leak into dashboard display/performance tables.
    merged = merged.drop(
        columns=[
            c for c in merged.columns
            if c.startswith("__PhoneJoinKey") or c == "__JoinOccurrence"
        ],
        errors="ignore",
    )

    # Reconciliation diagnostics are written to Streamlit logs to make any
    # remaining source-side mismatch visible instead of silently hiding it.
    app_keys = set(apps.loc[apps["_RecordKey"].ne(""), "_RecordKey"])
    portal_live_mask = (
        portal_valid.get("Portal Status Clean", pd.Series("", index=portal_valid.index))
        .fillna("").astype(str).str.strip().str.lower().eq("live")
    ) if not portal_valid.empty else pd.Series(dtype=bool)
    unmatched_live_portal_rows = int((portal_live_mask & ~portal_valid["_RecordKey"].isin(app_keys)).sum()) if not portal_valid.empty else 0
    portal_live_raw_count = int(
        portal.get("Portal Status Clean", pd.Series("", index=portal.index))
        .fillna("").astype(str).str.strip().str.lower().eq("live").sum()
    )
    portal_live_resolved_count = int(portal_live_mask.sum()) if not portal_valid.empty else 0
    portal_live_duplicate_excess = max(0, portal_live_raw_count - portal_live_resolved_count)
    app_duplicate_key_rows = int(
        apps.loc[apps["_RecordKey"].ne(""), "_RecordKey"].duplicated(keep=False).sum()
    )
    reconciliation_info = {
        "portal_live_raw_rows": portal_live_raw_count,
        "portal_live_unique_keys": portal_live_resolved_count,
        "portal_live_duplicate_excess": portal_live_duplicate_excess,
        "portal_duplicate_key_rows": duplicate_portal_key_rows,
        "application_duplicate_key_rows": app_duplicate_key_rows,
        "legacy_unique_phone_fallback_remaps": fallback_remap_count,
        "portal_live_unmatched_application_keys": unmatched_live_portal_rows,
    }
    merged.attrs["portal_reconciliation"] = reconciliation_info
    logger.info(
        "Portal reconciliation: %s raw Live portal rows; %s unique Live portal keys; "
        "%s duplicate Live row excess; %s duplicate portal-key rows resolved; "
        "%s application duplicate-key rows; %s unique-phone legacy fallback remaps; "
        "%s Live portal keys still unmatched to applications.",
        portal_live_raw_count, portal_live_resolved_count,
        portal_live_duplicate_excess, duplicate_portal_key_rows,
        app_duplicate_key_rows, fallback_remap_count, unmatched_live_portal_rows,
    )
    if unmatched_live_portal_rows:
        logger.warning(
            "%s Live portal records could not be assigned to an application using exact Sale Date + phone "
            "or a unique legacy phone fallback. They cannot be counted as distinct application outcomes "
            "without an unambiguous application match.",
            unmatched_live_portal_rows,
        )

    return merged


master_raw_df = build_master_dataframe(sparta_df, sparta2_df)

with st.spinner("Loading attendance data..."):
    attendance_df = load_attendance_data()

if not attendance_df.empty:
    attendance_df, attendance_agent_mapping = attach_attendance_advisors(
        attendance_df, master_raw_df
    )
else:
    attendance_agent_mapping = {}

def assign_periods(df: pd.DataFrame, date_col: str = "Sale Date Clean", default_period: str = "2026-01"):
    if date_col in df.columns and not df[date_col].dropna().empty:
        df["Month_Year"] = df[date_col].dt.strftime("%B %Y")
        df["Period_Sort"] = df[date_col].dt.to_period("M")
    else:
        df["Month_Year"] = "Unknown"
        df["Period_Sort"] = pd.Period(default_period, freq="M")
    return df

master_raw_df = assign_periods(master_raw_df)
sparta2_df = assign_periods(sparta2_df)

# Source-boundary and portal-reconciliation diagnostics remain in app logs.

if attendance_df.empty:
    st.warning(
        "Attendance source unavailable. SPD will display '-' until the attendance sheet is available."
    )
else:
    st.caption(
        f"Attendance source connected · {attendance_df['Name'].nunique():,} people · "
        f"{attendance_df['Date Clean'].min().strftime('%d %b %Y')} to "
        f"{attendance_df['Date Clean'].max().strftime('%d %b %Y')}"
    )

if source_status["crm_error"]:
    st.warning(
        "CRM source warning: "
        + str(source_status["crm_error"])
        + " Historical Excel / legacy data is still available."
    )

# ==========================================================
# FILTERS SECTION
# ==========================================================
render_section_heading("CONTROLS", "Filters", "Choose the reporting window and which agent groups should be included.")

with st.container(border=True):
    if "Sale Date Clean" in master_raw_df.columns and not master_raw_df["Sale Date Clean"].dropna().empty:
        available_months = ["All Months"] + list(
            master_raw_df["Sale Date Clean"].dt.to_period("M").drop_duplicates().sort_values(ascending=False).dt.strftime("%B %Y")
        )
    else:
        available_months = ["All Months"]

    valid_dates = master_raw_df["Sale Date Clean"].dropna() if "Sale Date Clean" in master_raw_df.columns else pd.Series(dtype="datetime64[ns]")
    min_date = valid_dates.min().date() if not valid_dates.empty else datetime.today().date()
    max_date = valid_dates.max().date() if not valid_dates.empty else datetime.today().date()

    filter_col1, filter_col2, filter_col3 = st.columns([1, 1, 1])
    with filter_col1:
        selected_month = st.selectbox("Select Month", options=available_months, index=0)
    with filter_col2:
        start_date = st.date_input("Start Date", value=min_date, min_value=min_date, max_value=max_date, format="DD/MM/YYYY")
    with filter_col3:
        end_date = st.date_input("End Date", value=max_date, min_value=min_date, max_value=max_date, format="DD/MM/YYYY")

    st.markdown("##### Tag Visibility Filters")
    tag_col1, tag_col2, tag_col3, tag_col4 = st.columns([1, 1, 1, 1])
    with tag_col1:
        include_new = st.checkbox("Include 'New' Agents", value=True)
    with tag_col2:
        include_cs = st.checkbox("Include 'Customer Service' Agents", value=True)
    with tag_col3:
        include_left = st.checkbox("Include 'Left' Agents", value=False)
    with tag_col4:
        include_untagged = st.checkbox("Include Untagged Names", value=True)

# ==========================================================
# Projection assumptions (fixed defaults; editable controls removed)
# ==========================================================
# Keep the established forecast formula and default weights so projected-live
# figures remain unchanged, while removing the Projection Weights UI.
committed_pct_input = 60
welcome_pending_pct_input = 35
quality_pending_pct_input = 25
committed_frac = committed_pct_input / 100.0
welcome_pending_frac = welcome_pending_pct_input / 100.0
quality_pending_frac = quality_pending_pct_input / 100.0

if start_date > end_date:
    st.error("Error: Start Date must be earlier than or equal to End Date.")
    master_df = master_raw_df.copy()
    filtered_portal_df = sparta2_df.copy()
else:
    if "Sale Date Clean" in master_raw_df.columns:
        date_mask = (master_raw_df["Sale Date Clean"].dt.date >= start_date) & (master_raw_df["Sale Date Clean"].dt.date <= end_date)
        if selected_month != "All Months":
            date_mask &= master_raw_df["Month_Year"] == selected_month
        master_df = master_raw_df[date_mask].copy()
    else:
        master_df = master_raw_df.copy()

    if "Sale Date Clean" in sparta2_df.columns:
        portal_date_mask = (sparta2_df["Sale Date Clean"].dt.date >= start_date) & (sparta2_df["Sale Date Clean"].dt.date <= end_date)
        if selected_month != "All Months":
            portal_date_mask &= sparta2_df["Month_Year"] == selected_month
        filtered_portal_df = sparta2_df[portal_date_mask].copy()
    else:
        filtered_portal_df = sparta2_df.copy()

# ==========================================================
# KPI OVERVIEW — compact, grouped cards
# ==========================================================
render_section_heading(
    "AT A GLANCE",
    "Key performance indicators",
    "A compact view of the application funnel, welcome progress, provisioning, and committed/live pipeline.",
)

def count_status(df: pd.DataFrame, column: str, target_val: str) -> int:
    return int((df[column] == target_val).sum()) if column in df.columns else 0


def get_pct(part: int, total: int) -> str:
    return "0.0%" if total == 0 else f"{(part / total * 100):.1f}%"


def count_non_pending_applications(df: pd.DataFrame, status_columns: List[str]) -> int:
    """Count stage-rate-eligible rows, excluding pending states and inbound cancels.

    Inbound-cancelled CRM records are separate from the funnel and therefore
    cannot enter Welcome or Live conversion denominators either.
    """
    if df is None or df.empty:
        return 0
    eligible = pd.Series(True, index=df.index, dtype=bool)
    if "Inbound Cancelled" in df.columns:
        inbound_flag = df["Inbound Cancelled"].fillna(False).astype(bool)
        eligible &= ~inbound_flag
    for column in status_columns:
        if column in df.columns:
            normalized = df[column].fillna("").astype(str).str.strip().str.lower()
            eligible &= ~normalized.isin({"pending", "inbound cancelled"})
    return int(eligible.sum())


def qa_pass_rate_eligible_mask(df: pd.DataFrame) -> pd.Series:
    """Return rows included in QA pass-rate denominator.

    Legacy rules are preserved (exclude legacy QA Pending only). CRM Rework is
    categorized as Pending, so CRM QA Pending (including Rework) and Inbound
    Cancelled are excluded from the QA pass-rate denominator.
    """
    if df is None or df.empty:
        return pd.Series(False, index=getattr(df, "index", []), dtype=bool)

    status = (
        df.get("Quality Status Clean", pd.Series("", index=df.index))
        .fillna("").astype(str).str.strip().str.lower()
    )
    source = (
        df.get("Source", pd.Series("", index=df.index))
        .fillna("").astype(str).str.strip().str.upper()
    )
    eligible = status.ne("pending")
    is_crm = source.eq("CRM")
    eligible &= ~(is_crm & status.eq("inbound cancelled"))
    if "Inbound Cancelled" in df.columns:
        eligible &= ~df["Inbound Cancelled"].fillna(False).astype(bool)
    return eligible.astype(bool)


def count_qa_pass_rate_denominator(df: pd.DataFrame) -> int:
    """Count QA pass-rate eligible rows, applying source-specific CRM rules."""
    return int(qa_pass_rate_eligible_mask(df).sum())


total_applications = len(master_df)
portal_total = len(filtered_portal_df)
q_approved = count_status(master_df, "Quality Status Clean", "Approved")
q_rework = count_status(master_df, "Quality Status Clean", "Rework")
q_cancelled = count_status(master_df, "Quality Status Clean", "Cancelled")
q_pending = count_status(master_df, "Quality Status Clean", "Pending")
inbound_cancelled = int(
    master_df.get("Inbound Cancelled", pd.Series(False, index=master_df.index))
    .fillna(False).astype(bool).sum()
)
wc_done = count_status(master_df, "Welcome Status Clean", "Done")
wc_cancelled = count_status(master_df, "Welcome Status Clean", "Cancelled")
wc_pending = count_status(master_df, "Welcome Status Clean", "Pending")
provisioning_completed = count_status(master_df, "Provisioning Status Clean", "Completed")
provisioning_pending = count_status(master_df, "Provisioning Status Clean", "Pending")
provisioning_cancelled = count_status(master_df, "Provisioning Status Clean", "Cancelled")
portal_live = count_status(filtered_portal_df, "Portal Status Clean", "Live")
portal_committed = count_status(filtered_portal_df, "Portal Status Clean", "Committed")
portal_cancelled = count_status(filtered_portal_df, "Portal Status Clean", "Cancelled")


def render_kpi_compartment(title, subtitle, icon, theme, grid_class, metrics):
    """Return compact KPI group HTML for placement inside Streamlit columns."""
    tiles = []
    for label, value, detail, accent, tint in metrics:
        tiles.append(
            f"""<div class="sparta-kpi-tile" style="--tile-accent:{accent};--tile-tint:{tint};">
                <div class="sparta-kpi-label">{escape(str(label))}</div>
                <div class="sparta-kpi-value">{int(value):,}</div>
                <div class="sparta-kpi-detail">{escape(str(detail))}</div>
            </div>"""
        )
    return (
        f"""<section class="sparta-kpi-group {theme}">
          <div class="sparta-kpi-group-head">
            <div class="sparta-kpi-group-mark">{escape(icon)}</div>
            <div>
              <div class="sparta-kpi-group-subtitle">{escape(subtitle)}</div>
              <div class="sparta-kpi-group-title">{escape(title)}</div>
            </div>
          </div>
          <div class="sparta-kpi-grid {grid_class}">{''.join(tiles)}</div>
        </section>"""
    )


def _outcome_text(value) -> str:
    """Normalize a single source status for outcome classification."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "null", "nat", "(blank)"}:
        return ""
    text = text.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip()


def _is_cancel_status(raw_value: str, clean_value: str = "") -> bool:
    """Recognize explicit cancellation/rejection statuses, not free-text reasons."""
    raw = _outcome_text(raw_value).lower()
    clean = _outcome_text(clean_value).lower()
    if clean == "cancelled":
        return True
    return bool(re.search(
        r"cancel|canceled|reject|rejected|rejection|declin|duplicate|\bhold\b|\bn/a\b|rec in accessible",
        raw,
        re.IGNORECASE,
    ))


def _original_status_value(raw_value, fallback="") -> str:
    """Return the source status as displayed, without renaming or recategorizing it."""
    if raw_value is not None:
        try:
            if pd.isna(raw_value):
                raw_value = ""
        except (TypeError, ValueError):
            pass
    text = str(raw_value).strip() if raw_value is not None else ""
    if text.lower() in {"nan", "none", "null", "nat"}:
        text = ""
    if text:
        return text
    fallback_text = str(fallback).strip() if fallback is not None else ""
    return fallback_text if fallback_text else "(blank)"


def classify_application_outcome(row: pd.Series):
    """Assign each application once to Live, Pending, Cancelled, or Awaiting downstream.

    The chart leaf is the original source status value, not a dashboard-created
    description. The source field/stage is retained separately so identical
    values from different CRM columns remain distinguishable.

    Cancellation precedence follows the earliest stage reached:
    Inbound -> Quality -> Welcome -> Provisioning -> Dispatch -> Confirmation
    -> Onboarding. A Provisioning cancellation therefore cannot be counted
    again as a later Committed/Live cancellation.
    """
    source = _outcome_text(row.get("Source", "")) or "Unknown"
    is_crm = source.strip().lower() == "crm"

    inbound_value = row.get("Inbound Cancelled", False)
    try:
        inbound = False if pd.isna(inbound_value) else str(inbound_value).strip().lower() in {"true", "1", "yes"}
    except (TypeError, ValueError):
        inbound = str(inbound_value).strip().lower() in {"true", "1", "yes"}
    inbound_status_raw = _original_status_value(row.get("Inbound Status", ""), row.get("Inbound Status Clean", ""))
    inbound_status_norm = _outcome_text(row.get("Inbound Status", "")).lower()
    inbound_clean = _outcome_text(row.get("Inbound Status Clean", "")).lower()
    if inbound or inbound_clean == "inbound cancelled" or inbound_status_norm in {
        "inbound cancel", "inbound cancelled", "inbound canceled"
    }:
        return "Cancelled", "Inbound Status", inbound_status_raw

    # Keep original source values untouched for display; normalized copies are
    # used only for classification comparisons.
    quality_source_raw = row.get("Quality Status", "")
    welcome_source_raw = row.get("Welcome Status", "")
    provisioning_source_raw = row.get("Provisioning Status", "")
    dispatch_source_raw = row.get("Letter Status", row.get("LetterStatus", ""))
    confirmation_source_raw = row.get("Confirmation Status", "")
    if not _outcome_text(confirmation_source_raw):
        confirmation_source_raw = row.get("Call Status", "")
    onboarding_source_raw = row.get("Final Status", "")
    if not _outcome_text(onboarding_source_raw):
        onboarding_source_raw = row.get("Portal Status", "")
    portal_source_raw = row.get("Portal Status", "")

    quality_raw = _outcome_text(quality_source_raw)
    quality_clean = _outcome_text(row.get("Quality Status Clean", ""))
    welcome_raw = _outcome_text(welcome_source_raw)
    welcome_clean = _outcome_text(row.get("Welcome Status Clean", ""))
    provisioning_raw = _outcome_text(provisioning_source_raw)
    provisioning_clean = _outcome_text(row.get("Provisioning Status Clean", ""))
    dispatch_raw = _outcome_text(dispatch_source_raw)
    confirmation_raw = _outcome_text(confirmation_source_raw)
    onboarding_raw = _outcome_text(onboarding_source_raw)
    portal_raw = _outcome_text(portal_source_raw)
    portal_clean = _outcome_text(row.get("Portal Status Clean", ""))

    # ------------------------------------------------------------------
    # AUTHORITATIVE DOWNSTREAM OUTCOME RECONCILIATION
    # ------------------------------------------------------------------
    # The Full KPI Breakdown calculates Live / Committed / Live Cancelled
    # from the normalized Portal Status Clean field. That downstream result
    # must take precedence over earlier QA or Welcome statuses. For example,
    # an application can have an earlier Welcome cancellation marker and
    # still have subsequently progressed to Live in Sparta2 / CRM onboarding.
    #
    # Priority for every source:
    #   1. Inbound Cancelled (handled above; standalone cancellation)
    #   2. Portal Status Clean = Live       -> Live
    #   3. Portal Status Clean = Committed  -> Pending
    #   4. Otherwise, use the existing stage-by-stage cancellation rules
    #      and pending fallback below.
    #
    # Legacy Portal Status Clean is produced by the exact same categorizer
    # used in the Full KPI table (raw Pending / Active / Completed / Live
    # becomes Live; Commit / In Progress / Processing becomes Committed).
    # CRM Portal Status Clean is produced by derive_crm_portal_status.
    if portal_clean.lower() == "live":
        return "Live", "Portal Status", _original_status_value(
            portal_source_raw, portal_clean
        )

    if portal_clean.lower() == "committed":
        # Legacy status normalisation historically treats a blank Portal Status
        # as "Committed". That default must not turn a completed Welcome call
        # into a Pending application when no downstream status was actually
        # recorded. Keep genuine/explicit committed statuses as Pending.
        portal_status_is_explicit = bool(_outcome_text(portal_source_raw))
        if is_crm or portal_status_is_explicit or welcome_clean.lower() != "done":
            return "Pending", "Portal Status", _original_status_value(
                portal_source_raw, portal_clean
            )
        return "Awaiting downstream", "Welcome Status", _original_status_value(
            welcome_source_raw, welcome_clean
        )

    # Legacy / Excel does not have CRM's Provisioning / Dispatch / Confirmation
    # ownership rules. If no active downstream Portal result exists, retain
    # the established QA -> Welcome -> Portal cancellation precedence.
    if not is_crm:
        if quality_clean.lower() == "cancelled":
            return "Cancelled", "Quality Status", _original_status_value(
                quality_source_raw, quality_clean
            )

        if welcome_clean.lower() == "cancelled":
            return "Cancelled", "Welcome Status", _original_status_value(
                welcome_source_raw, welcome_clean
            )

        if portal_clean.lower() == "cancelled":
            return "Cancelled", "Portal Status", _original_status_value(
                portal_source_raw, portal_clean
            )

        # Welcome Done is a completed stage, not a Pending status. If there is
        # no explicit downstream Portal result, expose it separately rather
        # than misclassifying it as Pending or inventing a cancellation/live.
        if welcome_clean.lower() == "done":
            return "Awaiting downstream", "Welcome Status", _original_status_value(
                welcome_source_raw, welcome_clean
            )

        # There may be no matching Sparta2 row for an application yet. Keep
        # the most advanced populated application-stage value for the exact
        # status tooltip, but classify the overall application as Pending.
        for stage_name, raw_value in [
            ("Welcome Status", welcome_source_raw),
            ("Quality Status", quality_source_raw),
        ]:
            if _outcome_text(raw_value):
                return "Pending", stage_name, _original_status_value(raw_value)

        return "Pending", "Application Status", "(blank)"

    # Use original source field names for CRM records. CRM retains its own
    # stage-by-stage cancellation precedence and onboarding classification.
    welcome_stage = "Welcome Call Status" if is_crm else "Welcome Status"
    dispatch_stage = "LetterStatus (Dispatch Status)" if is_crm else "Letter Status"
    confirmation_stage = "Confirmation Status" if is_crm else "Call Status"
    onboarding_stage = (
        "Committed (Live) Status (Onboarding Status)" if is_crm else "Portal Status"
    )

    cancellation_stages = [
        ("Quality Status", quality_raw, quality_clean, quality_source_raw),
        (welcome_stage, welcome_raw, welcome_clean, welcome_source_raw),
        ("Provisioning Status", provisioning_raw, provisioning_clean, provisioning_source_raw),
        (dispatch_stage, dispatch_raw, "", dispatch_source_raw),
        (confirmation_stage, confirmation_raw, "", confirmation_source_raw),
        (onboarding_stage, onboarding_raw, "", onboarding_source_raw),
    ]
    for stage_name, raw_value, clean_value, original_value in cancellation_stages:
        if _is_cancel_status(raw_value, clean_value):
            return "Cancelled", stage_name, _original_status_value(original_value, clean_value)

    # Portal-only legacy cancellation values are retained exactly as sourced.
    if portal_clean.lower() == "cancelled":
        return "Cancelled", "Portal Status", _original_status_value(portal_source_raw, portal_clean)

    onboarding_norm = onboarding_raw.lower()
    if re.search(r"\bonboarding\s+approved\b", onboarding_norm):
        return "Live", onboarding_stage, _original_status_value(onboarding_source_raw)
    if re.search(r"\bport\s*[- ]\s*pending\b", onboarding_norm):
        return "Live", onboarding_stage, _original_status_value(onboarding_source_raw)
    # Preserve historical legacy values rather than replacing them with a new label.
    if re.fullmatch(r"live|active", onboarding_norm):
        return "Live", onboarding_stage, _original_status_value(onboarding_source_raw)

    # A completed Welcome call with no recorded later-stage status is not a
    # Pending status. Keep it as a separate, transparent outcome. Once any
    # downstream stage has a status, that more advanced status determines the
    # outcome below (or via the committed/live checks above).
    downstream_status_values = [
        onboarding_raw, confirmation_raw, dispatch_raw, provisioning_raw
    ]
    if welcome_clean.lower() == "done" and not any(
        _outcome_text(value) for value in downstream_status_values
    ):
        return "Awaiting downstream", welcome_stage, _original_status_value(
            welcome_source_raw, welcome_clean
        )

    # Everything else not explicitly Live, Cancelled, or Awaiting downstream
    # is Pending. Use the furthest populated stage and display its original
    # source status text verbatim.
    pending_candidates = [
        (onboarding_stage, onboarding_raw, onboarding_source_raw),
        (confirmation_stage, confirmation_raw, confirmation_source_raw),
        (dispatch_stage, dispatch_raw, dispatch_source_raw),
        ("Provisioning Status", provisioning_raw, provisioning_source_raw),
        (welcome_stage, welcome_raw, welcome_source_raw),
        ("Quality Status", quality_raw, quality_source_raw),
        # Non-cancellation inbound statuses (for example Inbound Hold or
        # Inbound To Be Extended) remain visible in the dedicated Inbound bucket
        # when no later stage has a status yet.
        ("Inbound Status", inbound_status_norm, row.get("Inbound Status", "")),
    ]
    for stage_name, normalized_value, original_value in pending_candidates:
        if normalized_value:
            return "Pending", stage_name, _original_status_value(original_value)

    # A legacy portal status may be populated even when its underlying CRM-like
    # stage columns are blank. Keep that exact status visible in the chart.
    if portal_raw:
        return "Pending", "Portal Status", _original_status_value(portal_source_raw)

    return "Pending", "Application Status", "(blank)"


def outcome_stage_bucket(stage_name: str) -> str:
    """Map source fields into the six requested hierarchy buckets.

    Dispatch/Letter fields are grouped with Confirmation in the chart, while
    their exact original field names remain visible in the reconciliation table
    and hover source details.
    """
    stage = _outcome_text(stage_name).lower()
    if stage == "inbound status":
        return "Inbound"
    if "quality" in stage:
        return "Quality"
    if "welcome" in stage:
        return "Welcome"
    if "provision" in stage:
        return "Provisioning"
    if "dispatch" in stage or "letter" in stage or "confirmation" in stage or stage == "call status":
        return "Confirmation"
    # Portal / onboarding and the final blank fallback are shown under the
    # requested Onboarding bucket so that every application remains visible.
    return "Onboarding"


def build_application_outcome_hierarchy(df: pd.DataFrame):
    """Return exclusive outcomes grouped by the requested stage buckets."""
    columns = ["Outcome", "Bucket", "Source", "Stage", "Status"]
    if df is None or df.empty:
        empty = pd.DataFrame(columns=columns)
        table = pd.DataFrame(columns=columns + ["Applications", "% of Total"])
        return empty, table, {"Live": 0, "Pending": 0, "Cancelled": 0, "Awaiting downstream": 0}

    outcomes = df.apply(classify_application_outcome, axis=1, result_type="expand")
    outcomes.columns = ["Outcome", "Stage", "Status"]
    outcomes["Bucket"] = outcomes["Stage"].apply(outcome_stage_bucket)
    outcomes["Source"] = (
        df.get("Source", pd.Series("Unknown", index=df.index))
        .fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    )
    total = len(outcomes)
    outcome_order = ["Live", "Pending", "Cancelled", "Awaiting downstream"]
    summary = (
        outcomes["Outcome"].value_counts()
        .reindex(outcome_order, fill_value=0).astype(int).to_dict()
    )
    bucket_table = (
        outcomes.groupby(["Outcome", "Bucket", "Source", "Stage", "Status"], dropna=False)
        .size().rename("Applications").reset_index()
    )
    stage_order = {
        "Inbound": 0,
        "Quality": 1,
        "Welcome": 2,
        "Provisioning": 3,
        "Confirmation": 4,
        "Onboarding": 5,
    }
    bucket_order = {name: i for i, name in enumerate(
        ["Inbound", "Quality", "Welcome", "Provisioning", "Confirmation", "Onboarding"]
    )}
    bucket_table["Outcome Order"] = bucket_table["Outcome"].map(
        {name: i for i, name in enumerate(outcome_order)}
    )
    bucket_table["Bucket Order"] = bucket_table["Bucket"].map(bucket_order).fillna(99)
    bucket_table["Source Order"] = bucket_table["Source"].map(
        {"CRM": 0, "Excel / Legacy": 1}
    ).fillna(2)
    bucket_table = bucket_table.sort_values(
        ["Outcome Order", "Bucket Order", "Source Order", "Applications", "Status"],
        ascending=[True, True, True, False, True],
    ).drop(columns=["Outcome Order", "Bucket Order", "Source Order"])
    bucket_table["% of Total"] = (
        bucket_table["Applications"] / total * 100
    ).map(lambda value: f"{value:.1f}%")

    if sum(summary.values()) != total or int(bucket_table["Applications"].sum()) != total:
        raise ValueError("Application outcome hierarchy does not reconcile to total applications.")
    return outcomes.reset_index(drop=True), bucket_table.reset_index(drop=True), summary


def classify_application_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Classify each application using exactly the same rules as the sunburst."""
    columns = ["Outcome", "Stage", "Status", "Bucket", "Source"]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)

    classified = df.apply(classify_application_outcome, axis=1, result_type="expand")
    classified.columns = ["Outcome", "Stage", "Status"]
    classified["Bucket"] = classified["Stage"].apply(outcome_stage_bucket)
    classified["Source"] = (
        df.get("Source", pd.Series("Unknown", index=df.index))
        .fillna("Unknown").astype(str).str.strip().replace("", "Unknown").to_numpy()
    )
    return classified.reset_index(drop=True)


def reconcile_legacy_portal_outcomes_with_full_kpi(
    classified: pd.DataFrame,
    application_df: pd.DataFrame,
    portal_df: pd.DataFrame,
    group_columns: List[str],
) -> pd.DataFrame:
    """Attach legacy Full KPI stage-component diagnostics to each reporting group.

    These stage components can overlap and are retained only as diagnostics.
    They are deliberately not used for Concise outcome totals, which come from
    the exclusive per-application classifier.
    """
    if classified is None or classified.empty:
        return classified.copy() if classified is not None else pd.DataFrame()
    if application_df is None or application_df.empty or portal_df is None:
        return classified.copy()
    if len(classified) != len(application_df):
        raise ValueError(
            "Concise outcome reconciliation requires one classified row per application row "
            f"(classified={len(classified)}, applications={len(application_df)})."
        )

    out = classified.copy().reset_index(drop=True)
    app = application_df.copy().reset_index(drop=True)
    portal = portal_df.copy().reset_index(drop=True)
    missing_groups = [c for c in group_columns if c not in app.columns or c not in portal.columns]
    if missing_groups:
        logger.warning("Legacy concise reconciliation skipped; grouping columns missing: %s", ", ".join(missing_groups))
        return out

    def _is_legacy(frame: pd.DataFrame) -> pd.Series:
        src = frame.get("Source", pd.Series("", index=frame.index)).fillna("").astype(str).str.strip().str.lower()
        return src.isin({"excel / legacy", "excel/legacy", "legacy", "excel"})

    def _key_part(value):
        try:
            if pd.isna(value):
                return "<NA>"
        except (TypeError, ValueError):
            pass
        return str(value)

    def _keys(frame: pd.DataFrame) -> pd.Series:
        return pd.Series(
            [tuple(_key_part(row[c]) for c in group_columns) for _, row in frame[group_columns].iterrows()],
            index=frame.index, dtype=object,
        )

    def _count(frame: pd.DataFrame, column: str, target: str) -> int:
        if column not in frame.columns:
            return 0
        vals = frame[column].fillna("").astype(str).str.strip().str.lower()
        return int(vals.eq(target.lower()).sum())

    legacy_component_columns = (
        "_Legacy_Concise_Pending",
        "_Legacy_Concise_Cancelled",
        "_Legacy_Concise_Live",
        "_Legacy_Concise_Welcome_Pending",
        "_Legacy_Concise_Committed_Rem",
        "_Legacy_Concise_Welcome_Cancelled",
        "_Legacy_Concise_Live_Cancelled",
    )
    for col in legacy_component_columns:
        out[col] = 0

    app_legacy = _is_legacy(app)
    portal_legacy = _is_legacy(portal)
    out_legacy = _is_legacy(out)
    if not out_legacy.any():
        return out

    app_keys = _keys(app)
    portal_keys = _keys(portal)
    # Work group-by-group, but record the exact component totals rather than
    # trying to force them into one outcome label per application row.
    for group_key in app_keys.loc[out_legacy].drop_duplicates().tolist():
        app_mask = app_legacy & app_keys.map(lambda value: value == group_key)
        portal_mask = portal_legacy & portal_keys.map(lambda value: value == group_key)
        app_group = app.loc[app_mask]
        portal_group = portal.loc[portal_mask]
        welcome_pending = _count(app_group, "Welcome Status Clean", "Pending")
        committed_rem = _count(portal_group, "Portal Status Clean", "Committed")
        welcome_cancelled = _count(app_group, "Welcome Status Clean", "Cancelled")
        live_cancelled = _count(portal_group, "Portal Status Clean", "Cancelled")
        target_live = _count(portal_group, "Portal Status Clean", "Live")

        target_pending = welcome_pending + committed_rem
        target_cancelled = welcome_cancelled + live_cancelled

        representative_indices = out.index[out_legacy & app_keys.map(lambda value: value == group_key)]
        if len(representative_indices) == 0:
            continue
        representative = representative_indices[0]
        out.at[representative, "_Legacy_Concise_Pending"] = int(target_pending)
        out.at[representative, "_Legacy_Concise_Cancelled"] = int(target_cancelled)
        out.at[representative, "_Legacy_Concise_Live"] = int(target_live)
        # Keep the actual Full KPI source components so hover text can show
        # the underlying values rather than only the combined concise total.
        out.at[representative, "_Legacy_Concise_Welcome_Pending"] = int(welcome_pending)
        out.at[representative, "_Legacy_Concise_Committed_Rem"] = int(committed_rem)
        out.at[representative, "_Legacy_Concise_Welcome_Cancelled"] = int(welcome_cancelled)
        out.at[representative, "_Legacy_Concise_Live_Cancelled"] = int(live_cancelled)

    logger.info(
        "Legacy Full KPI stage-component diagnostics attached. Concise outcome totals "
        "remain exclusive per application and are not overridden by overlapping stage totals."
    )
    return out

def get_sunburst_outcome_counts(
    classified: pd.DataFrame,
    legacy_counts_override: dict | None = None,
) -> dict:
    """Return Concise counts, using Full KPI components for legacy when supplied.

    The monthly Concise table passes a legacy_counts_override built by the same
    build_kpi_row() function as Full KPI. That makes the Legacy portion match
    Full KPI exactly. CRM and other non-legacy records remain mutually exclusive
    application-level outcomes from the shared classifier.

    Important: Full KPI components are stage counts and can overlap or include
    portal rows that do not have a one-to-one application row. When an override
    is supplied, the displayed legacy component counts are authoritative and
    the four displayed categories are therefore not guaranteed to sum to the
    Applications count. The non-override path remains the exclusive outcome
    split used by the Sunburst and performance views.
    """
    if classified is None:
        classified = pd.DataFrame(columns=["Outcome", "Source"])
    else:
        classified = classified.copy()

    valid_outcomes = ("Pending", "Cancelled", "Live", "Awaiting downstream")
    raw_outcomes = classified.get(
        "Outcome", pd.Series("Pending", index=classified.index)
    ).fillna("Pending").astype(str).str.strip()
    outcomes = raw_outcomes.where(raw_outcomes.isin(valid_outcomes), "Pending")
    result = {"Applications": int(len(classified)), "Pending": 0, "Cancelled": 0, "Live": 0, "Awaiting downstream": 0}

    if legacy_counts_override is None:
        for outcome in valid_outcomes:
            result[outcome] = int(outcomes.eq(outcome).sum())
        if sum(result[name] for name in valid_outcomes) != result["Applications"]:
            raise AssertionError("Concise outcomes do not reconcile to Applications.")
        return result

    source_values = (
        classified.get("Source", pd.Series("Unknown", index=classified.index))
        .fillna("Unknown").astype(str).str.strip().str.lower()
    )
    legacy_mask = source_values.isin({"excel / legacy", "excel/legacy", "legacy", "excel"})
    nonlegacy_outcomes = outcomes.loc[~legacy_mask]

    # Exact legacy values copied from the source-separated Full KPI row.
    for outcome in ("Pending", "Cancelled", "Live"):
        legacy_value = int(legacy_counts_override.get(outcome, 0) or 0)
        nonlegacy_value = int(nonlegacy_outcomes.eq(outcome).sum())
        result[outcome] = legacy_value + nonlegacy_value

    # Welcome Done with no downstream result remains visible as a separate
    # diagnostic category; this includes legacy application rows as before.
    result["Awaiting downstream"] = int(outcomes.eq("Awaiting downstream").sum())
    return result

def build_sunburst_category_tooltips(
    classified: pd.DataFrame,
    legacy_counts_override: dict | None = None,
) -> dict:
    """Show category, exact source status, component count, and source."""
    outcomes_order = ["Live", "Pending", "Cancelled", "Awaiting downstream"]
    result = {
        "Applications": "No applications",
        "Pending": "No Pending applications",
        "Cancelled": "No Cancelled applications",
        "Live": "No Live applications",
        "Awaiting downstream": "No applications with Welcome Done and no later-stage status",
    }
    if classified is None:
        classified = pd.DataFrame(columns=["Outcome", "Bucket", "Source", "Stage", "Status"])
    else:
        classified = classified.copy()

    required = ("Outcome", "Bucket", "Source", "Stage", "Status")
    if not all(column in classified.columns for column in required):
        counts = get_sunburst_outcome_counts(classified, legacy_counts_override)
        for outcome in outcomes_order:
            result[outcome] = f"{outcome}: {counts[outcome]:,}"
        result["Applications"] = "\n".join(result[name] for name in outcomes_order)
        return result

    source_values = classified["Source"].fillna("Unknown").astype(str).str.strip().str.lower()
    legacy_mask = source_values.isin({"excel / legacy", "excel/legacy", "legacy", "excel"})
    # Legacy Pending / Cancelled / Live are stage components copied from Full
    # KPI. Their original application-level outcome labels are not used for
    # those three tooltip buckets, but remain available for Awaiting downstream.
    if legacy_counts_override is not None:
        detail_classified = classified.loc[~legacy_mask | classified["Outcome"].astype(str).eq("Awaiting downstream")].copy()
    else:
        detail_classified = classified

    bucket_order = {
        name: index for index, name in enumerate(
            ["Inbound", "Quality", "Welcome", "Provisioning", "Confirmation", "Onboarding"]
        )
    }
    if detail_classified.empty:
        grouped = pd.DataFrame(columns=list(required) + ["Applications"])
    else:
        grouped = (
            detail_classified.groupby(list(required), dropna=False)
            .size().rename("Applications").reset_index()
        )
    if not grouped.empty:
        grouped["_OutcomeOrder"] = grouped["Outcome"].map(
            {name: index for index, name in enumerate(outcomes_order)}
        ).fillna(99)
        grouped["_BucketOrder"] = grouped["Bucket"].map(bucket_order).fillna(99)
        grouped["_SourceOrder"] = grouped["Source"].astype(str).str.lower().map(
            {"crm": 0, "excel / legacy": 1, "excel/legacy": 1, "legacy": 1, "excel": 1}
        ).fillna(2)
        grouped = grouped.sort_values(
            ["_OutcomeOrder", "_BucketOrder", "_SourceOrder", "Applications", "Status"],
            ascending=[True, True, True, False, True],
        )

    counts = get_sunburst_outcome_counts(classified, legacy_counts_override)
    detail_lines = {name: [f"{name}: {counts[name]:,}"] for name in outcomes_order}

    # Show exact raw status values beneath their Full KPI category names.
    if legacy_counts_override is not None:
        legacy_components = [
            ("Pending", "Welcome Pending", "Welcome Pending Statuses"),
            ("Pending", "Committed Rem.", "Committed Rem. Statuses"),
            ("Cancelled", "Welcome Cancelled", "Welcome Cancelled Statuses"),
            ("Cancelled", "Live Cancelled", "Live Cancelled Statuses"),
            ("Live", "Live", "Live Statuses"),
        ]
        for outcome, category, raw_key in legacy_components:
            component_count = int(legacy_counts_override.get(category, 0) or 0)
            if component_count <= 0:
                continue
            detail_lines[outcome].append(
                f"  {category} · Excel / Legacy: {component_count:,}"
            )
            for raw_status, raw_count in legacy_counts_override.get(raw_key, []) or []:
                detail_lines[outcome].append(
                    f"    {category} status: {raw_status} — {int(raw_count):,}"
                )

    for item in grouped.itertuples(index=False):
        outcome = str(item.Outcome).strip()
        if outcome not in detail_lines:
            outcome = "Pending"
        category = f"{str(item.Bucket).strip()} {outcome}".strip()
        stage = str(item.Stage).strip() or "(unknown stage)"
        status = str(item.Status).strip() or "(blank status)"
        source = str(item.Source).strip() or "Unknown source"
        detail_lines[outcome].append(
            f"  {category} · {stage}: {status} — {int(item.Applications):,} [{source}]"
        )

    for outcome in outcomes_order:
        if len(detail_lines[outcome]) > 1:
            result[outcome] = "\n".join(detail_lines[outcome])
        else:
            result[outcome] = detail_lines[outcome][0]

    all_lines = []
    for outcome in outcomes_order:
        if len(detail_lines[outcome]) > 1:
            all_lines.extend(detail_lines[outcome])
    result["Applications"] = "\n".join(all_lines) if all_lines else "No applications"
    return result

def format_sunburst_category_tooltip(classified: pd.DataFrame, outcome: str = "") -> str:
    """Compatibility wrapper for a single outcome or all outcome categories."""
    tooltips = build_sunburst_category_tooltips(classified)
    return tooltips.get(outcome, tooltips["Applications"]) if outcome else tooltips["Applications"]


def _compact_tooltip_attribute(value: str) -> str:
    """Escape a multiline tooltip for a native HTML title attribute."""
    return escape(str(value), quote=True).replace("\n", "&#10;")


def render_compact_performance_table_html(
    source_df: pd.DataFrame,
    entity_column: str,
    display_labels,
    table_id: str,
    legacy_portal_df: pd.DataFrame | None = None,
    legacy_portal_entity_column: str = "",
    colour_mode: str | None = None,
) -> tuple[str, int]:
    """Render staff outcomes with Agent -> Month -> Day -> status detail drill-down.

    Counts use the same existing application-level outcome classifier as the
    previous Concise performance view. This function only changes presentation
    and adds date-level navigation; it does not alter KPI or status rules.
    """
    if source_df is None or source_df.empty or entity_column not in source_df.columns:
        return "<div class='perf-empty'>No application records available.</div>", 180

    source = source_df.copy().reset_index(drop=True)
    entity_labels = (
        source[entity_column].fillna("").astype(str).str.strip()
        .replace("", "Unassigned").to_numpy()
    )
    classified = classify_application_rows(source)
    classified["_EntityLabel"] = entity_labels
    classified["_EntityKey"] = [normalize_person_key(v) for v in entity_labels]

    # Add stable Sale Date month/day keys for the nested performance view.
    if "Sale Date Clean" in source.columns:
        dates = pd.to_datetime(source["Sale Date Clean"], errors="coerce")
    else:
        dates = pd.Series(pd.NaT, index=source.index, dtype="datetime64[ns]")
    dates = dates.reset_index(drop=True)
    classified["_PerfMonthKey"] = (dates.dt.year * 100 + dates.dt.month).fillna(0).astype(int)
    classified["_PerfMonthLabel"] = dates.dt.strftime("%B %Y").fillna("Unknown date")
    classified["_PerfDayKey"] = dates.dt.strftime("%Y%m%d").fillna("")
    classified["_PerfDayLabel"] = dates.dt.strftime("%d %b %Y").fillna("")

    # Preserve the existing legacy portal diagnostic attachment. It remains
    # non-authoritative for the exclusive outcome counts shown in this table.
    if (
        legacy_portal_df is not None
        and legacy_portal_entity_column
        and legacy_portal_entity_column in legacy_portal_df.columns
    ):
        app_reconcile = source.copy().reset_index(drop=True)
        app_reconcile["_OutcomeEntityKey"] = classified["_EntityKey"].to_numpy()
        portal_reconcile = legacy_portal_df.copy().reset_index(drop=True)
        portal_reconcile["_OutcomeEntityKey"] = portal_reconcile[
            legacy_portal_entity_column
        ].fillna("").astype(str).apply(normalize_person_key)
        classified = reconcile_legacy_portal_outcomes_with_full_kpi(
            classified, app_reconcile, portal_reconcile, ["_OutcomeEntityKey"]
        )
        classified["_EntityLabel"] = entity_labels
        classified["_EntityKey"] = [normalize_person_key(v) for v in entity_labels]

    labels = []
    seen_keys = set()
    for value in display_labels:
        label = str(value).strip() or "Unassigned"
        key = normalize_person_key(label)
        if key not in seen_keys:
            labels.append(label)
            seen_keys.add(key)
    visible = classified[classified["_EntityKey"].isin(seen_keys)].copy()

    outcomes_order = ["Pending", "Cancelled", "Live", "Awaiting downstream"]
    outcome_classes = {
        "Pending": "pending",
        "Cancelled": "cancelled",
        "Live": "live",
        "Awaiting downstream": "awaiting",
    }
    gradient_enabled = colour_mode is not None
    colour_mode = (
        "Based on %"
        if gradient_enabled and str(colour_mode).strip().lower() in {"based on %", "based on percentage", "percentage", "%"}
        else "Based on value"
    )
    colour_targets = {
        "Pending": (245, 158, 11),
        "Cancelled": (239, 68, 68),
        "Live": (34, 197, 94),
        "Awaiting downstream": (100, 116, 139),
    }
    source_labels = {
        "crm": ("CRM", "crm"),
        "excel / legacy": ("Legacy Excel", "legacy"),
        "excel/legacy": ("Legacy Excel", "legacy"),
        "legacy": ("Legacy Excel", "legacy"),
        "excel": ("Legacy Excel", "legacy"),
    }

    def _performance_metrics(group: pd.DataFrame) -> dict:
        counts = get_sunburst_outcome_counts(group)
        total = int(counts.get("Applications", 0) or 0)
        metrics = {"Applications": total}
        for outcome in outcomes_order:
            count = int(counts.get(outcome, 0) or 0)
            metrics[outcome] = count
            metrics[f"{outcome} %"] = (count / total * 100.0) if total else 0.0
        return metrics

    def _performance_gradient_scales(groups) -> dict:
        scales = {}
        metric_rows = [_performance_metrics(group) for group in groups]
        for outcome in outcomes_order:
            metric_key = outcome if colour_mode == "Based on value" else f"{outcome} %"
            scales[outcome] = max(
                (float(row.get(metric_key, 0) or 0) for row in metric_rows),
                default=0.0,
            )
        return scales

    def _performance_gradient_colour(outcome: str, value: float, maximum: float) -> str:
        if value <= 0 or maximum <= 0:
            return ""
        ratio = max(0.0, min(1.0, float(value) / float(maximum)))
        blend = 0.12 + (0.72 * ratio)
        target = colour_targets[outcome]
        rgb = tuple(round(255 * (1 - blend) + channel * blend) for channel in target)
        return "#" + "".join(f"{channel:02x}" for channel in rgb)

    def render_cells(
        group: pd.DataFrame,
        gradient_scales: dict | None = None,
        apply_gradient: bool = True,
    ) -> str:
        metrics = _performance_metrics(group)
        total = int(metrics["Applications"])
        cells = [
            f'<td class="perf-num perf-apps" data-sort="{total}">{total:,}</td>'
        ]
        for outcome in outcomes_order:
            value = int(metrics[outcome])
            share = float(metrics[f"{outcome} %"])
            display = f"{value:,} <small>({share:.1f}%)</small>" if value else "-"
            style = ""
            if gradient_enabled and apply_gradient and gradient_scales is not None:
                measure = float(value) if colour_mode == "Based on value" else share
                shade = _performance_gradient_colour(
                    outcome, measure, float(gradient_scales.get(outcome, 0) or 0)
                )
                if shade:
                    style = f' style="background-color:{shade} !important;color:#172033;"'
            cells.append(
                f'<td class="perf-num perf-outcome-{outcome_classes[outcome]}" data-sort="{value}" '
                f'data-value="{value}" data-percent="{share:.4f}"{style}>{display}</td>'
            )
        return "".join(cells)

    def render_detail_panel(group: pd.DataFrame) -> str:
        """Render outcome/category/source/status cards with transparent shares."""
        if group is None or group.empty:
            return '<div class="perf-detail-empty">No category or status details available.</div>'
        values = get_sunburst_outcome_counts(group)
        outcome_cards = []
        required = {"Outcome", "Bucket", "Source", "Stage", "Status"}
        if not required.issubset(group.columns):
            return '<div class="perf-detail-empty">Status detail is unavailable for this group.</div>'

        for outcome in outcomes_order:
            outcome_total = int(values.get(outcome, 0) or 0)
            if outcome_total <= 0:
                continue
            outcome_group = group[group["Outcome"].astype(str).eq(outcome)].copy()
            category_groups = (
                outcome_group.groupby(["Bucket", "Source", "Stage"], dropna=False)
                .size().rename("Count").reset_index()
            )
            category_cards = []
            for item in category_groups.itertuples(index=False):
                bucket = str(item.Bucket).strip() or "Other"
                source_raw = str(item.Source).strip() or "Unknown"
                source_label, source_class = source_labels.get(
                    source_raw.lower(), (source_raw, "other")
                )
                stage = str(item.Stage).strip()
                category_count = int(item.Count)
                category_share = category_count / outcome_total * 100 if outcome_total else 0.0
                category_mask = (
                    outcome_group["Bucket"].astype(str).eq(bucket)
                    & outcome_group["Source"].astype(str).eq(source_raw)
                    & outcome_group["Stage"].astype(str).eq(stage)
                )
                category_group = outcome_group.loc[category_mask]
                statuses = (
                    category_group["Status"].fillna("(blank)").astype(str)
                    .replace("", "(blank)").value_counts()
                )
                status_rows = []
                for status, status_count_raw in statuses.items():
                    status_count = int(status_count_raw)
                    status_share = status_count / category_count * 100 if category_count else 0.0
                    status_rows.append(
                        '<div class="perf-status-row">'
                        f'<span class="perf-status-name">{escape(str(status))}</span>'
                        f'<span class="perf-status-value"><strong>{status_count:,}</strong>'
                        f'<small>{status_share:.1f}%</small></span>'
                        '</div>'
                    )

                category_hint = stage if bucket in {"Confirmation", "Onboarding"} else ""
                hint_html = (
                    f'<span class="perf-category-hint">{escape(category_hint)}</span>'
                    if category_hint else ""
                )
                category_cards.append(
                    '<div class="perf-category-card">'
                    '<div class="perf-category-head">'
                    '<div class="perf-category-name">'
                    f'<span>{escape(bucket)}</span>{hint_html}'
                    '</div>'
                    f'<div class="perf-category-count"><strong>{category_count:,}</strong>'
                    f'<small>{category_share:.1f}%</small></div>'
                    '</div>'
                    f'<div class="perf-category-source {source_class}">{escape(source_label)}</div>'
                    f'<div class="perf-status-list">{"".join(status_rows)}</div>'
                    '</div>'
                )

            outcome_cards.append(
                f'<section class="perf-outcome-card {outcome_classes[outcome]}">'
                '<div class="perf-outcome-head">'
                f'<span>{escape(outcome)}</span><strong>{outcome_total:,}</strong>'
                '</div>'
                '<div class="perf-outcome-note">Category % = share of outcome · Status % = share of category</div>'
                f'<div class="perf-category-grid">{"".join(category_cards)}</div>'
                '</section>'
            )

        return (
            '<div class="perf-detail-panel">'
            f'<div class="perf-detail-grid">{"".join(outcome_cards)}</div>'
            '</div>'
        )

    def make_details_row(detail_id: str, group: pd.DataFrame, parent_agent: str = "", parent_month: str = "") -> str:
        attrs = f' data-parent-agent="{escape(parent_agent)}"' if parent_agent else ""
        if parent_month:
            attrs += f' data-parent-month="{escape(parent_month)}"'
        return (
            f'<tr id="{escape(detail_id)}" class="perf-breakdown-row"{attrs}>'
            f'<td colspan="6">{render_detail_panel(group)}</td></tr>'
        )

    # Separate gradient scales at each drill-down level, matching the Monthly KPI table.
    agent_metric_groups = [
        visible[visible["_EntityKey"] == normalize_person_key(label)].copy()
        for label in labels
    ]
    month_metric_groups = [
        group.copy()
        for _, group in visible.groupby(["_EntityKey", "_PerfMonthKey"], dropna=False, sort=False)
    ] if not visible.empty else []
    day_metric_groups = [
        group.copy()
        for _, group in visible.groupby(["_EntityKey", "_PerfMonthKey", "_PerfDayKey"], dropna=False, sort=False)
    ] if not visible.empty else []
    agent_gradient_scales = _performance_gradient_scales(agent_metric_groups)
    month_gradient_scales = _performance_gradient_scales(month_metric_groups)
    day_gradient_scales = _performance_gradient_scales(day_metric_groups)

    html = f"""
    <style>
      html, body {{ margin:0; padding:0; height:100%; overflow:hidden; background:#fff; }}
      .perf-table-wrap {{ width:100%; height:100%; max-height:100%; box-sizing:border-box; overflow:auto; border:1px solid #dce5f0; border-radius:15px; background:#fff; box-shadow:0 8px 25px rgba(15,23,42,.055); scrollbar-width:thin; scrollbar-color:#cbd5e1 #f8fafc; }}
      table.perf-table {{ width:100%; border-collapse:separate; border-spacing:0; font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif; font-size:.86rem; color:#25364d; font-variant-numeric:tabular-nums; }}
      table.perf-table th {{ position:sticky; top:0; z-index:3; padding:13px 15px; text-align:center; background:#f5f8fc; color:#53647b; border-bottom:1px solid #dce5f0; font-size:.69rem; font-weight:850; letter-spacing:.065em; text-transform:uppercase; white-space:nowrap; }}
      table.perf-table th:first-child, table.perf-table td:first-child {{ text-align:left; }}
      table.perf-table th:first-child {{ background:#eef3f9; color:#334155; }}
      table.perf-table th:nth-child(2) {{ background:#eff6ff; color:#1e40af; }}
      table.perf-table th:nth-child(3) {{ background:#fff7df; color:#946200; }}
      table.perf-table th:nth-child(4) {{ background:#fff0f0; color:#b42318; }}
      table.perf-table th:nth-child(5) {{ background:#ecfdf3; color:#167044; }}
      table.perf-table th:nth-child(6) {{ background:#f1f5f9; color:#475569; }}
      table.perf-table td {{ padding:11px 14px; text-align:center; border-bottom:1px solid #edf1f6; background:#fff; }}
      table.perf-table td:first-child {{ color:#20324a; font-weight:720; white-space:nowrap; }}
      table.perf-table tbody tr.perf-agent-row:hover td {{ background:#f7fafc; }}
      .perf-num {{ font-weight:680; }}
      .perf-num small {{ display:block; margin-top:2px; color:#64748b; font-size:.68rem; font-weight:650; }}
      .perf-outcome-pending {{ background:#fff8e7; }}
      .perf-outcome-cancelled {{ background:#fff1f1; }}
      .perf-outcome-live {{ background:#effaf3; }}
      .perf-outcome-awaiting {{ background:#f3f6f9; }}
      .perf-agent-toggle,.perf-month-toggle {{ width:23px;height:23px;margin-right:7px;border:1px solid #d5deea;border-radius:7px;background:#fff;color:#34465e;font-size:14px;font-weight:850;line-height:19px;cursor:pointer;vertical-align:middle; }}
      .perf-agent-toggle:hover,.perf-month-toggle:hover {{ border-color:#83c8c0;background:#effdfa;color:#087f75; }}
      .perf-detail-toggle {{ margin:0 8px 0 0;padding:4px 8px;border:1px solid #dbe3ed;border-radius:7px;background:#fff;color:#5a6b80;font-size:10px;font-weight:800;cursor:pointer;vertical-align:middle; }}
      .perf-detail-toggle:hover {{ border-color:#8dcfc7;background:#f0fdfa;color:#087f75; }}
      .perf-month-row,.perf-day-row,.perf-breakdown-row {{ display:none; }}
      .perf-month-row.shown,.perf-day-row.shown,.perf-breakdown-row.shown {{ display:table-row; }}
      table.perf-table tr.perf-month-row td {{ background:#f7f9fc; color:#45576f; font-size:.82rem; }}
      table.perf-table tr.perf-month-row td:first-child {{ padding-left:35px; font-weight:740; }}
      table.perf-table tr.perf-day-row td {{ background:#fbfcfe; color:#5d6e83; font-size:.79rem; }}
      table.perf-table tr.perf-day-row td:first-child {{ padding-left:70px; font-weight:620; }}
      .perf-indent {{ display:inline-block;width:8px;height:14px;margin:0 7px 0 2px;border-left:2px solid #d5deea;vertical-align:-2px; }}
      table.perf-table tr.perf-breakdown-row > td {{ padding:12px 15px 16px 35px;text-align:left;white-space:normal;background:#f6f8fb;border-bottom:1px solid #dce5f0; }}
      table.perf-table tr.perf-total td {{ background:#edf2f8;font-weight:850;border-top:2px solid #cbd5e1; }}
      .perf-detail-panel {{ padding:2px 0; }}
      .perf-detail-grid {{ display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;align-items:start; }}
      .perf-outcome-card {{ min-width:0;overflow:hidden;border:1px solid #e1e8f0;border-radius:11px;background:#fff;box-shadow:0 2px 8px rgba(15,23,42,.035); }}
      .perf-outcome-head {{ display:flex;align-items:center;justify-content:space-between;padding:9px 11px;font-size:11px;font-weight:850;border-bottom:1px solid #e9eef4; }}
      .perf-outcome-card.pending .perf-outcome-head {{ background:#fff8e7;color:#946200; }}
      .perf-outcome-card.cancelled .perf-outcome-head {{ background:#fff1f1;color:#b42318; }}
      .perf-outcome-card.live .perf-outcome-head {{ background:#effaf3;color:#167044; }}
      .perf-outcome-card.awaiting .perf-outcome-head {{ background:#f3f6f9;color:#53647b; }}
      .perf-outcome-head strong {{ font-size:13px;font-variant-numeric:tabular-nums; }}
      .perf-outcome-note {{ padding:5px 10px;color:#8491a3;font-size:9px;border-bottom:1px solid #edf1f5; }}
      .perf-category-grid {{ display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;padding:8px; }}
      .perf-category-card {{ min-width:0;border:1px solid #e8edf3;border-radius:8px;background:#fff;overflow:hidden; }}
      .perf-category-head {{ display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 9px 5px; }}
      .perf-category-name {{ min-width:0;display:flex;flex-direction:column;color:#2e4057;font-size:10px;font-weight:850;line-height:1.3;overflow-wrap:anywhere; }}
      .perf-category-hint {{ margin-top:1px;color:#94a3b8;font-size:9px;font-weight:600; }}
      .perf-category-count {{ display:flex;align-items:baseline;gap:6px;white-space:nowrap;color:#334155;font-size:10px;font-variant-numeric:tabular-nums; }}
      .perf-category-count strong {{ font-size:12px;font-weight:850; }}
      .perf-category-count small {{ color:#64748b;font-size:9px;font-weight:750; }}
      .perf-category-source {{ display:inline-flex;margin:0 9px 6px;padding:2px 6px;border-radius:999px;font-size:9px;font-weight:800; }}
      .perf-category-source.crm {{ background:#eaf2ff;color:#2454a6; }}
      .perf-category-source.legacy {{ background:#f1f5f9;color:#475569; }}
      .perf-category-source.other {{ background:#f3f4f6;color:#4b5563; }}
      .perf-status-list {{ border-top:1px solid #edf1f5; }}
      .perf-status-row {{ display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:9px;padding:5px 9px;border-top:1px solid #f2f4f7;color:#526176;font-size:10px;line-height:1.35; }}
      .perf-status-row:first-child {{ border-top:0; }}
      .perf-status-name {{ min-width:0;overflow-wrap:anywhere; }}
      .perf-status-value {{ display:flex;gap:8px;align-items:baseline;white-space:nowrap;font-variant-numeric:tabular-nums; }}
      .perf-status-value strong {{ color:#26364b;font-size:10px;font-weight:850; }}
      .perf-status-value small {{ min-width:42px;text-align:right;color:#64748b;font-size:9px;font-weight:750; }}
      .perf-empty,.perf-detail-empty {{ padding:12px;color:#64748b;font-size:12px; }}
      @media (max-width:720px) {{ table.perf-table th,table.perf-table td {{ padding:8px 9px; }} .perf-detail-toggle {{ padding:4px 6px;margin-right:4px; }} .perf-detail-grid {{ grid-template-columns:minmax(0,1fr); }} }}
    </style>
    <div class="perf-table-wrap">
      <table id="{escape(table_id)}" class="perf-table">
        <thead><tr><th>{escape(entity_column)}</th><th>Applications</th><th>Pending</th><th>Cancelled</th><th>Live</th><th>Awaiting downstream</th></tr></thead>
        <tbody>
    """

    for agent_index, label in enumerate(labels):
        entity_key = normalize_person_key(label)
        agent_group = visible[visible["_EntityKey"] == entity_key].copy()
        agent_id = f"{table_id}-agent-{agent_index}"
        agent_detail_id = f"{agent_id}-detail"
        html += (
            f'<tr class="perf-agent-row">'
            f'<td><button type="button" class="perf-agent-toggle" aria-expanded="false" '
            f'onclick="togglePerfAgent(\'{agent_id}\', this)" title="Show monthly breakdown">+</button>'
            f'<button type="button" class="perf-detail-toggle" aria-expanded="false" '
            f'onclick="togglePerfDetail(\'{agent_detail_id}\', this)" title="Show category and status details">Details</button>'
            f'{escape(label)}</td>{render_cells(agent_group, agent_gradient_scales)}</tr>'
        )
        html += make_details_row(agent_detail_id, agent_group, parent_agent=agent_id)

        if agent_group.empty:
            continue
        month_keys = [int(v) for v in agent_group["_PerfMonthKey"].drop_duplicates().tolist()]
        month_keys = sorted(month_keys, reverse=True)
        for month_index, month_key in enumerate(month_keys):
            month_group = agent_group[agent_group["_PerfMonthKey"] == month_key].copy()
            month_label = (
                str(month_group["_PerfMonthLabel"].iloc[0])
                if not month_group.empty else "Unknown date"
            )
            month_id = f"{agent_id}-month-{month_key if month_key else 'unknown'}-{month_index}"
            month_detail_id = f"{month_id}-detail"
            html += (
                f'<tr class="perf-month-row" data-parent-agent="{agent_id}" data-group="{month_id}">'
                f'<td><button type="button" class="perf-month-toggle" aria-expanded="false" '
                f'onclick="togglePerfMonth(\'{month_id}\', this)" title="Show daily breakdown">+</button>'
                f'<button type="button" class="perf-detail-toggle" aria-expanded="false" '
                f'onclick="togglePerfDetail(\'{month_detail_id}\', this)" title="Show category and status details">Details</button>'
                f'{escape(month_label)}</td>{render_cells(month_group, month_gradient_scales)}</tr>'
            )
            html += make_details_row(
                month_detail_id, month_group, parent_agent=agent_id, parent_month=month_id
            )

            day_keys = [
                str(v) for v in month_group["_PerfDayKey"].dropna().astype(str).unique().tolist()
                if str(v).strip()
            ]
            for day_index, day_key in enumerate(sorted(day_keys, reverse=True)):
                day_group = month_group[month_group["_PerfDayKey"].astype(str) == day_key].copy()
                day_label = str(day_group["_PerfDayLabel"].iloc[0]) if not day_group.empty else day_key
                day_id = f"{month_id}-day-{day_key}-{day_index}"
                day_detail_id = f"{day_id}-detail"
                html += (
                    f'<tr class="perf-day-row" data-parent-month="{month_id}" data-parent-agent="{agent_id}">'
                    f'<td><span class="perf-indent"></span>'
                    f'<button type="button" class="perf-detail-toggle" aria-expanded="false" '
                    f'onclick="togglePerfDetail(\'{day_detail_id}\', this)" title="Show category and status details">Details</button>'
                    f'{escape(day_label)}</td>{render_cells(day_group, day_gradient_scales)}</tr>'
                )
                html += make_details_row(
                    day_detail_id, day_group, parent_agent=agent_id, parent_month=month_id
                )

    visible_total = visible
    total_detail_id = f"{table_id}-total-detail"
    html += (
        f'<tr class="perf-total"><td>'
        f'<button type="button" class="perf-detail-toggle" aria-expanded="false" '
        f'onclick="togglePerfDetail(\'{total_detail_id}\', this)" title="Show category and status details">Details</button>'
        f'Total</td>{render_cells(visible_total, apply_gradient=False)}</tr>'
    )
    html += make_details_row(total_detail_id, visible_total)
    html += "</tbody></table></div>"
    html += f"""
    <script>
    (function() {{
      const table = document.getElementById("{table_id}");
      if (!table) return;

      window.togglePerfDetail = function(detailId, button) {{
        const row = document.getElementById(detailId);
        if (!row || !table.contains(row)) return;
        const expand = button.getAttribute('aria-expanded') !== 'true';
        row.classList.toggle('shown', expand);
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? 'Hide' : 'Details';
      }};

      window.togglePerfMonth = function(monthId, button) {{
        const rows = Array.from(table.querySelectorAll('tr.perf-day-row[data-parent-month="' + monthId + '"]'));
        const expand = button.getAttribute('aria-expanded') !== 'true';
        rows.forEach(row => row.classList.toggle('shown', expand));
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? '−' : '+';
        if (!expand) {{
          const monthRow = Array.from(table.querySelectorAll('tr.perf-month-row')).find(
            row => row.getAttribute('data-group') === monthId
          );
          const monthDetailButton = monthRow ? monthRow.querySelector('.perf-detail-toggle') : null;
          if (monthDetailButton) {{ monthDetailButton.setAttribute('aria-expanded', 'false'); monthDetailButton.textContent = 'Details'; }}
          const descendants = Array.from(table.querySelectorAll('[data-parent-month="' + monthId + '"]'));
          descendants.forEach(row => {{
            if (row.classList.contains('perf-breakdown-row')) row.classList.remove('shown');
            const detailButton = row.querySelector('.perf-detail-toggle');
            if (detailButton) {{ detailButton.setAttribute('aria-expanded', 'false'); detailButton.textContent = 'Details'; }}
          }});
        }}
      }};

      window.togglePerfAgent = function(agentId, button) {{
        const rows = Array.from(table.querySelectorAll('tr.perf-month-row[data-parent-agent="' + agentId + '"]'));
        const expand = button.getAttribute('aria-expanded') !== 'true';
        rows.forEach(row => row.classList.toggle('shown', expand));
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? '−' : '+';
        if (!expand) {{
          const agentRow = button.closest('tr.perf-agent-row');
          const agentDetailButton = agentRow ? agentRow.querySelector('.perf-detail-toggle') : null;
          if (agentDetailButton) {{ agentDetailButton.setAttribute('aria-expanded', 'false'); agentDetailButton.textContent = 'Details'; }}
          const descendants = Array.from(table.querySelectorAll('[data-parent-agent="' + agentId + '"]'));
          descendants.forEach(row => {{
            row.classList.remove('shown');
            const monthButton = row.querySelector('.perf-month-toggle');
            if (monthButton) {{ monthButton.setAttribute('aria-expanded', 'false'); monthButton.textContent = '+'; }}
            const detailButton = row.querySelector('.perf-detail-toggle');
            if (detailButton) {{ detailButton.setAttribute('aria-expanded', 'false'); detailButton.textContent = 'Details'; }}
          }});
        }}
      }};
    }})();
    </script>
    """
    # Fixed inner viewport allows long multi-level expansions to scroll without
    # making the Streamlit page or iframe grow uncontrollably.
    height = 760 if len(labels) > 8 else min(760, max(330, 145 + len(labels) * 50))
    return html, height

def render_compact_monthly_table_html(
    monthly_summary_df: pd.DataFrame,
    daily_rows_by_period: dict,
    classified: pd.DataFrame,
    table_id: str,
    legacy_monthly_concise_counts: dict | None = None,
    legacy_daily_concise_counts: dict | None = None,
    agent_rows_by_period: dict | None = None,
    colour_mode: str = "Based on value",
) -> tuple[str, int]:
    """Build the concise table with nested daily, agent, and status drill-downs.

    Month +/- buttons reveal daily rows; the Agents button reveals agent-level
    performance for that month. Month, day and agent rows each expose a Details
    control that renders the category/status hierarchy. Category percentages are
    shares of the outcome; exact-status percentages are shares of their category.
    Outcome cells use a column-specific heatmap based on counts or application share.
    """
    legacy_monthly_concise_counts = legacy_monthly_concise_counts or {}
    legacy_daily_concise_counts = legacy_daily_concise_counts or {}
    agent_rows_by_period = agent_rows_by_period or {}
    colour_mode = "Based on %" if str(colour_mode).strip().lower() in {"based on %", "based on percentage", "percentage", "%"} else "Based on value"
    outcome_names = ["Pending", "Cancelled", "Live", "Awaiting downstream"]
    colour_targets = {
        "Pending": (245, 158, 11),          # amber
        "Cancelled": (239, 68, 68),         # red
        "Live": (34, 197, 94),              # green
        "Awaiting downstream": (100, 116, 139),  # slate
    }

    def group_for_month(period_key: int) -> pd.DataFrame:
        if classified.empty:
            return classified
        return classified[classified["_MonthKey"] == int(period_key)]

    def group_for_day(day_key: int) -> pd.DataFrame:
        if classified.empty:
            return classified
        return classified[classified["_DayKey"] == str(int(day_key))]

    def _outcome_metrics(group: pd.DataFrame, legacy_counts_override: dict | None = None) -> dict:
        values = get_sunburst_outcome_counts(group, legacy_counts_override)
        application_count = int(values.get("Applications", 0) or 0)
        metrics = {"Applications": application_count}
        for outcome_name in outcome_names:
            count = int(values.get(outcome_name, 0) or 0)
            metrics[outcome_name] = count
            metrics[f"{outcome_name} %"] = (count / application_count * 100) if application_count else 0.0
        return metrics

    def _build_gradient_scales(metric_rows: list[dict]) -> dict:
        """Keep each outcome column on its own scale for easy comparison."""
        scales = {}
        for outcome_name in outcome_names:
            metric_key = outcome_name if colour_mode == "Based on value" else f"{outcome_name} %"
            scales[outcome_name] = max(
                (float(row.get(metric_key, 0) or 0) for row in metric_rows),
                default=0.0,
            )
        return scales

    def _gradient_colour(outcome_name: str, metric_value: float, maximum: float) -> str:
        if metric_value <= 0 or maximum <= 0:
            return ""
        ratio = max(0.0, min(1.0, float(metric_value) / float(maximum)))
        # Preserve pale colours at low values and make the highest value clearly darker.
        blend = 0.12 + (0.72 * ratio)
        target = colour_targets[outcome_name]
        rgb = tuple(round(255 * (1 - blend) + channel * blend) for channel in target)
        return "#" + "".join(f"{channel:02x}" for channel in rgb)

    def render_cells(
        group: pd.DataFrame,
        legacy_counts_override: dict | None = None,
        gradient_scales: dict | None = None,
        apply_gradient: bool = True,
    ) -> str:
        metrics = _outcome_metrics(group, legacy_counts_override)
        result = [
            f'<td class="compact-number applications-number" data-sort="{metrics["Applications"]}">{metrics["Applications"]:,}</td>'
        ]
        for outcome_name in outcome_names:
            value = int(metrics[outcome_name])
            share = float(metrics[f"{outcome_name} %"])
            display_value = f"{value:,} ({share:.1f}%)" if value else "-"
            style = ""
            if apply_gradient and gradient_scales is not None:
                measure = float(value) if colour_mode == "Based on value" else share
                colour = _gradient_colour(outcome_name, measure, float(gradient_scales.get(outcome_name, 0) or 0))
                if colour:
                    style = f' style="background-color:{colour};color:#172033;"'
            result.append(
                f'<td class="compact-number outcome-heat-cell" data-sort="{value}" data-value="{value}" data-percent="{share:.4f}"{style}>{display_value}</td>'
            )
        return "".join(result)

    def render_breakdown_panel(
        group: pd.DataFrame,
        legacy_counts_override: dict | None = None,
    ) -> str:
        """Render a compact hierarchy with transparent percentage denominators.

        Category percentages are shares of their outcome. Exact-status
        percentages are shares of their category. This avoids repeating the
        outcome/category text on every status line and makes the proportions
        interpretable at a glance.
        """
        values = get_sunburst_outcome_counts(group, legacy_counts_override)
        outcomes_ordered = ["Pending", "Cancelled", "Live", "Awaiting downstream"]
        outcome_classes = {
            "Pending": "pending",
            "Cancelled": "cancelled",
            "Live": "live",
            "Awaiting downstream": "awaiting",
        }
        bucket_order = {
            "Inbound": 0,
            "Quality": 1,
            "Welcome": 2,
            "Provisioning": 3,
            "Confirmation": 4,
            "Onboarding": 5,
        }
        source_labels = {
            "crm": "CRM",
            "excel / legacy": "Legacy Excel",
            "excel/legacy": "Legacy Excel",
            "legacy": "Legacy Excel",
            "excel": "Legacy Excel",
        }

        # The legacy component counts are sourced from the same Full KPI row
        # builder. Do not also include the legacy application-level labels for
        # Pending / Cancelled / Live, or those values would be duplicated.
        detail_classified = group.copy() if group is not None else pd.DataFrame()
        if legacy_counts_override is not None and not detail_classified.empty:
            source_values = (
                detail_classified.get("Source", pd.Series("Unknown", index=detail_classified.index))
                .fillna("Unknown").astype(str).str.strip().str.lower()
            )
            legacy_mask = source_values.isin({"excel / legacy", "excel/legacy", "legacy", "excel"})
            outcome_values = detail_classified.get(
                "Outcome", pd.Series("Pending", index=detail_classified.index)
            ).fillna("Pending").astype(str).str.strip()
            detail_classified = detail_classified.loc[
                ~legacy_mask | outcome_values.eq("Awaiting downstream")
            ].copy()

        crm_groups = {}
        required = {"Outcome", "Bucket", "Source", "Stage", "Status"}
        if not detail_classified.empty and required.issubset(detail_classified.columns):
            grouped = (
                detail_classified.groupby(
                    ["Outcome", "Bucket", "Source", "Stage", "Status"],
                    dropna=False,
                )
                .size().rename("Count").reset_index()
            )
            for item in grouped.itertuples(index=False):
                outcome = str(item.Outcome).strip()
                if outcome not in outcomes_ordered:
                    outcome = "Pending"
                bucket = str(item.Bucket).strip() or "Other"
                source_raw = str(item.Source).strip() or "Unknown"
                source_key = source_raw.lower()
                source_label = source_labels.get(source_key, source_raw)
                stage = str(item.Stage).strip()
                status = str(item.Status).strip() or "(blank)"
                # Stage names are already implied by the first four bucket
                # labels. Keep the field detail only where several source
                # columns share a single visual bucket.
                category_label = bucket
                category_hint = stage if bucket in {"Confirmation", "Onboarding"} else ""
                key = (outcome, bucket, source_label, category_hint)
                category = crm_groups.setdefault(
                    key, {"count": 0, "statuses": {}}
                )
                count = int(item.Count)
                category["count"] += count
                category["statuses"][status] = category["statuses"].get(status, 0) + count

        legacy_components = [
            ("Pending", "Welcome Pending", "Welcome Pending Statuses"),
            ("Pending", "Committed Rem.", "Committed Rem. Statuses"),
            ("Cancelled", "Welcome Cancelled", "Welcome Cancelled Statuses"),
            ("Cancelled", "Live Cancelled", "Live Cancelled Statuses"),
            ("Live", "Live", "Live Statuses"),
        ]
        legacy_categories = {name: [] for name in outcomes_ordered}
        if legacy_counts_override is not None:
            for outcome, category_label, raw_key in legacy_components:
                category_count = int(legacy_counts_override.get(category_label, 0) or 0)
                if category_count <= 0:
                    continue
                statuses = {}
                for raw_status, raw_count in legacy_counts_override.get(raw_key, []) or []:
                    status_label = str(raw_status).strip() or "(blank)"
                    statuses[status_label] = statuses.get(status_label, 0) + int(raw_count)
                legacy_categories[outcome].append({
                    "label": category_label,
                    "hint": "",
                    "source": "Legacy Excel",
                    "count": category_count,
                    "statuses": statuses,
                    "order": len(legacy_categories[outcome]),
                })

        sections = []
        for outcome_name in outcomes_ordered:
            outcome_count = int(values.get(outcome_name, 0) or 0)
            if outcome_count <= 0:
                continue

            categories = list(legacy_categories[outcome_name])
            for (category_outcome, bucket, source_label, category_hint), data in crm_groups.items():
                if category_outcome != outcome_name or int(data["count"]) <= 0:
                    continue
                categories.append({
                    "label": bucket,
                    "hint": category_hint,
                    "source": source_label,
                    "count": int(data["count"]),
                    "statuses": data["statuses"],
                    "order": bucket_order.get(bucket, 99),
                })
            categories.sort(key=lambda item: (item["order"], -item["count"], item["label"], item["source"]))

            category_html = []
            for category in categories:
                category_count = int(category["count"])
                category_share = (category_count / outcome_count * 100.0) if outcome_count else 0.0
                source_class = "legacy" if category["source"] == "Legacy Excel" else "crm"
                hint_html = (
                    f'<span class="breakdown-category-hint">{escape(category["hint"])}</span>'
                    if category["hint"] else ""
                )
                status_rows = []
                statuses = sorted(
                    category["statuses"].items(),
                    key=lambda pair: (-int(pair[1]), str(pair[0]).casefold()),
                )
                for status_label, status_count_raw in statuses:
                    status_count = int(status_count_raw)
                    status_share = (status_count / category_count * 100.0) if category_count else 0.0
                    status_rows.append(
                        '<div class="breakdown-status-row">'
                        f'<span class="breakdown-status-name">{escape(str(status_label))}</span>'
                        f'<span class="breakdown-status-metric"><strong>{status_count:,}</strong>'
                        f'<small>{status_share:.1f}%</small></span>'
                        '</div>'
                    )
                if not status_rows:
                    status_rows.append(
                        '<div class="breakdown-status-empty">Status detail unavailable</div>'
                    )

                category_html.append(
                    '<div class="breakdown-category-card">'
                    '<div class="breakdown-category-top">'
                    '<div class="breakdown-category-label">'
                    f'<span>{escape(category["label"])}</span>{hint_html}'
                    '</div>'
                    f'<div class="breakdown-category-total"><strong>{category_count:,}</strong>'
                    f'<small>{category_share:.1f}%</small></div>'
                    '</div>'
                    f'<div class="breakdown-category-meta"><span class="breakdown-source-chip {source_class}">{escape(category["source"])}</span>'
                    '<span class="breakdown-percent-label">status share of category</span></div>'
                    f'<div class="breakdown-status-list">{"".join(status_rows)}</div>'
                    '</div>'
                )

            sections.append(
                f'<section class="breakdown-outcome {outcome_classes[outcome_name]}">'
                '<div class="breakdown-outcome-heading">'
                f'<span>{escape(outcome_name)}</span><strong>{outcome_count:,}</strong>'
                '</div>'
                '<div class="breakdown-outcome-subtitle">Category percentages are of this outcome</div>'
                f'<div class="breakdown-category-list">{"".join(category_html)}</div>'
                '</section>'
            )

        if not sections:
            return '<div class="breakdown-empty-panel">No category or status details available.</div>'
        return (
            '<div class="breakdown-panel">'
            '<div class="breakdown-panel-legend">'
            '<span><strong>Category %</strong> = share of outcome</span>'
            '<span><strong>Status %</strong> = share of category</span>'
            '</div>'
            f'<div class="breakdown-grid">{"".join(sections)}</div>'
            '</div>'
        )

    html = f"""
    <style>
      html, body {{ margin:0; padding:0; height:100%; overflow:hidden; }}
      .compact-monthly-wrap {{ width:100%; height:100%; max-height:100%; box-sizing:border-box; border:1px solid #dbe5f0; border-radius:14px; overflow-x:auto; overflow-y:auto; overscroll-behavior:contain; scrollbar-color:#cbd5e1 #f8fafc; scrollbar-width:thin; box-shadow:0 8px 24px rgba(15,23,42,.05); background:#fff; }}
      table.compact-monthly-table {{ width:100%; border-collapse:collapse; font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif; font-size:.9rem; color:#1e293b; font-variant-numeric:tabular-nums; }}
      table.compact-monthly-table th {{ padding:13px 16px; text-align:center; font-size:.75rem; font-weight:850; letter-spacing:.045em; text-transform:uppercase; border-bottom:1px solid #dce5f0; white-space:nowrap; position:sticky;top:0;z-index:2; }}
      table.compact-monthly-table th:first-child, table.compact-monthly-table td:first-child {{ text-align:left; }}
      table.compact-monthly-table th:first-child {{ background:#f1f5f9;color:#334155; }}
      table.compact-monthly-table th:nth-child(2) {{ background:#eff6ff;color:#1e40af; }}
      table.compact-monthly-table th:nth-child(3) {{ background:#fff7d6;color:#8a6500; }}
      table.compact-monthly-table th:nth-child(4) {{ background:#fee2e2;color:#b91c1c; }}
      table.compact-monthly-table th:nth-child(5) {{ background:#dcfce7;color:#166534; }}
      table.compact-monthly-table th:nth-child(6) {{ background:#e2e8f0;color:#334155; }}
      table.compact-monthly-table td {{ padding:11px 16px;text-align:center;border-bottom:1px solid #edf1f7; }}
      table.compact-monthly-table td:first-child {{ font-weight:700;color:#172942;white-space:nowrap; }}
      table.compact-monthly-table tbody tr.month-row:hover td:not(.outcome-heat-cell), table.compact-monthly-table tbody tr.daily-row:hover td:not(.outcome-heat-cell) {{ background:#f8fafc; }}
      table.compact-monthly-table td.outcome-heat-cell {{ transition:filter .12s ease, box-shadow .12s ease; font-weight:650; }}
      table.compact-monthly-table tbody tr.month-row:hover td.outcome-heat-cell, table.compact-monthly-table tbody tr.daily-row:hover td.outcome-heat-cell {{ filter:saturate(1.08) brightness(.98); }}
      table.compact-monthly-table tr.daily-row {{ display:none;background:#f8fafc; }}
      table.compact-monthly-table tr.daily-row.shown {{ display:table-row; }}
      table.compact-monthly-table tr.daily-row td:first-child {{ padding-left:18px;font-size:.84rem;font-weight:600;color:#526176; }}
      table.compact-monthly-table tr.breakdown-row {{ display:none;background:#f8fafc; }}
      table.compact-monthly-table tr.breakdown-row.shown {{ display:table-row; }}
      table.compact-monthly-table tr.breakdown-row > td {{ padding:10px 16px 16px 48px;text-align:left;white-space:normal;background:#f8fafc;border-bottom:1px solid #dce5f0; }}
      table.compact-monthly-table tr.compact-total td {{ font-weight:850;background:#f1f5f9;border-top:2px solid #cbd5e1; }}
      .compact-month-toggle {{ width:24px;height:24px;margin-right:8px;border:1px solid #cbd5e1;border-radius:7px;background:#fff;color:#334155;font-size:15px;font-weight:800;line-height:20px;cursor:pointer;vertical-align:middle; }}
      .compact-month-toggle:hover {{ background:#eff6ff;border-color:#93c5fd; }}
      .compact-agent-toggle {{ margin:0 7px 0 0;padding:4px 8px;border:1px solid #b9d9d4;border-radius:7px;background:#f0fdfa;color:#087f75;font-size:10px;font-weight:850;cursor:pointer;vertical-align:middle; }}
      .compact-agent-toggle:hover {{ background:#dff7f2;border-color:#72beb4;color:#075e56; }}
      table.compact-monthly-table tr.agent-row {{ display:none;background:#f1f8f7; }}
      table.compact-monthly-table tr.agent-row.shown {{ display:table-row; }}
      table.compact-monthly-table tr.agent-row td:first-child {{ padding-left:48px;font-size:.83rem;font-weight:750;color:#285b56; }}
      .compact-agent-indent {{ display:inline-block;width:8px;height:14px;margin:0 8px 0 0;border-left:2px solid #9cc9c2;vertical-align:-2px; }}
      table.compact-monthly-table tr.agent-breakdown-row > td {{ padding-left:68px;background:#f7fbfa; }}
      .compact-detail-toggle {{ margin:0 9px 0 0;padding:4px 9px;border:1px solid #d5deea;border-radius:7px;background:#fff;color:#475569;font-size:11px;font-weight:750;cursor:pointer;vertical-align:middle; }}
      .compact-detail-toggle:hover {{ background:#eef6ff;border-color:#93c5fd;color:#1d4ed8; }}
      .compact-day-indent {{ display:inline-block;width:7px;height:14px;margin:0 8px 0 6px;border-left:2px solid #cbd5e1;vertical-align:-2px; }}
      .breakdown-panel {{ display:flex;flex-direction:column;gap:9px;min-width:0; }}
      .breakdown-panel-legend {{ display:flex;flex-wrap:wrap;gap:6px 16px;padding:0 2px;color:#64748b;font-size:10px;line-height:1.4; }}
      .breakdown-panel-legend strong {{ color:#334155;font-weight:800; }}
      .breakdown-grid {{ display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:11px;align-items:start; }}
      .breakdown-outcome {{ min-width:0;overflow:hidden;border:1px solid #e2e8f0;border-radius:11px;background:#fff;box-shadow:0 2px 7px rgba(15,23,42,.035); }}
      .breakdown-outcome-heading {{ display:flex;align-items:center;justify-content:space-between;padding:9px 12px;font-size:12px;font-weight:850;letter-spacing:.015em;border-bottom:1px solid #e8edf3; }}
      .breakdown-outcome-heading strong {{ font-size:14px;font-variant-numeric:tabular-nums; }}
      .breakdown-outcome.pending .breakdown-outcome-heading {{ background:#fff7d6;color:#8a6500; }}
      .breakdown-outcome.cancelled .breakdown-outcome-heading {{ background:#fee2e2;color:#b91c1c; }}
      .breakdown-outcome.live .breakdown-outcome-heading {{ background:#dcfce7;color:#166534; }}
      .breakdown-outcome.awaiting .breakdown-outcome-heading {{ background:#e2e8f0;color:#334155; }}
      .breakdown-outcome-subtitle {{ padding:5px 11px 0;color:#94a3b8;font-size:9px; }}
      .breakdown-category-list {{ display:flex;flex-direction:column;gap:7px;padding:8px; }}
      .breakdown-category-card {{ min-width:0;border:1px solid #edf1f5;border-radius:8px;background:#fbfcfe;overflow:hidden; }}
      .breakdown-category-top {{ display:flex;justify-content:space-between;align-items:center;gap:9px;padding:7px 9px 4px; }}
      .breakdown-category-label {{ display:flex;flex-direction:column;min-width:0;color:#26364b;font-size:11px;font-weight:800;line-height:1.35;overflow-wrap:anywhere; }}
      .breakdown-category-hint {{ margin-top:1px;color:#94a3b8;font-size:9px;font-weight:550; }}
      .breakdown-category-total {{ display:flex;align-items:baseline;gap:6px;white-space:nowrap;color:#334155;font-size:11px;font-variant-numeric:tabular-nums; }}
      .breakdown-category-total strong {{ font-size:12px;font-weight:850; }}
      .breakdown-category-total small {{ color:#64748b;font-size:10px;font-weight:700; }}
      .breakdown-category-meta {{ display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 9px 5px; }}
      .breakdown-source-chip {{ display:inline-flex;align-items:center;padding:2px 6px;border-radius:999px;font-size:9px;font-weight:800;letter-spacing:.015em; }}
      .breakdown-source-chip.crm {{ background:#e8f1ff;color:#2454a6; }}
      .breakdown-source-chip.legacy {{ background:#f1f5f9;color:#475569; }}
      .breakdown-percent-label {{ color:#a0aab8;font-size:9px; }}
      .breakdown-status-list {{ border-top:1px solid #edf1f5;background:#fff; }}
      .breakdown-status-row {{ display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:10px;padding:5px 9px;border-top:1px solid #f1f4f7;color:#475569;font-size:10px;line-height:1.35; }}
      .breakdown-status-row:first-child {{ border-top:0; }}
      .breakdown-status-name {{ min-width:0;overflow-wrap:anywhere; }}
      .breakdown-status-metric {{ display:flex;gap:7px;align-items:baseline;white-space:nowrap;font-variant-numeric:tabular-nums; }}
      .breakdown-status-metric strong {{ color:#26364b;font-size:10px;font-weight:850; }}
      .breakdown-status-metric small {{ min-width:42px;text-align:right;color:#64748b;font-size:9px;font-weight:700; }}
      .breakdown-status-empty {{ padding:6px 9px;color:#94a3b8;font-size:10px;font-style:italic; }}
      .breakdown-empty-panel {{ padding:8px;color:#64748b;font-size:11px;font-style:italic; }}
      @media (max-width:700px) {{ .compact-detail-toggle {{ padding:4px 6px;margin-right:5px; }} table.compact-monthly-table td {{ padding:9px 10px; }} table.compact-monthly-table tr.breakdown-row > td {{ padding-left:14px; }} }}
    </style>
    <div class="compact-monthly-wrap">
      <table id="{escape(table_id)}" class="compact-monthly-table">
        <thead><tr><th>Month / Day</th><th>Applications</th><th>Pending</th><th>Cancelled</th><th>Live</th><th>Awaiting downstream</th></tr></thead>
        <tbody>
    """

    total_legacy_counts = {
        key: sum(int(month_counts.get(key, 0) or 0) for month_counts in legacy_monthly_concise_counts.values())
        for key in (
            "Pending", "Cancelled", "Live",
            "Welcome Pending", "Committed Rem.",
            "Welcome Cancelled", "Live Cancelled",
        )
    }
    for raw_key in (
        "Welcome Pending Statuses", "Committed Rem. Statuses",
        "Welcome Cancelled Statuses", "Live Cancelled Statuses", "Live Statuses",
    ):
        combined = {}
        for month_counts in legacy_monthly_concise_counts.values():
            for status, count in month_counts.get(raw_key, []):
                combined[status] = combined.get(status, 0) + int(count)
        total_legacy_counts[raw_key] = list(combined.items())

    # Heatmap scales are calculated separately for month rows and daily rows.
    # This prevents the much larger monthly totals from washing out daily shading.
    monthly_metric_rows = []
    for _, metric_row in monthly_summary_df.iterrows():
        if str(metric_row.get("MONTH", "")).strip().lower() == "total":
            continue
        metric_period_key = int(metric_row.get("PERIOD_KEY", 0) or 0)
        monthly_metric_rows.append(
            _outcome_metrics(
                group_for_month(metric_period_key),
                legacy_monthly_concise_counts.get(metric_period_key, {}),
            )
        )
    monthly_gradient_scales = _build_gradient_scales(monthly_metric_rows)

    daily_metric_rows = []
    for metric_period_key, metric_daily_rows in daily_rows_by_period.items():
        for metric_daily_row in metric_daily_rows:
            metric_day_key = int(metric_daily_row.get("PERIOD_KEY", 0) or 0)
            daily_metric_rows.append(
                _outcome_metrics(
                    group_for_day(metric_day_key),
                    legacy_daily_concise_counts.get(metric_day_key, {}),
                )
            )
    daily_gradient_scales = _build_gradient_scales(daily_metric_rows)

    for _, row in monthly_summary_df.iterrows():
        label = str(row.get("MONTH", ""))
        if label.strip().lower() == "total":
            total_breakdown_id = "compact-breakdown-total"
            html += (
                f'<tr class="compact-total"><td>'
                f'<button type="button" class="compact-detail-toggle" aria-expanded="false" '
                f'onclick="toggleCompactBreakdown(\'{total_breakdown_id}\', this)" '
                f'title="Show category and status breakdown">Details</button>Total</td>'
                f'{render_cells(classified, total_legacy_counts, apply_gradient=False)}</tr>'
            )
            html += (
                f'<tr id="{total_breakdown_id}" class="breakdown-row">'
                f'<td colspan="6">{render_breakdown_panel(classified, total_legacy_counts)}</td></tr>'
            )
            continue

        period_key = int(row.get("PERIOD_KEY", 0) or 0)
        group_id = f"compact-month-{period_key}"
        month_group = group_for_month(period_key)
        month_legacy_counts = legacy_monthly_concise_counts.get(period_key, {})
        month_breakdown_id = f"compact-breakdown-month-{period_key}"
        html += (
            f'<tr class="month-row" data-group="{group_id}">'
            f'<td><button type="button" class="compact-month-toggle" aria-expanded="false" '
            f'onclick="toggleCompactMonth(\'{group_id}\', this)" title="Show daily rows">+</button>'
            f'<button type="button" class="compact-agent-toggle" aria-expanded="false" '
            f'onclick="toggleCompactAgents(\'{group_id}\', this)" title="Show agent performance for this month">Agents</button>'
            f'<button type="button" class="compact-detail-toggle" aria-expanded="false" '
            f'onclick="toggleCompactBreakdown(\'{month_breakdown_id}\', this)" '
            f'title="Show category and status breakdown">Details</button>{escape(label)}</td>'
            f'{render_cells(month_group, month_legacy_counts, monthly_gradient_scales)}</tr>'
        )
        html += (
            f'<tr id="{month_breakdown_id}" class="breakdown-row" data-parent="{group_id}">'
            f'<td colspan="6">{render_breakdown_panel(month_group, month_legacy_counts)}</td></tr>'
        )

        # Agent-level performance for the selected month. Each agent row uses
        # the same outcome calculation, legacy Full KPI overrides, gradients,
        # and category/status detail renderer as the monthly rows.
        month_agent_rows = agent_rows_by_period.get(period_key, [])
        month_agent_metric_rows = [
            _outcome_metrics(item.get("group", pd.DataFrame()), item.get("legacy_counts"))
            for item in month_agent_rows
        ]
        agent_gradient_scales = _build_gradient_scales(month_agent_metric_rows)
        for agent_index, agent_item in enumerate(month_agent_rows):
            agent_label = str(agent_item.get("label", "Unassigned") or "Unassigned")
            agent_group = agent_item.get("group", pd.DataFrame())
            agent_legacy_counts = agent_item.get("legacy_counts")
            agent_id = f"compact-agent-{period_key}-{agent_index}"
            agent_breakdown_id = f"compact-breakdown-{agent_id}"
            html += (
                f'<tr id="{agent_id}" class="agent-row" data-parent="{group_id}">'
                f'<td><span class="compact-agent-indent"></span>'
                f'<button type="button" class="compact-detail-toggle" aria-expanded="false" '
                f'onclick="toggleCompactBreakdown(\'{agent_breakdown_id}\', this)" '
                f'title="Show agent category and status breakdown">Details</button>'
                f'{escape(agent_label)}</td>'
                f'{render_cells(agent_group, agent_legacy_counts, agent_gradient_scales)}</tr>'
            )
            html += (
                f'<tr id="{agent_breakdown_id}" class="breakdown-row agent-breakdown-row" '
                f'data-parent="{group_id}" data-agent-parent="{agent_id}"><td colspan="6">'
                f'{render_breakdown_panel(agent_group, agent_legacy_counts)}</td></tr>'
            )

        for daily_row in daily_rows_by_period.get(period_key, []):
            day_key = int(daily_row.get("PERIOD_KEY", 0) or 0)
            day_group = group_for_day(day_key)
            day_label = escape(str(daily_row.get("MONTH", "")))
            day_legacy_counts = legacy_daily_concise_counts.get(day_key, {})
            day_breakdown_id = f"compact-breakdown-day-{day_key}"
            html += (
                f'<tr class="daily-row" data-parent="{group_id}">'
                f'<td><span class="compact-day-indent"></span>'
                f'<button type="button" class="compact-detail-toggle" aria-expanded="false" '
                f'onclick="toggleCompactBreakdown(\'{day_breakdown_id}\', this)" '
                f'title="Show category and status breakdown">Details</button>{day_label}</td>'
                f'{render_cells(day_group, day_legacy_counts, daily_gradient_scales)}</tr>'
            )
            html += (
                f'<tr id="{day_breakdown_id}" class="breakdown-row daily-breakdown-row" '
                f'data-parent="{group_id}"><td colspan="6">'
                f'{render_breakdown_panel(day_group, day_legacy_counts)}</td></tr>'
            )

    html += "</tbody></table></div>"
    html += f"""
    <script>
    (function() {{
      const table = document.getElementById("{table_id}");
      if (!table) return;

      window.toggleCompactMonth = function(groupId, button) {{
        const rows = Array.from(table.querySelectorAll('tr.daily-row[data-parent="' + groupId + '"]'));
        const expand = button.getAttribute('aria-expanded') !== 'true';
        rows.forEach(row => row.classList.toggle('shown', expand));
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? '−' : '+';
        button.title = expand ? 'Hide daily rows' : 'Show daily rows';
        if (!expand) {{
          const detailRows = Array.from(table.querySelectorAll('tr.daily-breakdown-row[data-parent="' + groupId + '"]'));
          detailRows.forEach(row => row.classList.remove('shown'));
          rows.forEach(row => {{
            const detailButton = row.querySelector('.compact-detail-toggle');
            if (detailButton) {{
              detailButton.setAttribute('aria-expanded', 'false');
              detailButton.textContent = 'Details';
              detailButton.title = 'Show category and status breakdown';
            }}
          }});
        }}
      }};

      window.toggleCompactAgents = function(groupId, button) {{
        const rows = Array.from(table.querySelectorAll('tr.agent-row[data-parent="' + groupId + '"]'));
        const expand = button.getAttribute('aria-expanded') !== 'true';
        rows.forEach(row => row.classList.toggle('shown', expand));
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? 'Hide agents' : 'Agents';
        button.title = expand ? 'Hide agent performance' : 'Show agent performance for this month';
        if (!expand) {{
          const detailRows = Array.from(table.querySelectorAll('tr.agent-breakdown-row[data-parent="' + groupId + '"]'));
          detailRows.forEach(row => row.classList.remove('shown'));
          rows.forEach(row => {{
            const detailButton = row.querySelector('.compact-detail-toggle');
            if (detailButton) {{
              detailButton.setAttribute('aria-expanded', 'false');
              detailButton.textContent = 'Details';
              detailButton.title = 'Show agent category and status breakdown';
            }}
          }});
        }}
      }};

      window.toggleCompactBreakdown = function(detailId, button) {{
        const row = document.getElementById(detailId);
        if (!row || !table.contains(row)) return;
        const expand = button.getAttribute('aria-expanded') !== 'true';
        row.classList.toggle('shown', expand);
        button.setAttribute('aria-expanded', expand ? 'true' : 'false');
        button.textContent = expand ? 'Hide' : 'Details';
        button.title = expand ? 'Hide category and status breakdown' : 'Show category and status breakdown';
      }};
    }})();
    </script>
    """

    visible_months = int((monthly_summary_df.get("MONTH", pd.Series(dtype=object)).astype(str).str.lower() != "total").sum())
    # The iframe is sized for the collapsed month view; expanded daily/status
    # sections are handled by the inner scroll viewport.
    height = min(720, max(230, 108 + visible_months * 48))
    return html, height


# Build the outcome data once so the chart and its detailed table reconcile
# exactly to the same filtered application population as the KPI cards.
outcome_df, outcome_bucket_table, outcome_summary = build_application_outcome_hierarchy(master_df)
outcome_total = len(outcome_df)

render_section_heading("OVERVIEW", "Executive KPI Cards", "A compact view of application activity and funnel performance.")
kpi_columns = st.columns([1.55, 0.78, 1.0, 1.05, 1.12], gap="small")
with kpi_columns[0]:
    st.markdown(
        render_kpi_compartment(
            "Applications & Quality", "01 · APPLICATION FUNNEL", "01", "quality", "grid-2",
            [
                ("Applications", total_applications, "100% of base", "#2563eb", "#eff6ff"),
                ("QA Approved", q_approved, f"{get_pct(q_approved, total_applications)} of apps", "#15803d", "#f0fdf4"),
                ("QA Rework · Legacy", q_rework, "Legacy only · CRM Rework is Pending", "#a16207", "#fefce8"),
                ("QA Cancelled", q_cancelled, f"{get_pct(q_cancelled, total_applications)} of apps", "#b91c1c", "#fef2f2"),
                ("QA Pending", q_pending, f"{get_pct(q_pending, total_applications)} of apps · includes CRM Rework", "#c2410c", "#fff7ed"),
            ],
        ),
        unsafe_allow_html=True,
    )
with kpi_columns[1]:
    st.markdown(
        render_kpi_compartment(
            "Inbound Cancelled", "STANDALONE", "!", "inbound", "grid-1",
            [("Inbound Cancelled", inbound_cancelled, f"{get_pct(inbound_cancelled, total_applications)} of apps · CRM", "#9a3412", "#fff7ed")],
        ),
        unsafe_allow_html=True,
    )
with kpi_columns[2]:
    st.markdown(
        render_kpi_compartment(
            "Welcome", "02 · WELCOME CALL", "02", "welcome", "grid-2",
            [
                ("Welcome Done", wc_done, f"{get_pct(wc_done, total_applications)} of apps", "#15803d", "#f0fdf4"),
                ("WC Cancelled", wc_cancelled, f"{get_pct(wc_cancelled, total_applications)} of apps", "#b91c1c", "#fef2f2"),
                ("WC Pending", wc_pending, f"{get_pct(wc_pending, total_applications)} of apps", "#a16207", "#fefce8"),
            ],
        ),
        unsafe_allow_html=True,
    )
with kpi_columns[3]:
    st.markdown(
        render_kpi_compartment(
            "Provisioning", "03 · PROVISIONING", "03", "provisioning", "grid-2",
            [
                ("Completed", provisioning_completed, "CRM · Committed / Provisioned", "#15803d", "#f0fdf4"),
                ("Pending", provisioning_pending, "CRM · Pending / Delayed / Rework", "#a16207", "#fefce8"),
                ("Cancelled", provisioning_cancelled, "CRM · Cancelled orders", "#b91c1c", "#fef2f2"),
            ],
        ),
        unsafe_allow_html=True,
    )
with kpi_columns[4]:
    st.markdown(
        render_kpi_compartment(
            "Committed / Live", "04 · DOWNSTREAM PIPELINE", "04", "live", "grid-2",
            [
                ("Live", portal_live, f"{get_pct(portal_live, portal_total)} of portal", "#0f766e", "#f0fdfa"),
                ("Committed", portal_committed, f"{get_pct(portal_committed, portal_total)} of portal", "#a16207", "#fefce8"),
                ("Live Cancelled", portal_cancelled, f"{get_pct(portal_cancelled, portal_total)} of portal", "#b91c1c", "#fef2f2"),
            ],
        ),
        unsafe_allow_html=True,
    )

st.markdown("<div class='sparta-layout-divider'></div>", unsafe_allow_html=True)

render_section_heading(
    "TRENDS & DRILL-DOWN",
    "Monthly KPI Breakdown",
    "Expand any month to inspect daily performance, or switch to the Sunburst for the full status hierarchy."
)

current_year = datetime.now().year
years = list(range(2022, current_year + 1))
monthly_table_view = st.radio(
    "Monthly breakdown view",
    options=["Concise outcome view", "Sunburst view"],
    index=0,
    horizontal=True,
    key="monthly_kpi_table_view",
)
concise_colour_mode = "Based on value"
if monthly_table_view == "Concise outcome view":
    concise_colour_mode = st.radio(
        "Shade outcome cells",
        options=["Based on value", "Based on %"],
        index=0,
        horizontal=True,
        key="monthly_concise_colour_mode",
        help="Within each outcome column, darker shades indicate higher counts or higher percentages. Monthly rows and daily rows use separate scales.",
    )
    st.caption("Lighter = lower · darker = higher. Each outcome column has its own gradient.")

if monthly_table_view != "Sunburst view":
    monthly_filter_year_col, monthly_filter_agent_col = st.columns([0.82, 1.45], gap="small")
    with monthly_filter_year_col:
        selected_year = st.selectbox(
            "Select year",
            options=years,
            index=len(years) - 1,
            key="monthly_kpi_selected_year",
        )

    # --- Agent dropdown for monthly table (default = All Agents)
    agent_list = []
    if "Advisor" in master_raw_df.columns:
        agent_list = sorted(master_raw_df["Advisor"].dropna().astype(str).unique(), key=lambda s: s.lower())
    agent_options = ["All Agents"] + agent_list
    with monthly_filter_agent_col:
        selected_agent = st.selectbox(
            "Select Agent",
            options=agent_options,
            index=0,
            key="monthly_kpi_selected_agent",
        )
else:
    # Sunburst uses the main dashboard's active date/agent filters, not the
    # monthly-table-only filters. Keep safe defaults for the hidden table build.
    selected_year = int(st.session_state.get("monthly_kpi_selected_year", current_year))
    selected_agent = str(st.session_state.get("monthly_kpi_selected_agent", "All Agents") or "All Agents")

# This placeholder keeps the Monthly KPI table in this top dashboard slot,
# even though its data preparation follows the shared monthly KPI logic below.
monthly_kpi_table_placeholder = st.empty()

if monthly_table_view == "Sunburst view":
    st.markdown(
        """<div style="padding:.2rem .15rem .35rem;">
        <div style="color:#0f9f91;font-size:.62rem;font-weight:850;letter-spacing:.14em;text-transform:uppercase;">APPLICATION OUTCOMES</div>
        <div style="color:#14233b;font-size:1.05rem;font-weight:850;line-height:1.2;margin-top:.12rem;">Live · Pending · Cancelled · Awaiting downstream</div>
        <div style="color:#718096;font-size:.70rem;line-height:1.35;margin-top:.2rem;">All levels are shown together: All Applications → application outcomes → stage buckets → exact original CRM status values. Labels sit directly on the sectors; hover over any segment for its exact value, count and source field. Dispatch / Letter fields appear under Confirmation, with their original field names retained.</div>
        </div>""",
        unsafe_allow_html=True,
    )

    compact_outcome_html = []
    for name, color in [("Live", "#D9F2E3"), ("Pending", "#FFF2C2"), ("Cancelled", "#F8D7DA"), ("Awaiting downstream", "#E2E8F0")]:
        value = int(outcome_summary.get(name, 0))
        share = value / outcome_total * 100 if outcome_total else 0.0
        compact_outcome_html.append(
            f'<span style="display:inline-flex;align-items:center;gap:.22rem;margin:0 .55rem .25rem 0;'
            f'font-size:.72rem;color:#40516a;"><span style="width:8px;height:8px;border-radius:50%;background:{color};display:inline-block;"></span>'
            f'<b style="color:#172942;">{name} {value:,}</b> <span style="color:#8491a3;">({share:.1f}%)</span></span>'
        )
    st.markdown("<div style='margin:.1rem 0 .2rem;'>" + "".join(compact_outcome_html) + "</div>", unsafe_allow_html=True)

    if outcome_total == 0:
        st.info("No applications are available for the selected reporting period.")
    elif go is None:
        st.warning("Plotly is not installed. Use the exact values table below to inspect every source status.")
    else:
        # Four fixed hierarchy levels: All Applications -> Outcome -> Stage Bucket ->
        # exact original status. Every level is rendered together in this static view.
        # A single soft colour is used for each outcome across all three
        # sunburst rings (outcome, stage bucket and exact CRM status).
        # The neutral centre remains separate so the hierarchy is easy to read.
        outcome_colors = {
            "Live": "#D9F2E3",       # Light green
            "Pending": "#FFF2C2",    # Light yellow
            "Cancelled": "#F8D7DA",  # Light red
            "Awaiting downstream": "#E2E8F0",  # Neutral: Welcome Done, no later outcome
        }
        bucket_colors = {
            "Inbound": "#c2410c",
            "Quality": "#2563eb",
            "Welcome": "#7c3aed",
            "Provisioning": "#0891b2",
            "Confirmation": "#4f46e5",
            "Onboarding": "#0f766e",
        }
        bucket_light_colors = {
            "Inbound": "#fed7aa",
            "Quality": "#bfdbfe",
            "Welcome": "#ddd6fe",
            "Provisioning": "#a5f3fc",
            "Confirmation": "#c7d2fe",
            "Onboarding": "#99f6e4",
        }
        ordered_outcomes = ["Live", "Pending", "Cancelled", "Awaiting downstream"]
        ordered_buckets = ["Inbound", "Quality", "Welcome", "Provisioning", "Confirmation", "Onboarding"]

        # Merge identical original status text within the same Outcome + Bucket
        # for a clear chart leaf. The detailed table below keeps the individual
        # Source and Source field values separately reconcilable.
        chart_status_table = (
            outcome_bucket_table.groupby(["Outcome", "Bucket", "Status"], dropna=False)
            .agg(
                Applications=("Applications", "sum"),
                Source_Details=(
                    "Source",
                    lambda values: "; ".join(sorted(set(str(v) for v in values if str(v).strip()))),
                ),
                Source_Fields=(
                    "Stage",
                    lambda values: "; ".join(sorted(set(str(v) for v in values if str(v).strip()))),
                ),
            )
            .reset_index()
        )

        # Font sizes are assigned per sector so short labels can be prominent,
        # while long CRM status names use a slightly smaller size. Counts are
        # rendered on a second line inside every sector.
        def _sunburst_font_size(label, value, kind):
            if kind == "root":
                return 20
            if kind == "outcome":
                return 19
            if kind == "bucket":
                return 16

            label_length = len(str(label))
            if int(value) >= 30:
                base_size = 18
            elif int(value) >= 15:
                base_size = 17
            elif int(value) >= 8:
                base_size = 16
            elif int(value) >= 4:
                base_size = 15
            else:
                base_size = 14

            if label_length > 38:
                length_penalty = 4
            elif label_length > 30:
                length_penalty = 3
            elif label_length > 22:
                length_penalty = 2
            elif label_length > 14:
                length_penalty = 1
            else:
                length_penalty = 0
            return max(11, base_size - length_penalty)

        node_ids = ["all-applications"]
        node_labels = ["All Applications"]
        node_parents = [""]
        node_values = [int(outcome_total)]
        node_colors = ["#eaf0f6"]
        node_font_sizes = [_sunburst_font_size("All Applications", outcome_total, "root")]
        node_customdata = [["All Applications", "100.0%", "100.0%", "100.0%", "All Applications", "All Applications", ""]]
        node_lookup = {
            "all-applications": {
                "id": "all-applications", "label": "All Applications", "parent": "",
                "value": int(outcome_total), "kind": "root", "outcome": "All Applications",
                "bucket": "All Applications",
            }
        }
        node_children = {"all-applications": []}
        outcome_counts = {name: int(outcome_summary.get(name, 0)) for name in ordered_outcomes}
        bucket_counts = (
            outcome_bucket_table.groupby(["Outcome", "Bucket"])["Applications"].sum().to_dict()
            if not outcome_bucket_table.empty else {}
        )

        def _add_hierarchy_node(node_id, label, parent_id, value, color, custom, kind, outcome, bucket, source_details=""):
            node_ids.append(node_id)
            node_labels.append(str(label))
            node_parents.append(parent_id)
            node_values.append(int(value))
            node_colors.append(color)
            node_font_sizes.append(_sunburst_font_size(label, value, kind))
            node_customdata.append(custom)
            node_lookup[node_id] = {
                "id": node_id, "label": str(label), "parent": parent_id,
                "value": int(value), "kind": kind, "outcome": outcome,
                "bucket": bucket, "source_details": source_details,
            }
            node_children.setdefault(parent_id, []).append(node_id)
            node_children.setdefault(node_id, [])

        for outcome_name in ordered_outcomes:
            outcome_id = f"outcome::{outcome_name}"
            outcome_count = outcome_counts[outcome_name]
            outcome_share = outcome_count / outcome_total * 100 if outcome_total else 0.0
            _add_hierarchy_node(
                outcome_id, outcome_name, "all-applications", outcome_count,
                outcome_colors[outcome_name],
                [outcome_name, f"{outcome_share:.1f}%", "100.0%", "100.0%", outcome_name, "All Applications", ""],
                "outcome", outcome_name, "All Applications",
            )

            for bucket_name in ordered_buckets:
                bucket_count = int(bucket_counts.get((outcome_name, bucket_name), 0))
                if bucket_count <= 0:
                    continue
                bucket_id = f"bucket::{outcome_name}::{bucket_name}"
                bucket_share_all = bucket_count / outcome_total * 100 if outcome_total else 0.0
                bucket_share_outcome = bucket_count / outcome_count * 100 if outcome_count else 0.0
                _add_hierarchy_node(
                    bucket_id, bucket_name, outcome_id, bucket_count,
                    outcome_colors[outcome_name],
                    [bucket_name, f"{bucket_share_all:.1f}%", f"{bucket_share_outcome:.1f}%", "100.0%", outcome_name, bucket_name, ""],
                    "bucket", outcome_name, bucket_name,
                )

                leaves = chart_status_table[
                    (chart_status_table["Outcome"] == outcome_name)
                    & (chart_status_table["Bucket"] == bucket_name)
                ].sort_values(["Applications", "Status"], ascending=[False, True])
                for leaf_index, leaf in leaves.reset_index(drop=True).iterrows():
                    status = str(leaf["Status"])
                    count = int(leaf["Applications"])
                    leaf_id = f"leaf::{outcome_name}::{bucket_name}::{leaf_index}"
                    share_all = count / outcome_total * 100 if outcome_total else 0.0
                    share_outcome = count / outcome_count * 100 if outcome_count else 0.0
                    share_bucket = count / bucket_count * 100 if bucket_count else 0.0
                    source_details = "; ".join(
                        part for part in [str(leaf["Source_Details"]), str(leaf["Source_Fields"])] if part
                    )
                    _add_hierarchy_node(
                        leaf_id, status, bucket_id, count, outcome_colors[outcome_name],
                        [status, f"{share_all:.1f}%", f"{share_outcome:.1f}%", f"{share_bucket:.1f}%", outcome_name, bucket_name, source_details],
                        "status", outcome_name, bucket_name, source_details,
                    )

        if sum(node_values[i] for i, parent_id in enumerate(node_parents) if parent_id == "all-applications") != outcome_total:
            raise ValueError("Sunburst outcome ring does not reconcile to total applications.")
        for outcome_name in ordered_outcomes:
            outcome_id = f"outcome::{outcome_name}"
            children_total = sum(node_lookup[nid]["value"] for nid in node_children.get(outcome_id, []))
            if children_total != outcome_counts[outcome_name]:
                raise ValueError(f"Sunburst {outcome_name} bucket ring does not reconcile.")
        for node_id, meta in list(node_lookup.items()):
            if meta["kind"] == "bucket":
                leaves_total = sum(node_lookup[nid]["value"] for nid in node_children.get(node_id, []))
                if leaves_total != meta["value"]:
                    raise ValueError(f"Sunburst {meta['bucket']} status ring does not reconcile.")

        # Rebuild the final colour array directly from the outcome lookup.
        # This is deliberately done after the hierarchy is complete so every
        # outcome, bucket and status sector receives the exact same solid fill.
        # Only the centre/root uses a neutral colour.
        root_colour = "#eaf0f6"
        node_colors = [
            root_colour if node_id == "all-applications"
            else outcome_colors[node_lookup[node_id]["outcome"]]
            for node_id in node_ids
        ]
        for node_id, colour in zip(node_ids, node_colors):
            if node_id != "all-applications":
                expected_colour = outcome_colors[node_lookup[node_id]["outcome"]]
                if colour != expected_colour:
                    raise ValueError(f"Sunburst colour mismatch for {node_id}: {colour} != {expected_colour}")

        # Render every hierarchy level at once. No chart selection events,
        # session-state navigation, external callouts, or chart-triggered reruns.
        # The full sunburst domain is used so the rings can occupy the maximum
        # available chart area. Small labels are reduced rather than moved outside.
        display_labels = list(node_labels)
        chart_width = 1200
        chart_height = 980

        fig = go.Figure(
            go.Sunburst(
                ids=node_ids,
                labels=display_labels,
                parents=node_parents,
                values=node_values,
                branchvalues="total",
                sort=False,
                rotation=0,
                level="",
                maxdepth=4,
                # Use virtually the whole plot area for the circular hierarchy.
                domain=dict(x=[0.01, 0.99], y=[0.01, 0.99]),
                # Solid opaque fills prevent any apparent depth-based tinting.
                # A thicker white divider creates crisp, consistent boundaries between
                # every sector and ring while preserving the pastel fills.
                marker=dict(
                    colors=node_colors,
                    line=dict(color="#ffffff", width=2.5),
                ),
                customdata=node_customdata,
                textinfo="label",
                texttemplate="<b>%{label}</b><br>%{value:,.0f}",
                insidetextorientation="auto",
                textfont=dict(size=node_font_sizes, color="#14233b", family="Inter, Segoe UI, Arial, sans-serif"),
                insidetextfont=dict(size=node_font_sizes, color="#14233b", family="Inter, Segoe UI, Arial, sans-serif"),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Applications: %{value:,.0f}<br>"
                    "% of all applications: %{customdata[1]}<br>"
                    "% within %{customdata[4]}: %{customdata[2]}<br>"
                    "% within %{customdata[5]}: %{customdata[3]}<br>"
                    "Source / original field: %{customdata[6]}<extra></extra>"
                ),
                hoverlabel=dict(
                    bgcolor="#ffffff", bordercolor="#d7e1ec",
                    font=dict(size=15, color="#172942", family="Inter, Segoe UI, Arial, sans-serif"),
                    namelength=-1,
                ),
            )
        )
        fig.update_layout(
            width=chart_width,
            height=chart_height,
            margin=dict(t=4, l=4, r=4, b=4),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=14, color="#172942"),
            uniformtext=dict(minsize=11, mode="show"),
        )
        with st.container(border=True):
            st.plotly_chart(
                fig,
                use_container_width=True,
                config={"displayModeBar": False, "scrollZoom": False, "responsive": True},
            )
            st.caption(
                "All four levels are visible by default. Each sector displays its category name and "
                "application count directly inside the ring, with larger fonts for shorter labels and "
                "smaller fonts for longer CRM status names. Outcome colours remain consistent through "
                "every outer ring. Hover over any sector for exact percentages and source details; the "
                "complete value list remains below."
            )


    # Complete source-value reconciliation stays available without occupying the
    # main dashboard: every distinct original status retains its Source and Stage.
    with st.expander("View all original source values and counts", expanded=False):
        display_outcome_table = outcome_bucket_table.rename(
            columns={"Bucket": "Stage bucket", "Stage": "Original source field", "Status": "Original status value"}
        )
        st.dataframe(
            display_outcome_table,
            hide_index=True,
            use_container_width=True,
            column_config={
                "Outcome": st.column_config.TextColumn("Outcome", width="small"),
                "Source": st.column_config.TextColumn("Source", width="small"),
                "Stage bucket": st.column_config.TextColumn("Stage bucket", width="small"),
                "Original source field": st.column_config.TextColumn("Original source field", width="medium"),
                "Original status value": st.column_config.TextColumn("Original status value", width="large"),
                "Applications": st.column_config.NumberColumn("Applications", format="%d"),
                "% of Total": st.column_config.TextColumn("% of Total", width="small"),
            },
        )

# ==========================================================
# MONTHLY KPI DATA BUILD
# Monthly KPI data is prepared here and rendered into the full-width panel above.
# ==========================================================
# Build monthly application and portal frames for the selected year
monthly_app_df = master_raw_df.dropna(subset=["Period_Sort"]).copy()
monthly_app_df = monthly_app_df[monthly_app_df["Period_Sort"].dt.year == int(selected_year)]

monthly_portal_df = sparta2_df.dropna(subset=["Period_Sort"]).copy()
monthly_portal_df = monthly_portal_df[monthly_portal_df["Period_Sort"].dt.year == int(selected_year)]

# If an agent is selected, filter monthly_app_df by Agent and derive portal rows for that agent from master_raw_df (merged)
if selected_agent != "All Agents":
    agent_norm = selected_agent.strip().lower()

    if "Advisor" in monthly_app_df.columns:
        monthly_app_df = monthly_app_df[
            monthly_app_df["Advisor"].fillna("").astype(str).str.strip().str.lower() == agent_norm
        ].copy()
    else:
        monthly_app_df = monthly_app_df.iloc[0:0].copy()

    portal_from_master = master_raw_df.copy()
    if "Advisor" in portal_from_master.columns:
        portal_from_master = portal_from_master[
            portal_from_master["Advisor"].fillna("").astype(str).str.strip().str.lower() == agent_norm
        ].copy()
        portal_from_master = portal_from_master.dropna(subset=["Period_Sort"])
        portal_from_master = portal_from_master[portal_from_master["Period_Sort"].dt.year == int(selected_year)].copy()
        monthly_portal_df = portal_from_master
    else:
        monthly_portal_df = monthly_portal_df.iloc[0:0].copy()

# Periods represented by either applications or portal data
all_periods = sorted(
    list(set(monthly_app_df["Period_Sort"]).union(set(monthly_portal_df["Period_Sort"]))),
    reverse=True,
)

if not all_periods:
    if monthly_table_view != "Sunburst view":
        with monthly_kpi_table_placeholder.container():
            st.info(f"No {selected_year} monthly data available for the KPI summary table.")
else:
    def build_kpi_row(display_label, m_app, m_portal, period_key, is_daily=False):
        """Build one monthly/daily KPI row using the same KPI definitions as the original table."""
        m_total_apps = len(m_app)

        if is_daily:
            if "Sale Date Clean" in m_app.columns and not m_app["Sale Date Clean"].dropna().empty:
                spd_day = m_app["Sale Date Clean"].dropna().iloc[0]
            else:
                spd_day = pd.to_datetime(display_label, errors="coerce", dayfirst=True)

            m_spd, m_spd_denominator = get_daily_spd(
                attendance_df,
                spd_day,
                m_total_apps,
                selected_agent=selected_agent,
            )
        else:
            try:
                period_for_spd = pd.Period(str(period_key)[:6], freq="M")
            except Exception:
                period_for_spd = None

            m_spd, m_spd_denominator = get_team_month_spd(
                attendance_df,
                period_for_spd,
                m_total_apps,
                selected_agent=selected_agent,
            )

        m_qa_approved = count_status(m_app, "Quality Status Clean", "Approved")
        m_qa_rework = count_status(m_app, "Quality Status Clean", "Rework")
        m_qa_cancelled = count_status(m_app, "Quality Status Clean", "Cancelled")
        m_qa_pending = count_status(m_app, "Quality Status Clean", "Pending")
        m_inbound_cancelled = int(
            m_app.get("Inbound Cancelled", pd.Series(False, index=m_app.index))
            .fillna(False).astype(bool).sum()
        )

        m_wc_done = count_status(m_app, "Welcome Status Clean", "Done")
        m_wc_cancelled = count_status(m_app, "Welcome Status Clean", "Cancelled")
        m_wc_pending = count_status(m_app, "Welcome Status Clean", "Pending")
        m_prov_completed = count_status(m_app, "Provisioning Status Clean", "Completed")
        m_prov_pending = count_status(m_app, "Provisioning Status Clean", "Pending")
        m_prov_cancelled = count_status(m_app, "Provisioning Status Clean", "Cancelled")

        # QA pass-rate denominator is source-specific: CRM excludes Pending
        # (including Rework) and Inbound Cancelled; legacy excludes Pending only.
        # Welcome/Live conversion rates exclude pending stages and inbound cancels.
        qa_rate_denominator = count_qa_pass_rate_denominator(m_app)
        conversion_rate_denominator = count_non_pending_applications(
            m_app, ["Quality Status Clean", "Welcome Status Clean"]
        )

        m_p_live = count_status(m_portal, "Portal Status Clean", "Live")

        # CRM Committed Rem. uses the central downstream classifier, including
        # Provisioning Committed and Onboarding Pending/Missed Appointment.
        # Legacy/Excel rows retain their original Sparta2 Portal Status semantics.
        source_series = m_portal.get(
            "Source",
            pd.Series(index=m_portal.index, dtype=object),
        ).fillna("").astype(str).str.strip()
        legacy_portal = m_portal[source_series != "CRM"].copy()
        crm_portal = m_portal[source_series == "CRM"].copy()

        m_p_committed_legacy = count_status(
            legacy_portal, "Portal Status Clean", "Committed"
        )

        crm_portal_status_norm = (
            crm_portal.get(
                "Portal Status Clean",
                pd.Series(index=crm_portal.index, dtype=object),
            ).fillna("").astype(str).str.strip().str.lower()
        )
        # Use the central CRM downstream classifier. This retains Connectivity:
        # Committed in Committed Rem. as well as Provisioning Completed, keeps
        # Missed Appointment in the Onboarding Pending / Committed Rem. bucket,
        # and excludes cancellations already handled by Provisioning.
        crm_committed_rem_mask = crm_portal_status_norm.eq("committed")
        crm_committed_cancelled_mask = crm_portal_status_norm.eq("committed cancelled")
        m_p_committed_crm = int(crm_committed_rem_mask.sum())
        m_p_committed_cancelled = int(crm_committed_cancelled_mask.sum())

        m_p_committed = m_p_committed_legacy + m_p_committed_crm
        # Existing Live Cancelled remains based on the dashboard portal taxonomy.
        m_p_cancelled = count_status(m_portal, "Portal Status Clean", "Cancelled")

        qa_approved_raw = format_raw_breakdown(m_app, "Quality Status", "Quality Status Clean", "Approved")
        qa_rework_raw = format_raw_breakdown(m_app, "Quality Status", "Quality Status Clean", "Rework")
        qa_cancelled_raw = format_raw_breakdown(m_app, "Quality Status", "Quality Status Clean", "Cancelled")
        qa_pending_raw = format_raw_breakdown(m_app, "Quality Status", "Quality Status Clean", "Pending")
        inbound_cancelled_raw = format_raw_breakdown(
            m_app, "Inbound Status", "Inbound Status Clean", "Inbound Cancelled"
        )

        welcome_done_raw = format_raw_breakdown(m_app, "Welcome Status", "Welcome Status Clean", "Done")
        welcome_cancelled_raw = format_raw_breakdown(m_app, "Welcome Status", "Welcome Status Clean", "Cancelled")
        welcome_pending_raw = format_raw_breakdown(m_app, "Welcome Status", "Welcome Status Clean", "Pending")

        provisioning_completed_raw = format_raw_breakdown(
            m_app, "Provisioning Status", "Provisioning Status Clean", "Completed"
        )
        provisioning_pending_raw = format_raw_breakdown(
            m_app, "Provisioning Status", "Provisioning Status Clean", "Pending"
        )
        provisioning_cancelled_raw = format_raw_breakdown(
            m_app, "Provisioning Status", "Provisioning Status Clean", "Cancelled"
        )

        legacy_committed_raw = format_raw_breakdown(
            legacy_portal, "Portal Status", "Portal Status Clean", "Committed"
        )
        crm_committed_raw = ""
        crm_committed_cancelled_raw = ""

        if "Confirmation Status" in crm_portal.columns:
            crm_conf_display = (
                crm_portal["Confirmation Status"]
                .fillna("").astype(str).str.strip().replace("", "(blank)")
            )
            committed_counts = crm_conf_display[crm_committed_rem_mask].value_counts()
            if not committed_counts.empty:
                lines = [f"{raw}: {count}" for raw, count in committed_counts.items()]
                crm_committed_raw = (
                    "CRM Confirmation Status Breakdown\n"
                    + "\n".join(lines)
                    + f"\nTotal: {int(committed_counts.sum())}"
                )

            cancelled_counts = crm_conf_display[crm_committed_cancelled_mask].value_counts()
            if not cancelled_counts.empty:
                lines = [f"{raw}: {count}" for raw, count in cancelled_counts.items()]
                crm_committed_cancelled_raw = (
                    "CRM Confirmation Status Breakdown\n"
                    + "\n".join(lines)
                    + f"\nTotal: {int(cancelled_counts.sum())}"
                )

        raw_parts = [x for x in [legacy_committed_raw, crm_committed_raw] if x]
        committed_raw = "\n\n".join(raw_parts)

        live_raw = format_raw_breakdown(m_portal, "Portal Status", "Portal Status Clean", "Live")
        live_cancelled_raw = format_raw_breakdown(m_portal, "Portal Status", "Portal Status Clean", "Cancelled")

        m_projected = (
            m_p_live
            + (m_p_committed * committed_frac)
            + (m_wc_pending * welcome_pending_frac)
            + (m_qa_pending * quality_pending_frac)
        )

        projected_tooltip = (
            f"Formula: Live + ({committed_pct_input}% × Committed) + "
            f"({welcome_pending_pct_input}% × Welcome Pending) + ({quality_pending_pct_input}% × QA Pending)\n"
            f"Components:\nLive: {m_p_live}\nCommitted: {m_p_committed}\n"
            f"Welcome Pending: {m_wc_pending}\nQA Pending: {m_qa_pending}\n"
            f"Projected (rounded): {int(round(m_projected))}"
        )

        return {
            "MONTH": display_label,
            "PERIOD_KEY": period_key,
            "APPLICATIONS": m_total_apps,
            "TOTAL PRESENT": m_spd_denominator,
            "SPD": m_spd,
            "_SPD_DENOMINATOR": m_spd_denominator,
            "QA APPROVED": m_qa_approved,
            "QA APPROVED RAW": qa_approved_raw,
            "QA Pass Rate % Val": (m_qa_approved / qa_rate_denominator * 100) if qa_rate_denominator > 0 else 0.0,
            "QA REWORK (LEGACY)": m_qa_rework,
            "QA REWORK (LEGACY) RAW": qa_rework_raw,
            "QA CANCELLED": m_qa_cancelled,
            "QA CANCELLED RAW": qa_cancelled_raw,
            "QA PENDING": m_qa_pending,
            "QA PENDING RAW": qa_pending_raw,
            "INBOUND CANCELLED": m_inbound_cancelled,
            "INBOUND CANCELLED RAW": inbound_cancelled_raw,
            "WELCOME DONE": m_wc_done,
            "WELCOME DONE RAW": welcome_done_raw,
            "Welcome Done % Val": (m_wc_done / (m_wc_done + m_wc_cancelled) * 100) if (m_wc_done + m_wc_cancelled) > 0 else 0.0,
            "WELCOME CANCELLED": m_wc_cancelled,
            "WELCOME CANCELLED RAW": welcome_cancelled_raw,
            "WELCOME PENDING": m_wc_pending,
            "WELCOME PENDING RAW": welcome_pending_raw,
            "PROVISIONING COMPLETED": m_prov_completed,
            "PROVISIONING COMPLETED RAW": provisioning_completed_raw,
            "PROVISIONING PENDING": m_prov_pending,
            "PROVISIONING PENDING RAW": provisioning_pending_raw,
            "PROVISIONING CANCELLED": m_prov_cancelled,
            "PROVISIONING CANCELLED RAW": provisioning_cancelled_raw,
            "COMMITTED REM.": m_p_committed,
            "COMMITTED RAW": committed_raw,
            "COMMITTED CANCELLED": m_p_committed_cancelled,
            "COMMITTED CANCELLED RAW": crm_committed_cancelled_raw,
            "LIVE": m_p_live,
            "LIVE RAW": live_raw,
            "Live Conversion % Val": (m_p_live / conversion_rate_denominator * 100) if conversion_rate_denominator > 0 else 0.0,
            "LIVE CANCELLED": m_p_cancelled,
            "LIVE CANCELLED RAW": live_cancelled_raw,
            "PROJECTED LIVE": int(round(m_projected)),
            "PROJECTED LIVE RAW": projected_tooltip,
            "Projected Live % Val": (m_projected / m_total_apps * 100) if m_total_apps > 0 else 0.0,
        }

    # ----------------------------------------------------------
    # Build monthly rows AND daily rows for every calendar day.
    # Daily rows are stored separately and rendered hidden by default.
    # ----------------------------------------------------------
    def _legacy_source_rows(frame: pd.DataFrame) -> pd.DataFrame:
        if frame is None or frame.empty or "Source" not in frame.columns:
            return frame.iloc[0:0].copy() if frame is not None else pd.DataFrame()
        source_values = frame["Source"].fillna("").astype(str).str.strip().str.lower()
        return frame.loc[source_values.isin({"excel / legacy", "excel/legacy", "legacy", "excel"})].copy()

    def _concise_components_from_full_kpi_row(kpi_row: dict, app_rows: pd.DataFrame | None = None, portal_rows: pd.DataFrame | None = None) -> dict:
        welcome_pending = int(kpi_row.get("WELCOME PENDING", 0) or 0)
        committed_rem = int(kpi_row.get("COMMITTED REM.", 0) or 0)
        welcome_cancelled = int(kpi_row.get("WELCOME CANCELLED", 0) or 0)
        live_cancelled = int(kpi_row.get("LIVE CANCELLED", 0) or 0)
        live = int(kpi_row.get("LIVE", 0) or 0)

        def raw_items(frame: pd.DataFrame | None, raw_col: str, clean_col: str, target: str):
            if frame is None or frame.empty:
                return []
            return get_raw_breakdown(frame, raw_col, clean_col, target)

        app_rows = app_rows if app_rows is not None else pd.DataFrame()
        portal_rows = portal_rows if portal_rows is not None else pd.DataFrame()
        return {
            "Pending": welcome_pending + committed_rem,
            "Cancelled": welcome_cancelled + live_cancelled,
            "Live": live,
            # Exact Full KPI component values are retained for totals.
            "Welcome Pending": welcome_pending,
            "Committed Rem.": committed_rem,
            "Welcome Cancelled": welcome_cancelled,
            "Live Cancelled": live_cancelled,
            # Tooltip details use the actual source status strings and counts.
            "Welcome Pending Statuses": raw_items(app_rows, "Welcome Status", "Welcome Status Clean", "Pending"),
            "Committed Rem. Statuses": raw_items(portal_rows, "Portal Status", "Portal Status Clean", "Committed"),
            "Welcome Cancelled Statuses": raw_items(app_rows, "Welcome Status", "Welcome Status Clean", "Cancelled"),
            "Live Cancelled Statuses": raw_items(portal_rows, "Portal Status", "Portal Status Clean", "Cancelled"),
            "Live Statuses": raw_items(portal_rows, "Portal Status", "Portal Status Clean", "Live"),
        }

    monthly_rows = []
    daily_rows_by_period = {}
    # Legacy Concise components are copied from the same Full KPI row builder.
    # CRM outcomes remain separate and use the existing Sunburst classification.
    legacy_monthly_concise_counts = {}
    legacy_daily_concise_counts = {}

    for period in all_periods:
        month_start = period.to_timestamp()
        next_month = (period + 1).to_timestamp()
        month_app = monthly_app_df[monthly_app_df["Period_Sort"] == period].copy()
        month_portal = monthly_portal_df[monthly_portal_df["Period_Sort"] == period].copy()

        period_key = int(period.year) * 100 + int(period.month)
        monthly_rows.append(
            build_kpi_row(
                period.strftime("%B %Y"),
                month_app,
                month_portal,
                period_key,
            )
        )

        legacy_month_kpi_row = build_kpi_row(
            period.strftime("%B %Y"),
            _legacy_source_rows(month_app),
            _legacy_source_rows(month_portal),
            period_key,
        )
        legacy_monthly_concise_counts[period_key] = _concise_components_from_full_kpi_row(
            legacy_month_kpi_row,
            _legacy_source_rows(month_app),
            _legacy_source_rows(month_portal),
        )

        # Use the actual sale date as the day key. Include every calendar day in the month,
        # including zero-activity days, so the expanded month always shows a complete calendar.
        day_rows = []
        day = month_start
        while day < next_month:
            day_end = day + pd.Timedelta(days=1)
            day_app = month_app[
                (month_app["Sale Date Clean"] >= day) &
                (month_app["Sale Date Clean"] < day_end)
            ].copy() if "Sale Date Clean" in month_app.columns else month_app.iloc[0:0].copy()

            day_portal = month_portal[
                (month_portal["Sale Date Clean"] >= day) &
                (month_portal["Sale Date Clean"] < day_end)
            ].copy() if "Sale Date Clean" in month_portal.columns else month_portal.iloc[0:0].copy()

            day_key = int(day.strftime("%Y%m%d"))
            day_rows.append(
                build_kpi_row(
                    day.strftime("%d %b %Y"),
                    day_app,
                    day_portal,
                    day_key,
                    is_daily=True,
                )
            )
            legacy_day_kpi_row = build_kpi_row(
                day.strftime("%d %b %Y"),
                _legacy_source_rows(day_app),
                _legacy_source_rows(day_portal),
                day_key,
                is_daily=True,
            )
            legacy_daily_concise_counts[day_key] = _concise_components_from_full_kpi_row(
                legacy_day_kpi_row,
                _legacy_source_rows(day_app),
                _legacy_source_rows(day_portal),
            )
            day += pd.Timedelta(days=1)

        daily_rows_by_period[period_key] = day_rows

    monthly_summary_df = pd.DataFrame(monthly_rows)

    # One classification pass for CRM outcome details and Awaiting downstream.
    # Legacy Pending / Cancelled / Live values are supplied separately from the
    # exact source-only Full KPI rows built below.
    monthly_outcome_classified = classify_application_rows(monthly_app_df)
    def _safe_period_month_key(value):
        try:
            if pd.isna(value):
                return -1
        except (TypeError, ValueError):
            pass
        try:
            return int(value.year) * 100 + int(value.month)
        except Exception:
            parsed = pd.to_datetime(value, errors="coerce")
            return int(parsed.year) * 100 + int(parsed.month) if pd.notna(parsed) else -1

    if not monthly_app_df.empty:
        monthly_outcome_classified["_MonthKey"] = [
            _safe_period_month_key(value) for value in monthly_app_df["Period_Sort"]
        ]
        _monthly_sale_dates = pd.to_datetime(
            monthly_app_df.get("Sale Date Clean", pd.Series(pd.NaT, index=monthly_app_df.index)),
            errors="coerce",
        )
        monthly_outcome_classified["_DayKey"] = _monthly_sale_dates.dt.strftime("%Y%m%d").fillna("").to_numpy()
    else:
        monthly_outcome_classified["_MonthKey"] = pd.Series(dtype=int)
        monthly_outcome_classified["_DayKey"] = pd.Series(dtype=object)

    # Build per-month agent groups for the Monthly KPI "Agents" drill-down.
    # Agent rows use the same monthly source filter (year + selected agent),
    # exact Legacy Full KPI component builder, and CRM exclusive classifier.
    monthly_agent_rows_by_period = {}
    if not monthly_app_df.empty or not monthly_portal_df.empty:
        _agent_app_source = monthly_app_df.reset_index(drop=True).copy()
        _agent_app_source["_AgentLabel"] = (
            _agent_app_source.get("Advisor", pd.Series("", index=_agent_app_source.index))
            .fillna("").astype(str).str.strip().replace("", "Unassigned")
        )
        _agent_app_source["_AgentKey"] = _agent_app_source["_AgentLabel"].apply(normalize_person_key)
        _agent_app_source["_MonthKey"] = [
            _safe_period_month_key(value) for value in _agent_app_source["Period_Sort"]
        ]
        monthly_outcome_classified["_AgentLabel"] = _agent_app_source["_AgentLabel"].to_numpy()
        monthly_outcome_classified["_AgentKey"] = _agent_app_source["_AgentKey"].to_numpy()

        _agent_portal_source = monthly_portal_df.reset_index(drop=True).copy()
        _agent_portal_source["_AgentLabel"] = (
            _agent_portal_source.get("Advisor", pd.Series("", index=_agent_portal_source.index))
            .fillna("").astype(str).str.strip().replace("", "Unassigned")
        )
        _agent_portal_source["_AgentKey"] = _agent_portal_source["_AgentLabel"].apply(normalize_person_key)
        if "Period_Sort" in _agent_portal_source.columns:
            _agent_portal_source["_MonthKey"] = [
                _safe_period_month_key(value) for value in _agent_portal_source["Period_Sort"]
            ]
        else:
            _agent_portal_source["_MonthKey"] = -1

        for _agent_period in all_periods:
            _agent_period_key = int(_agent_period.year) * 100 + int(_agent_period.month)
            _month_app_agents = _agent_app_source[
                _agent_app_source["_MonthKey"] == _agent_period_key
            ]
            _month_portal_agents = _agent_portal_source[
                _agent_portal_source["_MonthKey"] == _agent_period_key
            ]
            _agent_keys = set(_month_app_agents["_AgentKey"].tolist()) | set(_month_portal_agents["_AgentKey"].tolist())
            _agent_items = []
            for _agent_key in _agent_keys:
                _agent_app_rows = _month_app_agents[
                    _month_app_agents["_AgentKey"] == _agent_key
                ].copy()
                _agent_portal_rows = _month_portal_agents[
                    _month_portal_agents["_AgentKey"] == _agent_key
                ].copy()
                if not _agent_app_rows.empty:
                    _agent_label = str(_agent_app_rows["_AgentLabel"].iloc[0])
                elif not _agent_portal_rows.empty:
                    _agent_label = str(_agent_portal_rows["_AgentLabel"].iloc[0])
                else:
                    _agent_label = "Unassigned"

                _agent_classified = monthly_outcome_classified[
                    (monthly_outcome_classified["_MonthKey"] == _agent_period_key)
                    & (monthly_outcome_classified["_AgentKey"] == _agent_key)
                ].copy()

                _legacy_agent_app = _legacy_source_rows(_agent_app_rows)
                _legacy_agent_portal = _legacy_source_rows(_agent_portal_rows)
                _agent_legacy_counts = None
                if not _legacy_agent_app.empty or not _legacy_agent_portal.empty:
                    _agent_legacy_kpi = build_kpi_row(
                        _agent_label,
                        _legacy_agent_app,
                        _legacy_agent_portal,
                        _agent_period_key,
                    )
                    _agent_legacy_counts = _concise_components_from_full_kpi_row(
                        _agent_legacy_kpi,
                        _legacy_agent_app,
                        _legacy_agent_portal,
                    )

                _agent_items.append({
                    "label": _agent_label,
                    "group": _agent_classified,
                    "legacy_counts": _agent_legacy_counts,
                })

            # Highest application volume first, then agent name for stable ordering.
            _agent_items.sort(
                key=lambda item: (
                    -int(get_sunburst_outcome_counts(item["group"], item["legacy_counts"]).get("Applications", 0)),
                    str(item["label"]).casefold(),
                )
            )
            monthly_agent_rows_by_period[_agent_period_key] = _agent_items
    else:
        monthly_outcome_classified["_AgentLabel"] = pd.Series(dtype=object)
        monthly_outcome_classified["_AgentKey"] = pd.Series(dtype=object)

    # The monthly Concise view uses exact legacy-only Full KPI component counts
    # for Excel / Legacy, plus mutually exclusive application outcomes for CRM.
    # Full KPI stage counts may overlap; this is intentional when matching them.

    # ----------------------------------------------------------
    # Totals row — kept exactly on the monthly view and always
    # rendered at the bottom.
    # ----------------------------------------------------------
    if not monthly_summary_df.empty:
        tot_apps = monthly_summary_df["APPLICATIONS"].sum()
        total_qa_rate_denominator = count_qa_pass_rate_denominator(monthly_app_df)
        total_conversion_rate_denominator = count_non_pending_applications(
            monthly_app_df, ["Quality Status Clean", "Welcome Status Clean"]
        )
        totals_row = {
            "MONTH": "Total",
            "PERIOD_KEY": 999999,
            "APPLICATIONS": tot_apps,
            "TOTAL PRESENT": float(monthly_summary_df["_SPD_DENOMINATOR"].sum()),
            "SPD": (
                tot_apps / monthly_summary_df["_SPD_DENOMINATOR"].sum()
                if monthly_summary_df["_SPD_DENOMINATOR"].sum() > 0
                else 0.0
            ),
            "_SPD_DENOMINATOR": monthly_summary_df["_SPD_DENOMINATOR"].sum(),
            "QA APPROVED": monthly_summary_df["QA APPROVED"].sum(),
            "QA APPROVED RAW": format_raw_breakdown(monthly_app_df, "Quality Status", "Quality Status Clean", "Approved"),
            "QA Pass Rate % Val": (monthly_summary_df["QA APPROVED"].sum() / total_qa_rate_denominator * 100) if total_qa_rate_denominator > 0 else 0.0,
            "QA REWORK (LEGACY)": monthly_summary_df["QA REWORK (LEGACY)"].sum(),
            "QA REWORK (LEGACY) RAW": format_raw_breakdown(monthly_app_df, "Quality Status", "Quality Status Clean", "Rework"),
            "QA CANCELLED": monthly_summary_df["QA CANCELLED"].sum(),
            "QA CANCELLED RAW": format_raw_breakdown(monthly_app_df, "Quality Status", "Quality Status Clean", "Cancelled"),
            "QA PENDING": monthly_summary_df["QA PENDING"].sum(),
            "QA PENDING RAW": format_raw_breakdown(monthly_app_df, "Quality Status", "Quality Status Clean", "Pending"),
            "INBOUND CANCELLED": monthly_summary_df["INBOUND CANCELLED"].sum(),
            "INBOUND CANCELLED RAW": format_raw_breakdown(monthly_app_df, "Inbound Status", "Inbound Status Clean", "Inbound Cancelled"),
            "WELCOME DONE": monthly_summary_df["WELCOME DONE"].sum(),
            "WELCOME DONE RAW": format_raw_breakdown(monthly_app_df, "Welcome Status", "Welcome Status Clean", "Done"),
            "Welcome Done % Val": (monthly_summary_df["WELCOME DONE"].sum() / (monthly_summary_df["WELCOME DONE"].sum() + monthly_summary_df["WELCOME CANCELLED"].sum()) * 100) if (monthly_summary_df["WELCOME DONE"].sum() + monthly_summary_df["WELCOME CANCELLED"].sum()) > 0 else 0.0,
            "WELCOME CANCELLED": monthly_summary_df["WELCOME CANCELLED"].sum(),
            "WELCOME CANCELLED RAW": format_raw_breakdown(monthly_app_df, "Welcome Status", "Welcome Status Clean", "Cancelled"),
            "WELCOME PENDING": monthly_summary_df["WELCOME PENDING"].sum(),
            "WELCOME PENDING RAW": format_raw_breakdown(monthly_app_df, "Welcome Status", "Welcome Status Clean", "Pending"),
            "PROVISIONING COMPLETED": monthly_summary_df["PROVISIONING COMPLETED"].sum(),
            "PROVISIONING COMPLETED RAW": format_raw_breakdown(monthly_app_df, "Provisioning Status", "Provisioning Status Clean", "Completed"),
            "PROVISIONING PENDING": monthly_summary_df["PROVISIONING PENDING"].sum(),
            "PROVISIONING PENDING RAW": format_raw_breakdown(monthly_app_df, "Provisioning Status", "Provisioning Status Clean", "Pending"),
            "PROVISIONING CANCELLED": monthly_summary_df["PROVISIONING CANCELLED"].sum(),
            "PROVISIONING CANCELLED RAW": format_raw_breakdown(monthly_app_df, "Provisioning Status", "Provisioning Status Clean", "Cancelled"),
            "COMMITTED REM.": monthly_summary_df["COMMITTED REM."].sum(),
            "COMMITTED RAW": "Aggregate committed breakdown shown in the monthly rows",
            "COMMITTED CANCELLED": monthly_summary_df["COMMITTED CANCELLED"].sum(),
            "COMMITTED CANCELLED RAW": "CRM Confirmation Status = To Be Cancelled (excluded from Live Cancelled)",
            "LIVE": monthly_summary_df["LIVE"].sum(),
            "LIVE RAW": format_raw_breakdown(monthly_portal_df, "Portal Status", "Portal Status Clean", "Live"),
            "Live Conversion % Val": (monthly_summary_df["LIVE"].sum() / total_conversion_rate_denominator * 100) if total_conversion_rate_denominator > 0 else 0.0,
            "LIVE CANCELLED": monthly_summary_df["LIVE CANCELLED"].sum(),
            "LIVE CANCELLED RAW": format_raw_breakdown(monthly_portal_df, "Portal Status", "Portal Status Clean", "Cancelled"),
            "PROJECTED LIVE": int(round(
                monthly_summary_df["LIVE"].sum()
                + monthly_summary_df["COMMITTED REM."].sum() * committed_frac
                + monthly_summary_df["WELCOME PENDING"].sum() * welcome_pending_frac
                + monthly_summary_df["QA PENDING"].sum() * quality_pending_frac
            )),
            "PROJECTED LIVE RAW": (
                f"Aggregate projection using weights: {committed_pct_input}% committed, "
                f"{welcome_pending_pct_input}% welcome pending, {quality_pending_pct_input}% quality pending"
            ),
            "Projected Live % Val": ((
                monthly_summary_df["LIVE"].sum()
                + monthly_summary_df["COMMITTED REM."].sum() * committed_frac
                + monthly_summary_df["WELCOME PENDING"].sum() * welcome_pending_frac
                + monthly_summary_df["QA PENDING"].sum() * quality_pending_frac
            ) / tot_apps * 100) if tot_apps > 0 else 0.0,
        }
        monthly_summary_df = pd.concat(
            [monthly_summary_df, pd.DataFrame([totals_row])],
            ignore_index=True,
        )

    def render_pill(val_float: float, thresholds: List[float], good_bg: str = "#d1fae5"):
        val_str = f"{val_float:.1f}%"
        high, med = thresholds
        if val_float >= high:
            bg, color, border = "#d1fae5", "#047857", "#a7f3d0"
        elif val_float >= med:
            bg, color, border = "#fef3c7", "#b45309", "#fde68a"
        else:
            bg, color, border = "#ffe4e6", "#be123c", "#fecdd3"
        return (
            f'<span data-sort="{val_float:.6f}" style="background-color: {bg}; '
            f'color: {color}; border: 1px solid {border}; border-radius: 8px; '
            f'padding: 2px 8px; font-weight:700;">{val_str}</span>'
        )

    display_columns = [
        "MONTH", "APPLICATIONS", "TOTAL PRESENT", "SPD", "QA APPROVED", "QA Pass Rate %",
        "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED", "WELCOME DONE",
        "Welcome Done %", "WELCOME CANCELLED", "WELCOME PENDING",
        "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
        "COMMITTED REM.", "COMMITTED CANCELLED", "LIVE", "Live Conversion %", "LIVE CANCELLED", "PROJECTED LIVE", "Projected Live %",
    ]

    m_header_styles = {
        "MONTH": "background-color: #f1f5f9; color: #334155;",
        "APPLICATIONS": "background-color: #eff6ff; color: #1e40af;",
        "TOTAL PRESENT": "background-color: #ecfeff; color: #0e7490;",
        "SPD": "background-color: #e0f2fe; color: #0369a1;",
        "QA APPROVED": "background-color: #f0fdf4; color: #15803d;",
        "QA Pass Rate %": "background-color: #f0fdf4; color: #15803d;",
        "QA REWORK (LEGACY)": "background-color: #fefce8; color: #a16207;",
        "QA CANCELLED": "background-color: #fef2f2; color: #b91c1c;",
        "QA PENDING": "background-color: #fff7ed; color: #c2410c;",
        "INBOUND CANCELLED": "background-color: #fff7ed; color: #7c2d12;",
        "WELCOME DONE": "background-color: #f0fdf4; color: #15803d;",
        "Welcome Done %": "background-color: #f0fdf4; color: #15803d;",
        "WELCOME CANCELLED": "background-color: #fef2f2; color: #b91c1c;",
        "WELCOME PENDING": "background-color: #fefce8; color: #a16207;",
        "PROVISIONING COMPLETED": "background-color: #f0fdf4; color: #15803d;",
        "PROVISIONING PENDING": "background-color: #fefce8; color: #a16207;",
        "PROVISIONING CANCELLED": "background-color: #fef2f2; color: #b91c1c;",
        "COMMITTED REM.": "background-color: #fff7ed; color: #c2410c;",
        "COMMITTED CANCELLED": "background-color: #fef2f2; color: #b91c1c;",
        "LIVE": "background-color: #f0fdfa; color: #0f766e;",
        "Live Conversion %": "background-color: #f0fdfa; color: #0f766e;",
        "PROJECTED LIVE": "background-color: #eef2ff; color: #3730a3;",
        "Projected Live %": "background-color: #eef2ff; color: #3730a3;",
        "LIVE CANCELLED": "background-color: #fef2f2; color: #b91c1c;",
    }

    monthly_tooltip_map = {
        "QA APPROVED": "QA APPROVED RAW",
        "QA REWORK (LEGACY)": "QA REWORK (LEGACY) RAW",
        "QA CANCELLED": "QA CANCELLED RAW",
        "QA PENDING": "QA PENDING RAW",
        "INBOUND CANCELLED": "INBOUND CANCELLED RAW",
        "WELCOME DONE": "WELCOME DONE RAW",
        "WELCOME CANCELLED": "WELCOME CANCELLED RAW",
        "WELCOME PENDING": "WELCOME PENDING RAW",
        "PROVISIONING COMPLETED": "PROVISIONING COMPLETED RAW",
        "PROVISIONING PENDING": "PROVISIONING PENDING RAW",
        "PROVISIONING CANCELLED": "PROVISIONING CANCELLED RAW",
        "COMMITTED REM.": "COMMITTED RAW",
        "COMMITTED CANCELLED": "COMMITTED CANCELLED RAW",
        "LIVE": "LIVE RAW",
        "LIVE CANCELLED": "LIVE CANCELLED RAW",
        "PROJECTED LIVE": "PROJECTED LIVE RAW",
    }

    # ----------------------------------------------------------
    # HTML table renderer helpers
    # ----------------------------------------------------------
    def render_monthly_data_cell(row, col_name, daily=False):
        """Render one data cell. Kept consistent with the original table."""
        if col_name == "MONTH":
            period_key = int(row.get("PERIOD_KEY", 0)) if pd.notna(row.get("PERIOD_KEY", None)) else 0
            cell_text = escape(str(row["MONTH"]))
            return f'<td data-sort="{period_key}">{cell_text}</td>'

        if col_name == "TOTAL PRESENT":
            val = float(row.get("TOTAL PRESENT", 0.0) or 0.0)
            if val <= 0:
                formatted = "-"
            elif abs(val - round(val)) < 1e-9:
                formatted = f"{int(round(val)):,}"
            else:
                formatted = f"{val:.1f}"
            return f'<td data-sort="{val:.6f}">{formatted}</td>'

        if col_name == "SPD":
            val = float(row.get("SPD", 0.0) or 0.0)
            formatted = "-" if val <= 0 else f"{val:.2f}"
            return f'<td data-sort="{val:.6f}">{formatted}</td>'

        if col_name == "QA Pass Rate %":
            val = float(row["QA Pass Rate % Val"])
            return f'<td data-sort="{val:.6f}">{render_pill(val, thresholds=[75.0, 51.0])}</td>'

        if col_name == "Welcome Done %":
            val = float(row["Welcome Done % Val"])
            return f'<td data-sort="{val:.6f}">{render_pill(val, thresholds=[61.0, 51.0])}</td>'

        if col_name == "Live Conversion %":
            val = float(row["Live Conversion % Val"])
            return f'<td data-sort="{val:.6f}">{render_pill(val, thresholds=[41.0, 21.0])}</td>'

        if col_name == "PROJECTED LIVE":
            val = int(row.get("PROJECTED LIVE", 0))
            raw_text = row.get("PROJECTED LIVE RAW", "")
            if raw_text and val != 0:
                tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                return f'<td data-sort="{val}" title="{tooltip_html}" style="cursor:help;">{val:,}</td>'
            return f'<td data-sort="{val}">{val:,}</td>'

        if col_name == "Projected Live %":
            val = float(row.get("Projected Live % Val", 0.0))
            raw_text = row.get("PROJECTED LIVE RAW", "")
            pill_html = render_pill(val, thresholds=[41.0, 21.0])
            if raw_text and val != 0:
                tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                return f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{pill_html}</td>'
            return f'<td data-sort="{val:.6f}">{pill_html}</td>'

        val = row.get(col_name, 0)
        raw_column = monthly_tooltip_map.get(col_name)
        raw_text = row.get(raw_column, "") if raw_column else ""

        if isinstance(val, (int, np.integer)):
            formatted_val = "-" if int(val) == 0 else f"{int(val):,}"
            if raw_text and int(val) != 0:
                tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                return f'<td data-sort="{int(val)}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
            return f'<td data-sort="{int(val)}">{formatted_val}</td>'

        formatted_val = "-" if (val == 0 or pd.isna(val)) else escape(str(val))
        if isinstance(val, float):
            if raw_text and val != 0:
                tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                return f'<td data-sort="{val}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
            return f'<td data-sort="{val}">{formatted_val}</td>'

        if raw_text and str(val) not in ("0", "-", ""):
            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
            return f'<td data-sort="{escape(str(val))}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
        return f'<td data-sort="{escape(str(val))}">{formatted_val}</td>'

    # ----------------------------------------------------------
    # Build table HTML.
    # A month is a sortable group containing its monthly row + its
    # hidden daily rows. Clicking + toggles only that group.
    # ----------------------------------------------------------
    monthly_table_id = "monthly-kpi-table"
    table_height = min(700, max(200, 95 + (len(monthly_summary_df) * 45)))

    m_html = f"""
    <style>
        .monthly-kpi-table-container {{
            width: 100%;
            overflow-x: auto;
            border: 1px solid #dbe5f0;
            border-radius: 14px;
            box-shadow: 0 8px 24px rgba(15,23,42,0.055);
            margin-bottom: 20px;
            max-height: {table_height}px;
        }}
        .monthly-kpi-inner {{
            max-height: {table_height}px;
            overflow: auto;
        }}
        .monthly-kpi-table {{
            width: 100%;
            border-collapse: collapse;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            font-size: 0.88rem;
            background-color: #ffffff;
        }}
        .monthly-kpi-table th {{
            padding: 12px 14px;
            font-weight: 800;
            font-size: 0.78rem;
            letter-spacing: 0.5px;
            text-transform: uppercase;
            text-align: center;
            border-bottom: 2px solid #e2e8f0;
            border-right: 1px solid #f1f5f9;
            position: sticky;
            top: 0;
            z-index: 5;
            background: #ffffff;
            cursor: pointer;
        }}
        .monthly-kpi-table thead tr.group-header-row th.metric-group {{
            position: sticky; top: 0; z-index: 8; cursor: default !important;
            color: #ffffff !important; text-align: center; white-space: nowrap;
            font-size: 0.67rem; letter-spacing: 0.11em; font-weight: 850;
            padding: 10px 12px; border-right: 1px solid rgba(255,255,255,0.12);
            height: 38px;
        }}
        .monthly-kpi-table th.metric-group-period, .monthly-kpi-table th.metric-group-team-member {{ background: #334155 !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-activity {{ background: #1d4ed8 !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-quality {{ background: #047857 !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-inbound {{ background: #9a3412 !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-welcome {{ background: #6d28d9 !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-committed-live {{ background: #0f766e !important; color: #fff !important; }}
        .monthly-kpi-table th.metric-group-forecast {{ background: #4338ca !important; color: #fff !important; }}
        .monthly-kpi-table thead tr.column-header-row th[data-col-index] {{ position: sticky; top: 38px; z-index: 7; cursor: pointer; }}
        .monthly-kpi-table thead tr.column-header-row th[data-col-index]:hover {{ filter: brightness(0.97); }}
        .monthly-kpi-table th.expand-head {{
            width: 48px;
            min-width: 48px;
            max-width: 48px;
            cursor: default;
            padding: 10px 6px;
        }}
        .monthly-kpi-table th:first-of-type + th {{
            text-align: left;
        }}
        .monthly-kpi-table td {{
            padding: 10px 14px;
            text-align: center;
            border-bottom: 1px solid #f1f5f9;
            border-right: 1px solid #f8fafc;
            color: #1e293b;
        }}
        .monthly-kpi-table td.month-label {{
            text-align: left;
            font-weight: 700;
            color: #0f172a;
            white-space: nowrap;
        }}
        .monthly-kpi-table tr.month-row {{
            background-color: #ffffff;
        }}
        .monthly-kpi-table tr.month-row:hover {{
            background-color: #f8fafc;
        }}
        .monthly-kpi-table tr.daily-row {{
            background-color: #f8fafc;
            display: none;
        }}
        .monthly-kpi-table tr.daily-row td {{
            padding-top: 8px;
            padding-bottom: 8px;
            font-size: 0.84rem;
        }}
        .monthly-kpi-table tr.daily-row td.month-label {{
            padding-left: 42px;
            font-weight: 600;
            color: #475569;
        }}
        .monthly-kpi-table tr.daily-row.shown {{
            display: table-row;
        }}
        .expand-button {{
            width: 26px;
            height: 26px;
            border: 1px solid #cbd5e1;
            background: #ffffff;
            color: #334155;
            border-radius: 6px;
            font-size: 16px;
            line-height: 22px;
            font-weight: 700;
            cursor: pointer;
            padding: 0;
            display: inline-flex;
            align-items: center;
            justify-content: center;
        }}
        .expand-button:hover {{
            background: #f1f5f9;
            border-color: #94a3b8;
        }}
        .daily-indent {{
            display: inline-block;
            width: 7px;
            border-left: 2px solid #cbd5e1;
            height: 14px;
            margin-right: 8px;
            vertical-align: -2px;
        }}
        .monthly-kpi-table tr.totals-row {{
            font-weight: 800;
            background-color: #f8fafc;
            border-top: 2px solid #cbd5e1;
        }}
        .monthly-kpi-table tr.totals-row td {{
            position: sticky;
            bottom: 0;
            background-color: #f8fafc;
            z-index: 4;
        }}
    
        /* Shared table polish: softer surfaces, readable spacing and interaction cues */
        .monthly-kpi-table-container, .perf-table-container {{
            border: 1px solid #dbe5f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.055) !important;
            scrollbar-color: #cbd5e1 #f8fafc;
            scrollbar-width: thin;
        }}
        .monthly-kpi-table, table.perf-table {{
            color: #1e293b;
            font-variant-numeric: tabular-nums;
        }}
        .monthly-kpi-table th, table.perf-table th {{
            padding-top: 12px !important;
            padding-bottom: 12px !important;
            letter-spacing: 0.045em;
            border-bottom: 1px solid #d8e2ee !important;
            box-shadow: 0 2px 3px rgba(15,23,42,0.025);
        }}
        .monthly-kpi-table td, table.perf-table td {{
            padding-top: 10px;
            padding-bottom: 10px;
            border-bottom-color: #edf1f7 !important;
            transition: background-color 120ms ease;
        }}
        .monthly-kpi-table tr.month-row:hover td,
        .monthly-kpi-table tr.daily-row:hover td,
        table.perf-table tbody tr:not(.totals-row):hover td {{
            background-color: #eff6ff;
        }}
        .monthly-kpi-table tr.totals-row td,
        table.perf-table tr.totals-row td {{
            font-weight: 800;
            border-top: 2px solid #c8d5e5 !important;
            box-shadow: 0 -2px 5px rgba(15,23,42,0.025);
        }}
        .expand-button {{
            border-radius: 8px !important;
            box-shadow: 0 1px 2px rgba(15,23,42,0.04);
            transition: background-color 120ms ease, transform 120ms ease;
        }}
        .expand-button:hover {{ transform: translateY(-1px); }}
</style>
    <div class="monthly-kpi-table-container">
      <div class="monthly-kpi-inner">
        <table id="{monthly_table_id}" class="monthly-kpi-table">
    """
    m_html += render_grouped_table_header(display_columns, m_header_styles, monthly=True)
    m_html += "<tbody>"

    for _, row in monthly_summary_df.iterrows():
        is_total = str(row.get("MONTH", "")).strip().lower() == "total"
        if is_total:
            m_html += '<tr class="totals-row">'
            m_html += '<td class="expand-cell"></td>'
            for col_name in display_columns:
                m_html += render_monthly_data_cell(row, col_name)
            m_html += "</tr>"
            continue

        period_key = int(row.get("PERIOD_KEY", 0))
        group_id = f"month-{period_key}"
        m_html += f'<tr class="month-row" data-group="{group_id}" data-month-sort="{period_key}">'
        m_html += (
            f'<td class="expand-cell">'
            f'<button type="button" class="expand-button" aria-expanded="false" '
            f'onclick="toggleMonth(\'{group_id}\', this)" title="Expand daily breakdown">+</button>'
            f'</td>'
        )

        for col_name in display_columns:
            cell_html = render_monthly_data_cell(row, col_name)
            if col_name == "MONTH":
                cell_html = cell_html.replace('<td ', '<td class="month-label" ', 1)
            m_html += cell_html
        m_html += "</tr>"

        # Daily rows are rendered immediately after their month row and are hidden by default.
        for daily_row in daily_rows_by_period.get(period_key, []):
            m_html += f'<tr class="daily-row" data-parent="{group_id}">'
            m_html += '<td class="expand-cell"></td>'
            for col_name in display_columns:
                cell_html = render_monthly_data_cell(daily_row, col_name, daily=True)
                if col_name == "MONTH":
                    # Visual indentation for daily rows.
                    label = escape(str(daily_row["MONTH"]))
                    cell_html = f'<td class="month-label"><span class="daily-indent"></span>{label}</td>'
                m_html += cell_html
            m_html += "</tr>"

    m_html += "</tbody></table></div></div>"

    # ----------------------------------------------------------
    # JS: per-month expansion + sortable month groups.
    # Sorting affects the monthly rows while keeping each month's
    # daily rows attached to that month. Totals remain at the bottom.
    # ----------------------------------------------------------
    m_html += f"""
    <script>
    (function() {{
        const table = document.getElementById("{monthly_table_id}");
        if (!table) return;
        const tbody = table.tBodies[0];

        window.toggleMonth = function(groupId, button) {{
            const rows = Array.from(tbody.querySelectorAll('tr.daily-row[data-parent="' + groupId + '"]'));
            const isExpanded = button.getAttribute('aria-expanded') === 'true';
            const willExpand = !isExpanded;

            rows.forEach(row => {{
                row.classList.toggle('shown', willExpand);
            }});

            button.setAttribute('aria-expanded', willExpand ? 'true' : 'false');
            button.textContent = willExpand ? '−' : '+';
            button.title = willExpand ? 'Collapse daily breakdown' : 'Expand daily breakdown';
        }};

        function sortValue(cell) {{
            if (!cell) return '';
            return cell.getAttribute('data-sort') || cell.innerText || '';
        }}

        function compareValues(aVal, bVal, order) {{
            const aNum = parseFloat(aVal.toString().replace(/,/g, ''));
            const bNum = parseFloat(bVal.toString().replace(/,/g, ''));
            if (!isNaN(aNum) && !isNaN(bNum)) {{
                return order === 'asc' ? aNum - bNum : bNum - aNum;
            }}
            return order === 'asc'
                ? aVal.toString().localeCompare(bVal.toString())
                : bVal.toString().localeCompare(aVal.toString());
        }}

        const headers = table.querySelectorAll('thead tr.column-header-row th[data-col-index]');
        headers.forEach((th) => {{
            const headerIndex = Number(th.getAttribute('data-col-index'));
            if (!Number.isFinite(headerIndex)) return;

            th.addEventListener('click', () => {{
                const current = th.getAttribute('data-order') || 'desc';
                const newOrder = current === 'asc' ? 'desc' : 'asc';
                headers.forEach(h => h.removeAttribute('data-order'));
                th.setAttribute('data-order', newOrder);

                const monthRows = Array.from(tbody.querySelectorAll('tr.month-row'));
                const totals = tbody.querySelector('tr.totals-row');

                monthRows.sort((a, b) => {{
                    const aCell = a.children[headerIndex];
                    const bCell = b.children[headerIndex];
                    return compareValues(sortValue(aCell), sortValue(bCell), newOrder);
                }});

                monthRows.forEach(monthRow => {{
                    tbody.appendChild(monthRow);
                    const groupId = monthRow.getAttribute('data-group');
                    const children = Array.from(tbody.querySelectorAll('tr[data-parent="' + groupId + '"]'));
                    children.forEach(child => tbody.appendChild(child));
                }});

                if (totals) tbody.appendChild(totals);
            }});
        }});
    }})();
    </script>
    """

    if monthly_table_view == "Concise outcome view":
        compact_monthly_html, compact_monthly_height = render_compact_monthly_table_html(
            monthly_summary_df,
            daily_rows_by_period,
            monthly_outcome_classified,
            table_id="monthly-kpi-compact-table",
            legacy_monthly_concise_counts=legacy_monthly_concise_counts,
            legacy_daily_concise_counts=legacy_daily_concise_counts,
            agent_rows_by_period=monthly_agent_rows_by_period,
            colour_mode=concise_colour_mode,
        )
        with monthly_kpi_table_placeholder.container():
            components.html(compact_monthly_html, height=compact_monthly_height, scrolling=False)

# ==========================================================
# PERFORMANCE TABLE SELECTOR
# Only one performance table is displayed at a time.
# ==========================================================
render_section_heading("TEAM PERFORMANCE", "Performance Breakdown", "Switch between sales executives, quality officers, and welcome callers. Column headings are grouped by funnel stage.")

performance_table_options = [
    "👥 Sales Executive Performance Breakdown",
    "🧪 Quality Officer Performance",
    "📞 Welcome Caller Performance",
]
selected_performance_table = st.radio(
    "Select performance table",
    options=performance_table_options,
    index=0,
    horizontal=True,
)
performance_table_view = "Concise outcome view"  # Detailed Full KPI performance tables removed.

# Rate denominators are based on individual application rows so overlapping
# pending states are never subtracted twice.
performance_source_df = master_df.copy()
_qa_status_normalized = (
    performance_source_df.get("Quality Status Clean", pd.Series("", index=performance_source_df.index))
    .fillna("").astype(str).str.strip().str.lower()
)
_welcome_status_normalized = (
    performance_source_df.get("Welcome Status Clean", pd.Series("", index=performance_source_df.index))
    .fillna("").astype(str).str.strip().str.lower()
)
performance_source_df["_QA_Rate_Denominator"] = qa_pass_rate_eligible_mask(
    performance_source_df
).astype(int)
performance_source_df["_Conversion_Rate_Denominator"] = (
    _qa_status_normalized.ne("pending")
    & _welcome_status_normalized.ne("pending")
    & ~performance_source_df.get(
        "Inbound Cancelled", pd.Series(False, index=performance_source_df.index)
    ).fillna(False).astype(bool)
    & _qa_status_normalized.ne("inbound cancelled")
).astype(int)

# ==========================================================
# ADVISOR PERFORMANCE MATRIX (with per-advisor tooltips, totals row, sticky header & sorting)
# Add PROJECTED LIVE and Projected Live % to advisor summary
# ==========================================================
sales_exec_colour_mode = "Based on value"
if selected_performance_table == "👥 Sales Executive Performance Breakdown":
    render_section_heading("SALES TEAM", "Sales Executive Performance", "Application outcomes by executive, with expandable monthly, daily and status details.")
    sales_exec_colour_mode = st.radio(
        "Shade outcome cells",
        options=["Based on value", "Based on %"],
        index=0,
        horizontal=True,
        key="sales_exec_concise_colour_mode",
        help="Darker shades indicate higher application counts or higher percentages. Agent, month and day levels use separate scales.",
    )
    st.caption("Lighter = lower · darker = higher. Each outcome has its own gradient.")

if selected_performance_table == "👥 Sales Executive Performance Breakdown" and (
    not master_df.empty or not filtered_portal_df.empty
):
    # -------------------------- APPLICATION METRICS --------------------------
    app_perf_df = performance_source_df.copy()
    app_perf_df["_AdvisorDisplay"] = app_perf_df["Advisor"].fillna("").astype(str).str.strip()
    app_perf_df.loc[app_perf_df["_AdvisorDisplay"] == "", "_AdvisorDisplay"] = "Unassigned"
    app_perf_df["_AdvisorKey"] = app_perf_df["_AdvisorDisplay"].apply(normalize_person_key)

    if app_perf_df.empty:
        advisor_summary = pd.DataFrame(columns=[
            "_AdvisorKey", "Advisor", "Applications", "QA_Approved", "QA_Rework",
            "QA_Cancelled", "QA_Pending", "Inbound_Cancelled", "Welcome_Done", "Welcome_Cancelled",
            "Welcome_Pending", "Provisioning_Completed", "Provisioning_Pending",
            "Provisioning_Cancelled", "QA_Rate_Denominator", "Conversion_Rate_Denominator",
        ])
    else:
        advisor_summary = (
            app_perf_df.groupby("_AdvisorKey", dropna=False)
                .agg(
                    Advisor=("_AdvisorDisplay", "first"),
                    Applications=("_AdvisorKey", "size"),
                    QA_Approved=("Quality Status Clean", lambda x: (x == "Approved").sum()),
                    QA_Rework=("Quality Status Clean", lambda x: (x == "Rework").sum()),
                    QA_Cancelled=("Quality Status Clean", lambda x: (x == "Cancelled").sum()),
                    QA_Pending=("Quality Status Clean", lambda x: (x == "Pending").sum()),
                    Inbound_Cancelled=("Inbound Cancelled", lambda x: x.fillna(False).astype(bool).sum()),
                    Welcome_Done=("Welcome Status Clean", lambda x: (x == "Done").sum()),
                    Welcome_Cancelled=("Welcome Status Clean", lambda x: (x == "Cancelled").sum()),
                    Welcome_Pending=("Welcome Status Clean", lambda x: (x == "Pending").sum()),
                    Provisioning_Completed=("Provisioning Status Clean", lambda x: (x == "Completed").sum()),
                    Provisioning_Pending=("Provisioning Status Clean", lambda x: (x == "Pending").sum()),
                    Provisioning_Cancelled=("Provisioning Status Clean", lambda x: (x == "Cancelled").sum()),
                    QA_Rate_Denominator=("_QA_Rate_Denominator", "sum"),
                    Conversion_Rate_Denominator=("_Conversion_Rate_Denominator", "sum"),
                )
                .reset_index()
        )

    # ----------------------------- PORTAL METRICS ----------------------------
    # Count portal/Sparta2 rows independently from applications; this is the
    # crucial fix for statuses that were lost by the application-left join.
    portal_perf_df = filtered_portal_df.copy()
    if "Advisor" not in portal_perf_df.columns:
        portal_perf_df["Advisor"] = ""
    if "Portal Status Clean" not in portal_perf_df.columns:
        portal_perf_df["Portal Status Clean"] = ""
    if "_RecordKey" not in portal_perf_df.columns:
        portal_perf_df["_RecordKey"] = [
            make_source_record_key(d, p)
            for d, p in zip(
                portal_perf_df.get("Sale Date Clean", pd.Series(index=portal_perf_df.index, dtype="datetime64[ns]")),
                portal_perf_df.get("Telephone No.", pd.Series([""] * len(portal_perf_df), index=portal_perf_df.index)),
            )
        ]

    # When the legacy portal row lacks an Agent/Advisor field, recover it by
    # matching the same Sale Date + Telephone No. key to the application source.
    if "_RecordKey" in master_raw_df.columns and "Advisor" in master_raw_df.columns:
        _advisor_lookup_df = master_raw_df[["_RecordKey", "Advisor"]].copy()
        _advisor_lookup_df["_RecordKey"] = _advisor_lookup_df["_RecordKey"].fillna("").astype(str)
        _advisor_lookup_df["Advisor"] = _advisor_lookup_df["Advisor"].fillna("").astype(str).str.strip()
        _advisor_lookup_df = _advisor_lookup_df[
            (_advisor_lookup_df["_RecordKey"] != "") & (_advisor_lookup_df["Advisor"] != "")
        ].drop_duplicates("_RecordKey", keep="last")
        _advisor_lookup = _advisor_lookup_df.set_index("_RecordKey")["Advisor"].to_dict()
    else:
        _advisor_lookup = {}

    portal_perf_df["_RecordKey"] = portal_perf_df["_RecordKey"].fillna("").astype(str)
    portal_perf_df["Advisor"] = portal_perf_df["Advisor"].fillna("").astype(str).str.strip()
    _mapped_portal_advisors = portal_perf_df["_RecordKey"].map(_advisor_lookup).fillna("")
    # For legacy Sparta2 rows, the matched application advisor is the canonical
    # name (e.g. a short portal label may differ from the application label).
    _portal_source = portal_perf_df.get(
        "Source", pd.Series("", index=portal_perf_df.index)
    ).fillna("").astype(str).str.strip()
    _legacy_with_match = (_portal_source != "CRM") & (_mapped_portal_advisors != "")
    portal_perf_df.loc[_legacy_with_match, "Advisor"] = _mapped_portal_advisors[_legacy_with_match]
    portal_perf_df["Advisor"] = portal_perf_df["Advisor"].where(
        portal_perf_df["Advisor"] != "", _mapped_portal_advisors
    )
    portal_perf_df["_AdvisorDisplay"] = portal_perf_df["Advisor"].fillna("").astype(str).str.strip()
    portal_perf_df.loc[portal_perf_df["_AdvisorDisplay"] == "", "_AdvisorDisplay"] = "Unassigned"
    portal_perf_df["_AdvisorKey"] = portal_perf_df["_AdvisorDisplay"].apply(normalize_person_key)

    if portal_perf_df.empty:
        portal_summary = pd.DataFrame(columns=["_AdvisorKey", "Portal_Advisor", "Committed", "Live", "Live_Cancelled"])
    else:
        portal_summary = (
            portal_perf_df.groupby("_AdvisorKey", dropna=False)
                .agg(
                    Portal_Advisor=("_AdvisorDisplay", "first"),
                    Committed=("Portal Status Clean", lambda x: (x == "Committed").sum()),
                    Live=("Portal Status Clean", lambda x: (x == "Live").sum()),
                    Live_Cancelled=("Portal Status Clean", lambda x: (x == "Cancelled").sum()),
                )
                .reset_index()
        )

    advisor_summary = advisor_summary.merge(portal_summary, on="_AdvisorKey", how="outer")
    advisor_summary["Advisor"] = advisor_summary.get("Advisor", pd.Series(index=advisor_summary.index, dtype=object)).fillna("").astype(str).str.strip()
    advisor_summary["Portal_Advisor"] = advisor_summary.get("Portal_Advisor", pd.Series(index=advisor_summary.index, dtype=object)).fillna("").astype(str).str.strip()
    advisor_summary["Advisor"] = advisor_summary["Advisor"].where(
        advisor_summary["Advisor"] != "", advisor_summary["Portal_Advisor"]
    )
    advisor_summary.loc[advisor_summary["Advisor"] == "", "Advisor"] = "Unassigned"

    _numeric_zero_cols = [
        "Applications", "QA_Approved", "QA_Rework", "QA_Cancelled", "QA_Pending", "Inbound_Cancelled",
        "Welcome_Done", "Welcome_Cancelled", "Welcome_Pending",
        "Provisioning_Completed", "Provisioning_Pending", "Provisioning_Cancelled",
        "Committed", "Live", "Live_Cancelled", "QA_Rate_Denominator", "Conversion_Rate_Denominator",
    ]
    for _column in _numeric_zero_cols:
        if _column not in advisor_summary.columns:
            advisor_summary[_column] = 0
        advisor_summary[_column] = pd.to_numeric(advisor_summary[_column], errors="coerce").fillna(0)

    def filter_tagged_rows(row):
        name = (str(row["Advisor"]) or "").strip().lower()
        is_new = name in NEW_ADVISORS_SET
        is_cs = name in CS_ADVISORS_SET
        is_left = name in LEFT_ADVISORS_SET
        is_tagged = is_new or is_cs or is_left
        if is_new and not include_new:
            return False
        if is_cs and not include_cs:
            return False
        if is_left and not include_left:
            return False
        if not is_tagged and not include_untagged:
            return False
        return True

    advisor_summary = advisor_summary[advisor_summary.apply(filter_tagged_rows, axis=1)].copy()

    if advisor_summary.empty:
        st.info("No sales records match the selected tag filters.")
    else:
        if not attendance_df.empty:
            perf_att = attendance_df[
                (attendance_df["Date Clean"].dt.date >= start_date)
                & (attendance_df["Date Clean"].dt.date <= end_date)
            ].copy()

            if selected_month != "All Months":
                perf_att = perf_att[
                    perf_att["Date Clean"].dt.strftime("%B %Y") == selected_month
                ]

            total_present_by_agent = (
                perf_att[
                    perf_att["Dashboard Advisor"].fillna("").astype(str).str.strip() != ""
                ]
                .groupby("Dashboard Advisor")["Attendance Value"]
                .sum()
            )

            advisor_summary["TOTAL PRESENT"] = (
                advisor_summary["Advisor"]
                .map(total_present_by_agent)
                .fillna(0.0)
            )
        else:
            advisor_summary["TOTAL PRESENT"] = 0.0

        advisor_summary["SPD"] = np.where(
            advisor_summary["TOTAL PRESENT"] > 0,
            advisor_summary["Applications"] / advisor_summary["TOTAL PRESENT"],
            0.0,
        )

        advisor_summary["QA Pass Rate % Val"] = (
            advisor_summary["QA_Approved"]
            / advisor_summary["QA_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Welcome Done % Val"] = (
            advisor_summary["Welcome_Done"]
            / (advisor_summary["Welcome_Done"] + advisor_summary["Welcome_Cancelled"]).replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Live Conversion % Val"] = (
            advisor_summary["Live"]
            / advisor_summary["Conversion_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)

        advisor_summary["PROJECTED LIVE"] = (
            advisor_summary["Live"]
            + advisor_summary["Committed"] * committed_frac
            + advisor_summary["Welcome_Pending"] * welcome_pending_frac
            + advisor_summary["QA_Pending"] * quality_pending_frac
        ).round().astype(int)

        advisor_summary["Projected Live % Val"] = (
            (advisor_summary["PROJECTED LIVE"] / advisor_summary["Applications"].replace(0, np.nan)) * 100
        ).fillna(0.0)

        # 4. Rename columns to match display standards
        advisor_summary = advisor_summary.rename(columns={
            "Advisor": "SALES EXECUTIVE",
            "Applications": "APPLICATIONS",
            "QA_Approved": "QA APPROVED",
            "QA_Rework": "QA REWORK (LEGACY)",
            "QA_Cancelled": "QA CANCELLED",
            "QA_Pending": "QA PENDING",
            "Inbound_Cancelled": "INBOUND CANCELLED",
            "Welcome_Done": "WELCOME DONE",
            "Welcome_Cancelled": "WELCOME CANCELLED",
            "Welcome_Pending": "WELCOME PENDING",
            "Provisioning_Completed": "PROVISIONING COMPLETED",
            "Provisioning_Pending": "PROVISIONING PENDING",
            "Provisioning_Cancelled": "PROVISIONING CANCELLED",
            "Committed": "COMMITTED REM.",
            "Live": "LIVE",
            "Live_Cancelled": "LIVE CANCELLED",
        })

        advisor_summary["SALES EXECUTIVE"] = advisor_summary["SALES EXECUTIVE"].replace("", "Unassigned").fillna("Unassigned")
        advisor_summary = advisor_summary.sort_values(by="APPLICATIONS", ascending=False)

        # Build per-advisor raw breakdown tooltips once (use master_df as source)
        advisor_tooltip_mapping = {
            "QA APPROVED": ("Quality Status", "Quality Status Clean", "Approved"),
            "QA REWORK (LEGACY)": ("Quality Status", "Quality Status Clean", "Rework"),
            "QA CANCELLED": ("Quality Status", "Quality Status Clean", "Cancelled"),
            "QA PENDING": ("Quality Status", "Quality Status Clean", "Pending"),
            "INBOUND CANCELLED": ("Inbound Status", "Inbound Status Clean", "Inbound Cancelled"),
            "WELCOME DONE": ("Welcome Status", "Welcome Status Clean", "Done"),
            "WELCOME CANCELLED": ("Welcome Status", "Welcome Status Clean", "Cancelled"),
            "WELCOME PENDING": ("Welcome Status", "Welcome Status Clean", "Pending"),
            "PROVISIONING COMPLETED": ("Provisioning Status", "Provisioning Status Clean", "Completed"),
            "PROVISIONING PENDING": ("Provisioning Status", "Provisioning Status Clean", "Pending"),
            "PROVISIONING CANCELLED": ("Provisioning Status", "Provisioning Status Clean", "Cancelled"),
            "COMMITTED REM.": ("Portal Status", "Portal Status Clean", "Committed"),
            "LIVE": ("Portal Status", "Portal Status Clean", "Live"),
            "LIVE CANCELLED": ("Portal Status", "Portal Status Clean", "Cancelled"),
        }

        raw_tooltips = {}
        # Pre-normalize advisor column in master_df for matching
        master_df["_advisor_norm"] = master_df["Advisor"].fillna("").astype(str).str.strip().str.lower()
        for _, r in advisor_summary.iterrows():
            adv_display = str(r["SALES EXECUTIVE"])
            adv_norm = adv_display.strip().lower()
            subset = master_df[master_df["_advisor_norm"] == adv_norm]
            adv_tooltips = {}
            for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
                if k in {"COMMITTED REM.", "LIVE", "LIVE CANCELLED"}:
                    portal_subset = portal_perf_df[
                        portal_perf_df["_AdvisorKey"] == normalize_person_key(adv_display)
                    ]
                    adv_tooltips[k] = format_raw_breakdown(
                        portal_subset, raw_col, clean_col, target_val
                    )
                else:
                    adv_tooltips[k] = format_raw_breakdown(subset, raw_col, clean_col, target_val)
            # Add projection tooltip for this advisor
            adv_proj_tooltip = (
                f"Formula: Live + ({committed_pct_input}% × Committed) + "
                f"({welcome_pending_pct_input}% × Welcome Pending) + ({quality_pending_pct_input}% × QA Pending)\n"
                f"Components:\nLive: {int(r.get('LIVE',0))}\nCommitted: {int(r.get('COMMITTED REM.',0))}\n"
                f"Welcome Pending: {int(r.get('WELCOME PENDING',0))}\nQA Pending: {int(r.get('QA PENDING',0))}\n"
                f"Projected (rounded): {int(r.get('PROJECTED LIVE',0))}"
            )
            adv_tooltips["PROJECTED LIVE"] = adv_proj_tooltip
            raw_tooltips[adv_display] = adv_tooltips
        # drop the helper column
        master_df.drop(columns=["_advisor_norm"], inplace=True, errors=True)

        numeric_cols = {
            "APPLICATIONS", "TOTAL PRESENT", "SPD", "QA APPROVED", "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING",
            "WELCOME DONE", "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "LIVE CANCELLED", "PROJECTED LIVE", "INBOUND CANCELLED"
        }

        base_col_order = [
            "SALES EXECUTIVE", "APPLICATIONS", "TOTAL PRESENT", "SPD", "QA APPROVED", "QA Pass Rate %",
            "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED", "WELCOME DONE", "Welcome Done %",
            "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "Live Conversion %", "LIVE CANCELLED", "PROJECTED LIVE", "Projected Live %"
        ]

        visible_cols = ["SALES EXECUTIVE"]
        for col in base_col_order[1:]:
            if col in numeric_cols:
                if (advisor_summary.get(col, pd.Series(dtype=int)) > 0).any():
                    visible_cols.append(col)
            elif col == "QA Pass Rate %":
                if "QA APPROVED" in visible_cols:
                    visible_cols.append(col)
            elif col == "Welcome Done %":
                if "WELCOME DONE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Live Conversion %":
                if "LIVE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Projected Live %":
                if "PROJECTED LIVE" in visible_cols:
                    visible_cols.append(col)

        def render_qa_pill(v):
            if v >= 75.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5; color:#047857; border:1px solid #a7f3d0; border-radius:8px; padding:3px 12px; font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_welcome_pill(v):
            if v >= 61.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_live_pill(v):
            if v >= 41.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 21.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        header_styles = {
            "SALES EXECUTIVE": "background-color:#f1f5f9;color:#334155;",
            "APPLICATIONS": "background-color:#eff6ff;color:#1e40af;",
            "TOTAL PRESENT": "background-color:#ecfeff;color:#0e7490;",
            "SPD": "background-color:#e0f2fe;color:#0369a1;",
            "QA APPROVED": "background-color:#f0fdf4;color:#15803d;",
            "QA Pass Rate %": "background-color:#f0fdf4;color:#15803d;",
            "QA REWORK (LEGACY)": "background-color:#fefce8;color:#a16207;",
            "QA CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "QA PENDING": "background-color:#fff7ed;color:#c2410c;",
            "INBOUND CANCELLED": "background-color:#fff7ed;color:#7c2d12;",
            "WELCOME DONE": "background-color:#f0fdf4;color:#15803d;",
            "Welcome Done %": "background-color:#f0fdf4;color:#15803d;",
            "WELCOME CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "WELCOME PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING COMPLETED": "background-color:#f0fdf4;color:#15803d;",
            "PROVISIONING PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "COMMITTED REM.": "background-color:#fff7ed;color:#c2410c;",
            "LIVE": "background-color:#f0fdfa;color:#0f766e;",
            "LIVE CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "PROJECTED LIVE": "background-color:#eef2ff;color:#3730a3;",
            "Projected Live %": "background-color:#eef2ff;color:#3730a3;",
            "Live Conversion %": "background-color:#f0fdfa;color:#0f766e;",
        }

        # Compute totals across visible advisors for numeric columns
        totals_series = advisor_summary[[c for c in advisor_summary.columns if c in numeric_cols]].sum(numeric_only=True)
        total_apps = int(totals_series.get("APPLICATIONS", 0))
        total_present = float(
            advisor_summary["TOTAL PRESENT"].sum()
            if "TOTAL PRESENT" in advisor_summary.columns
            else 0.0
        )
        total_spd = (
            total_apps / total_present
            if total_present > 0
            else 0.0
        )
        total_qa_approved = int(totals_series.get("QA APPROVED", 0))
        total_welcome_done = int(totals_series.get("WELCOME DONE", 0))
        total_welcome_cancelled = int(totals_series.get("WELCOME CANCELLED", 0))
        total_live = int(totals_series.get("LIVE", 0))

        # totals percentages (overall)
        total_qa_rate_denominator = float(advisor_summary.get("QA_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_conversion_rate_denominator = float(advisor_summary.get("Conversion_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_qa_pass_pct = (
            total_qa_approved / total_qa_rate_denominator * 100
            if total_qa_rate_denominator > 0 else 0.0
        )
        total_welcome_denominator = total_welcome_done + total_welcome_cancelled
        total_welcome_pct = (
            total_welcome_done / total_welcome_denominator * 100
            if total_welcome_denominator > 0 else 0.0
        )
        total_live_pct = (
            total_live / total_conversion_rate_denominator * 100
            if total_conversion_rate_denominator > 0 else 0.0
        )

        # totals tooltips using filtered master_df
        totals_tooltips = {}
        for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
            totals_tooltips[k] = format_raw_breakdown(master_df, raw_col, clean_col, target_val)
        # totals projection tooltip
        totals_tooltips["PROJECTED LIVE"] = (
            f"Aggregate projection using weights: {committed_pct_input}% committed, "
            f"{welcome_pending_pct_input}% welcome pending, {quality_pending_pct_input}% quality pending"
        )

        # Build advisor HTML table (use components.html to allow JS)
        advisor_table_id = "advisor-perf-table"
        advisor_table_height = min(900, max(270, 132 + len(advisor_summary) * 45))
        adv_html = f'''
        <style>
          .perf-table-container {{
            width:100%;
            border:1px solid #dbe5f0;
            border-radius:14px;
            box-shadow: 0 8px 24px rgba(15,23,42,0.055);
            margin-bottom:16px;
            max-height:{advisor_table_height}px;
            overflow:auto;
          }}
          table.perf-table {{
            width:100%;
            border-collapse:collapse;
            font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial;
            font-size:0.88rem;
            background:#fff;
          }}
          table.perf-table th {{
            padding:10px 12px;
            font-weight:800;
            font-size:0.78rem;
            text-transform:uppercase;
            border-bottom:2px solid #e2e8f0;
            position:sticky;
            top:0;
            z-index:5;
            background:#fff;
            cursor:pointer;
          }}
          table.perf-table td {{
            padding:8px 12px;
            border-bottom:1px solid #f1f5f9;
          }}
          table.perf-table td:first-child {{
            text-align:left;
            font-weight:700;
            color:#0f172a;
          }}
          .tag{{padding:2px 6px;border-radius:6px;font-weight:700;margin-left:6px;font-size:0.68rem;display:inline-block;vertical-align:middle;}}
          .new{{background:#ede9fe;color:#6d28d9;}} .cs{{background:#e0f2fe;color:#0369a1;}} .left{{background:#fee2e2;color:#991b1b;}}
          .totals-row{{font-weight:800;background-color:#f8fafc;}}
          table.perf-table thead tr.group-header-row th.metric-group {{
            position:sticky;top:0;z-index:8;cursor:default!important;text-align:center;white-space:nowrap;
            color:#fff!important;font-size:.67rem;letter-spacing:.11em;font-weight:850;
            padding:10px 12px;border-right:1px solid rgba(255,255,255,.12);height:38px;
          }}
          table.perf-table th.metric-group-team-member, table.perf-table th.metric-group-overview {{background:#334155!important;color:#fff!important;}}
          table.perf-table th.metric-group-activity {{background:#1d4ed8!important;color:#fff!important;}}
          table.perf-table th.metric-group-quality {{background:#047857!important;color:#fff!important;}}
          table.perf-table th.metric-group-inbound {{background:#9a3412!important;color:#fff!important;}}
          table.perf-table th.metric-group-welcome {{background:#6d28d9!important;color:#fff!important;}}
          table.perf-table th.metric-group-committed-live {{background:#0f766e!important;color:#fff!important;}}
          table.perf-table th.metric-group-forecast {{background:#4338ca!important;color:#fff!important;}}
          table.perf-table thead tr.column-header-row th[data-col-index] {{top:38px;z-index:7;cursor:pointer;}}
          table.perf-table thead tr.column-header-row th[data-col-index]:hover {{filter:brightness(.97);}}
        
        /* Shared table polish: softer surfaces, readable spacing and interaction cues */
        .monthly-kpi-table-container, .perf-table-container {{
            border: 1px solid #dbe5f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.055) !important;
            scrollbar-color: #cbd5e1 #f8fafc;
            scrollbar-width: thin;
        }}
        .monthly-kpi-table, table.perf-table {{
            color: #1e293b;
            font-variant-numeric: tabular-nums;
        }}
        .monthly-kpi-table th, table.perf-table th {{
            padding-top: 12px !important;
            padding-bottom: 12px !important;
            letter-spacing: 0.045em;
            border-bottom: 1px solid #d8e2ee !important;
            box-shadow: 0 2px 3px rgba(15,23,42,0.025);
        }}
        .monthly-kpi-table td, table.perf-table td {{
            padding-top: 10px;
            padding-bottom: 10px;
            border-bottom-color: #edf1f7 !important;
            transition: background-color 120ms ease;
        }}
        .monthly-kpi-table tr.month-row:hover td,
        .monthly-kpi-table tr.daily-row:hover td,
        table.perf-table tbody tr:not(.totals-row):hover td {{
            background-color: #eff6ff;
        }}
        .monthly-kpi-table tr.totals-row td,
        table.perf-table tr.totals-row td {{
            font-weight: 800;
            border-top: 2px solid #c8d5e5 !important;
            box-shadow: 0 -2px 5px rgba(15,23,42,0.025);
        }}
        .expand-button {{
            border-radius: 8px !important;
            box-shadow: 0 1px 2px rgba(15,23,42,0.04);
            transition: background-color 120ms ease, transform 120ms ease;
        }}
        .expand-button:hover {{ transform: translateY(-1px); }}
</style>
        <div class="perf-table-container">
          <table id="{advisor_table_id}" class="perf-table">
        '''
        adv_html += render_grouped_table_header(visible_cols, header_styles=header_styles)
        adv_html += '<tbody>'

        for _, r in advisor_summary.iterrows():
            adv_display = str(r["SALES EXECUTIVE"])
            adv_tooltips_local = raw_tooltips.get(adv_display, {})
            adv_html += "<tr>"
            for c in visible_cols:
                if c == "SALES EXECUTIVE":
                    name = escape(str(r[c]))
                    lname = name.strip().lower()
                    tags_html = ""
                    if lname in NEW_ADVISORS_SET:
                        tags_html += '<span class="tag new">New</span>'
                    if lname in CS_ADVISORS_SET:
                        tags_html += '<span class="tag cs">Customer Service</span>'
                    if lname in LEFT_ADVISORS_SET:
                        tags_html += '<span class="tag left">Left</span>'
                    adv_html += f"<td data-sort=\"{escape(name)}\">{name}{tags_html}</td>"
                elif c == "TOTAL PRESENT":
                    val = float(r.get("TOTAL PRESENT", 0.0) or 0.0)
                    if val <= 0:
                        formatted = "-"
                    elif abs(val - round(val)) < 1e-9:
                        formatted = f"{int(round(val)):,}"
                    else:
                        formatted = f"{val:.1f}"
                    adv_html += f'<td data-sort="{val:.6f}">{formatted}</td>'
                elif c == "SPD":
                    val = float(r.get("SPD", 0.0) or 0.0)
                    formatted = "-" if val <= 0 else f"{val:.2f}"
                    adv_html += f'<td data-sort="{val:.6f}">{formatted}</td>'
                elif c == "QA Pass Rate %":
                    val = float(r["QA Pass Rate % Val"])
                    raw_text = adv_tooltips_local.get("QA APPROVED", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_qa_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_qa_pill(val)}</td>'
                elif c == "Welcome Done %":
                    val = float(r["Welcome Done % Val"])
                    raw_text = adv_tooltips_local.get("WELCOME DONE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_welcome_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_welcome_pill(val)}</td>'
                elif c == "Live Conversion %":
                    val = float(r["Live Conversion % Val"])
                    raw_text = adv_tooltips_local.get("LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_live_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_live_pill(val)}</td>'
                elif c == "PROJECTED LIVE":
                    val = int(r.get("PROJECTED LIVE", 0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val}" title="{tooltip_html}" style="cursor:help;">{val:,}</td>'
                    else:
                        adv_html += f'<td data-sort="{val}">{val:,}</td>'
                elif c == "Projected Live %":
                    val = float(r.get("Projected Live % Val", 0.0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    pill_html = render_live_pill(val)
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{pill_html}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{pill_html}</td>'
                else:
                    val = r.get(c)
                    raw_text = adv_tooltips_local.get(c, "")
                    if isinstance(val, (int, np.integer)):
                        formatted_val = "-" if int(val) == 0 else f"{int(val):,}"
                        if raw_text and int(val) != 0:
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{int(val)}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{int(val)}">{formatted_val}</td>'
                    else:
                        formatted_val = "-" if (val == 0 or pd.isna(val)) else escape(str(val))
                        if raw_text and str(val) not in ("0", "-", ""):
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{escape(str(val))}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{escape(str(val))}">{formatted_val}</td>'
            adv_html += "</tr>"

        # totals row
        adv_html += '<tr class="totals-row">'
        for c in visible_cols:
            if c == "SALES EXECUTIVE":
                adv_html += "<td data-sort='Total'>Total</td>"
            elif c == "TOTAL PRESENT":
                if total_present <= 0:
                    formatted = "-"
                elif abs(total_present - round(total_present)) < 1e-9:
                    formatted = f"{int(round(total_present)):,}"
                else:
                    formatted = f"{total_present:.1f}"
                adv_html += f'<td data-sort="{total_present:.6f}">{formatted}</td>'
            elif c == "SPD":
                formatted = "-" if total_spd <= 0 else f"{total_spd:.2f}"
                adv_html += f'<td data-sort="{total_spd:.6f}">{formatted}</td>'
            elif c == "QA Pass Rate %":
                adv_html += f'<td data-sort="{total_qa_pass_pct:.6f}">' + f'{render_qa_pill(total_qa_pass_pct)}</td>'
            elif c == "Welcome Done %":
                adv_html += f'<td data-sort="{total_welcome_pct:.6f}">' + f'{render_welcome_pill(total_welcome_pct)}</td>'
            elif c == "Live Conversion %":
                adv_html += f'<td data-sort="{total_live_pct:.6f}">' + f'{render_live_pill(total_live_pct)}</td>'
            elif c == "PROJECTED LIVE":
                tot_proj = int(round(
                    advisor_summary["PROJECTED LIVE"].sum()
                ))
                tooltip_text = totals_tooltips.get("PROJECTED LIVE", "")
                if tooltip_text and tot_proj != 0:
                    tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                    adv_html += f'<td data-sort="{tot_proj}" title="{tooltip_html}" style="cursor:help;">{tot_proj:,}</td>'
                else:
                    adv_html += f'<td data-sort="{tot_proj}">{tot_proj:,}</td>'
            elif c == "Projected Live %":
                tot_proj_pct = ( (advisor_summary["PROJECTED LIVE"].sum() / totals_series.get("APPLICATIONS", 1)) * 100 ) if totals_series.get("APPLICATIONS",0) > 0 else 0.0
                adv_html += f'<td data-sort="{tot_proj_pct:.6f}">'+f'{render_live_pill(tot_proj_pct)}</td>'
            else:
                if c in numeric_cols:
                    tot_val = int(totals_series.get(c, 0))
                    formatted = "-" if tot_val == 0 else f"{tot_val:,}"
                    tooltip_text = totals_tooltips.get(c, "")
                    if tooltip_text and tot_val != 0:
                        tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{tot_val}" title="{tooltip_html}" style="cursor:help;">{formatted}</td>'
                    else:
                        adv_html += f'<td data-sort="{tot_val}">{formatted}</td>'
                else:
                    adv_html += "<td data-sort='-'>-</td>"
        adv_html += "</tr>"

        adv_html += "</tbody></table></div>"

        # Sorting JS for advisor table; keeps totals-row at bottom
        adv_html += f"""
        <script>
        (function() {{
          function makeSortable(tableId) {{
            const table = document.getElementById(tableId);
            if(!table) return;
            const tbody = table.tBodies[0];
            const headers = table.querySelectorAll('thead tr.column-header-row th[data-col-index]');
            headers.forEach((th) => {{
              const index = Number(th.getAttribute('data-col-index'));
              if (!Number.isFinite(index)) return;
              th.addEventListener('click', () => {{
                const current = th.getAttribute('data-order') || 'desc';
                const newOrder = current === 'asc' ? 'desc' : 'asc';
                headers.forEach(h => h.removeAttribute('data-order'));
                th.setAttribute('data-order', newOrder);
                const rows = Array.from(tbody.querySelectorAll('tr')).filter(r => !r.classList.contains('totals-row'));
                rows.sort((a,b) => {{
                  const aCell = a.children[index];
                  const bCell = b.children[index];
                  const aVal = aCell ? (aCell.getAttribute('data-sort') || aCell.innerText) : '';
                  const bVal = bCell ? (bCell.getAttribute('data-sort') || bCell.innerText) : '';
                  const aNum = parseFloat(aVal.toString().replace(/,/g,'')); 
                  const bNum = parseFloat(bVal.toString().replace(/,/g,''));
                  if(!isNaN(aNum) && !isNaN(bNum)) {{
                    return newOrder === 'asc' ? aNum - bNum : bNum - aNum;
                  }}
                  return newOrder === 'asc' ? aVal.toString().localeCompare(bVal.toString()) : bVal.toString().localeCompare(aVal.toString());
                }});
                rows.forEach(r => tbody.appendChild(r));
                const totals = tbody.querySelector('tr.totals-row');
                if(totals) tbody.appendChild(totals);
              }});
            }});
          }}
          makeSortable("{advisor_table_id}");
        }})();
        </script>
        """
        if performance_table_view == "Concise outcome view":
            compact_perf_html, compact_perf_height = render_compact_performance_table_html(
                master_df,
                "Advisor",
                advisor_summary["SALES EXECUTIVE"].tolist(),
                "advisor-compact-outcome-table",
                legacy_portal_df=portal_perf_df,
                legacy_portal_entity_column="_AdvisorKey",
                colour_mode=sales_exec_colour_mode,
            )
            components.html(compact_perf_html, height=compact_perf_height, scrolling=False)
        else:
            components.html(adv_html, height=advisor_table_height, scrolling=False)
elif selected_performance_table == "👥 Sales Executive Performance Breakdown":
    st.info("No sales records available for the selected date or month filter.")


# ==========================================================
# 🧪 QUALITY OFFICER PERFORMANCE (same performance layout and KPI calculations)
# Add PROJECTED LIVE and Projected Live % to performance summary
# ==========================================================
if selected_performance_table == "🧪 Quality Officer Performance":
    render_section_heading("QUALITY TEAM", "Quality Officer Performance", "Compare QA approvals and QA workload alongside welcome, provisioning, and later-stage outcomes.")

if selected_performance_table == "🧪 Quality Officer Performance" and "Quality Officer" in master_df.columns and not master_df.empty:
    advisor_summary = (
        performance_source_df.groupby("Quality Officer", dropna=False)
            .agg(
                Applications=("Quality Officer", "count"),
                QA_Rate_Denominator=("_QA_Rate_Denominator", "sum"),
                Conversion_Rate_Denominator=("_Conversion_Rate_Denominator", "sum"),
                QA_Approved=("Quality Status Clean", lambda x: (x == "Approved").sum()),
                QA_Rework=("Quality Status Clean", lambda x: (x == "Rework").sum()),
                QA_Cancelled=("Quality Status Clean", lambda x: (x == "Cancelled").sum()),
                QA_Pending=("Quality Status Clean", lambda x: (x == "Pending").sum()),
                Inbound_Cancelled=("Inbound Cancelled", lambda x: x.fillna(False).astype(bool).sum()),
                Welcome_Done=("Welcome Status Clean", lambda x: (x == "Done").sum()),
                Welcome_Cancelled=("Welcome Status Clean", lambda x: (x == "Cancelled").sum()),
                Welcome_Pending=("Welcome Status Clean", lambda x: (x == "Pending").sum()),
                Provisioning_Completed=("Provisioning Status Clean", lambda x: (x == "Completed").sum()),
                Provisioning_Pending=("Provisioning Status Clean", lambda x: (x == "Pending").sum()),
                Provisioning_Cancelled=("Provisioning Status Clean", lambda x: (x == "Cancelled").sum()),
                Committed=("Portal Status Clean", lambda x: (x == "Committed").sum()),
                Live=("Portal Status Clean", lambda x: (x == "Live").sum()),
                Live_Cancelled=("Portal Status Clean", lambda x: (x == "Cancelled").sum()),
            )
            .reset_index()
    )

    if advisor_summary.empty:
        st.info("No sales records match the selected tag filters.")
    else:
        advisor_summary["QA Pass Rate % Val"] = (
            advisor_summary["QA_Approved"]
            / advisor_summary["QA_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Welcome Done % Val"] = (
            advisor_summary["Welcome_Done"]
            / (advisor_summary["Welcome_Done"] + advisor_summary["Welcome_Cancelled"]).replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Live Conversion % Val"] = (
            advisor_summary["Live"]
            / advisor_summary["Conversion_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)

        advisor_summary["PROJECTED LIVE"] = (
            advisor_summary["Live"]
            + advisor_summary["Committed"] * committed_frac
            + advisor_summary["Welcome_Pending"] * welcome_pending_frac
            + advisor_summary["QA_Pending"] * quality_pending_frac
        ).round().astype(int)

        advisor_summary["Projected Live % Val"] = (
            (advisor_summary["PROJECTED LIVE"] / advisor_summary["Applications"].replace(0, np.nan)) * 100
        ).fillna(0.0)

        # 4. Rename columns to match display standards
        advisor_summary = advisor_summary.rename(columns={
            "Quality Officer": "Quality Officer",
            "Applications": "APPLICATIONS",
            "QA_Approved": "QA APPROVED",
            "QA_Rework": "QA REWORK (LEGACY)",
            "QA_Cancelled": "QA CANCELLED",
            "QA_Pending": "QA PENDING",
            "Inbound_Cancelled": "INBOUND CANCELLED",
            "Welcome_Done": "WELCOME DONE",
            "Welcome_Cancelled": "WELCOME CANCELLED",
            "Welcome_Pending": "WELCOME PENDING",
            "Provisioning_Completed": "PROVISIONING COMPLETED",
            "Provisioning_Pending": "PROVISIONING PENDING",
            "Provisioning_Cancelled": "PROVISIONING CANCELLED",
            "Committed": "COMMITTED REM.",
            "Live": "LIVE",
            "Live_Cancelled": "LIVE CANCELLED",
        })

        advisor_summary["Quality Officer"] = advisor_summary["Quality Officer"].replace("", "Unassigned").fillna("Unassigned")
        advisor_summary = advisor_summary.sort_values(by="APPLICATIONS", ascending=False)

        # Build per-advisor raw breakdown tooltips once (use master_df as source)
        advisor_tooltip_mapping = {
            "QA APPROVED": ("Quality Status", "Quality Status Clean", "Approved"),
            "QA REWORK (LEGACY)": ("Quality Status", "Quality Status Clean", "Rework"),
            "QA CANCELLED": ("Quality Status", "Quality Status Clean", "Cancelled"),
            "QA PENDING": ("Quality Status", "Quality Status Clean", "Pending"),
            "INBOUND CANCELLED": ("Inbound Status", "Inbound Status Clean", "Inbound Cancelled"),
            "WELCOME DONE": ("Welcome Status", "Welcome Status Clean", "Done"),
            "WELCOME CANCELLED": ("Welcome Status", "Welcome Status Clean", "Cancelled"),
            "WELCOME PENDING": ("Welcome Status", "Welcome Status Clean", "Pending"),
            "PROVISIONING COMPLETED": ("Provisioning Status", "Provisioning Status Clean", "Completed"),
            "PROVISIONING PENDING": ("Provisioning Status", "Provisioning Status Clean", "Pending"),
            "PROVISIONING CANCELLED": ("Provisioning Status", "Provisioning Status Clean", "Cancelled"),
            "COMMITTED REM.": ("Portal Status", "Portal Status Clean", "Committed"),
            "LIVE": ("Portal Status", "Portal Status Clean", "Live"),
            "LIVE CANCELLED": ("Portal Status", "Portal Status Clean", "Cancelled"),
        }

        raw_tooltips = {}
        # Pre-normalize advisor column in master_df for matching
        master_df["_advisor_norm"] = master_df["Quality Officer"].fillna("").astype(str).str.strip().str.lower()
        for _, r in advisor_summary.iterrows():
            adv_display = str(r["Quality Officer"])
            adv_norm = adv_display.strip().lower()
            subset = master_df[master_df["_advisor_norm"] == adv_norm]
            adv_tooltips = {}
            for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
                adv_tooltips[k] = format_raw_breakdown(subset, raw_col, clean_col, target_val)
            # Add projection tooltip for this advisor
            adv_proj_tooltip = (
                f"Formula: Live + ({committed_pct_input}% × Committed) + "
                f"({welcome_pending_pct_input}% × Welcome Pending) + ({quality_pending_pct_input}% × QA Pending)\n"
                f"Components:\nLive: {int(r.get('LIVE',0))}\nCommitted: {int(r.get('COMMITTED REM.',0))}\n"
                f"Welcome Pending: {int(r.get('WELCOME PENDING',0))}\nQA Pending: {int(r.get('QA PENDING',0))}\n"
                f"Projected (rounded): {int(r.get('PROJECTED LIVE',0))}"
            )
            adv_tooltips["PROJECTED LIVE"] = adv_proj_tooltip
            raw_tooltips[adv_display] = adv_tooltips
        # drop the helper column
        master_df.drop(columns=["_advisor_norm"], inplace=True, errors=True)

        numeric_cols = {
            "APPLICATIONS", "QA APPROVED", "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED",
            "WELCOME DONE", "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "LIVE CANCELLED", "PROJECTED LIVE"
        }

        base_col_order = [
            "Quality Officer", "APPLICATIONS", "QA APPROVED", "QA Pass Rate %",
            "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED", "WELCOME DONE", "Welcome Done %",
            "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "Live Conversion %", "LIVE CANCELLED", "PROJECTED LIVE", "Projected Live %"
        ]

        visible_cols = ["Quality Officer"]
        for col in base_col_order[1:]:
            if col in numeric_cols:
                if (advisor_summary.get(col, pd.Series(dtype=int)) > 0).any():
                    visible_cols.append(col)
            elif col == "QA Pass Rate %":
                if "QA APPROVED" in visible_cols:
                    visible_cols.append(col)
            elif col == "Welcome Done %":
                if "WELCOME DONE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Live Conversion %":
                if "LIVE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Projected Live %":
                if "PROJECTED LIVE" in visible_cols:
                    visible_cols.append(col)

        def render_qa_pill(v):
            if v >= 75.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5; color:#047857; border:1px solid #a7f3d0; border-radius:8px; padding:3px 12px; font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_welcome_pill(v):
            if v >= 61.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_live_pill(v):
            if v >= 41.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 21.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        header_styles = {
            "Quality Officer": "background-color:#f1f5f9;color:#334155;",
            "APPLICATIONS": "background-color:#eff6ff;color:#1e40af;",
            "QA APPROVED": "background-color:#f0fdf4;color:#15803d;",
            "QA Pass Rate %": "background-color:#f0fdf4;color:#15803d;",
            "QA REWORK (LEGACY)": "background-color:#fefce8;color:#a16207;",
            "QA CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "QA PENDING": "background-color:#fff7ed;color:#c2410c;",
            "INBOUND CANCELLED": "background-color:#fff7ed;color:#7c2d12;",
            "WELCOME DONE": "background-color:#f0fdf4;color:#15803d;",
            "Welcome Done %": "background-color:#f0fdf4;color:#15803d;",
            "WELCOME CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "WELCOME PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING COMPLETED": "background-color:#f0fdf4;color:#15803d;",
            "PROVISIONING PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "COMMITTED REM.": "background-color:#fff7ed;color:#c2410c;",
            "LIVE": "background-color:#f0fdfa;color:#0f766e;",
            "LIVE CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "PROJECTED LIVE": "background-color:#eef2ff;color:#3730a3;",
            "Projected Live %": "background-color:#eef2ff;color:#3730a3;",
            "Live Conversion %": "background-color:#f0fdfa;color:#0f766e;",
        }

        # Compute totals across visible advisors for numeric columns
        totals_series = advisor_summary[[c for c in advisor_summary.columns if c in numeric_cols]].sum(numeric_only=True)
        total_apps = int(totals_series.get("APPLICATIONS", 0))
        total_qa_approved = int(totals_series.get("QA APPROVED", 0))
        total_welcome_done = int(totals_series.get("WELCOME DONE", 0))
        total_welcome_cancelled = int(totals_series.get("WELCOME CANCELLED", 0))
        total_live = int(totals_series.get("LIVE", 0))

        # totals percentages (overall)
        total_qa_rate_denominator = float(advisor_summary.get("QA_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_conversion_rate_denominator = float(advisor_summary.get("Conversion_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_qa_pass_pct = (
            total_qa_approved / total_qa_rate_denominator * 100
            if total_qa_rate_denominator > 0 else 0.0
        )
        total_welcome_denominator = total_welcome_done + total_welcome_cancelled
        total_welcome_pct = (
            total_welcome_done / total_welcome_denominator * 100
            if total_welcome_denominator > 0 else 0.0
        )
        total_live_pct = (
            total_live / total_conversion_rate_denominator * 100
            if total_conversion_rate_denominator > 0 else 0.0
        )

        # totals tooltips using filtered master_df
        totals_tooltips = {}
        for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
            totals_tooltips[k] = format_raw_breakdown(master_df, raw_col, clean_col, target_val)
        # totals projection tooltip
        totals_tooltips["PROJECTED LIVE"] = (
            f"Aggregate projection using weights: {committed_pct_input}% committed, "
            f"{welcome_pending_pct_input}% welcome pending, {quality_pending_pct_input}% quality pending"
        )

        # Build advisor HTML table (use components.html to allow JS)
        advisor_table_id = "quality-officer-perf-table"
        advisor_table_height = min(900, max(270, 132 + len(advisor_summary) * 45))
        adv_html = f'''
        <style>
          .perf-table-container {{
            width:100%;
            border:1px solid #dbe5f0;
            border-radius:14px;
            box-shadow: 0 8px 24px rgba(15,23,42,0.055);
            margin-bottom:16px;
            max-height:{advisor_table_height}px;
            overflow:auto;
          }}
          table.perf-table {{
            width:100%;
            border-collapse:collapse;
            font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial;
            font-size:0.88rem;
            background:#fff;
          }}
          table.perf-table th {{
            padding:10px 12px;
            font-weight:800;
            font-size:0.78rem;
            text-transform:uppercase;
            border-bottom:2px solid #e2e8f0;
            position:sticky;
            top:0;
            z-index:5;
            background:#fff;
            cursor:pointer;
          }}
          table.perf-table td {{
            padding:8px 12px;
            border-bottom:1px solid #f1f5f9;
          }}
          table.perf-table td:first-child {{
            text-align:left;
            font-weight:700;
            color:#0f172a;
          }}
          .tag{{padding:2px 6px;border-radius:6px;font-weight:700;margin-left:6px;font-size:0.68rem;display:inline-block;vertical-align:middle;}}
          .new{{background:#ede9fe;color:#6d28d9;}} .cs{{background:#e0f2fe;color:#0369a1;}} .left{{background:#fee2e2;color:#991b1b;}}
          .totals-row{{font-weight:800;background-color:#f8fafc;}}
          table.perf-table thead tr.group-header-row th.metric-group {{
            position:sticky;top:0;z-index:8;cursor:default!important;text-align:center;white-space:nowrap;
            color:#fff!important;font-size:.67rem;letter-spacing:.11em;font-weight:850;
            padding:10px 12px;border-right:1px solid rgba(255,255,255,.12);height:38px;
          }}
          table.perf-table th.metric-group-team-member, table.perf-table th.metric-group-overview {{background:#334155!important;color:#fff!important;}}
          table.perf-table th.metric-group-activity {{background:#1d4ed8!important;color:#fff!important;}}
          table.perf-table th.metric-group-quality {{background:#047857!important;color:#fff!important;}}
          table.perf-table th.metric-group-inbound {{background:#9a3412!important;color:#fff!important;}}
          table.perf-table th.metric-group-welcome {{background:#6d28d9!important;color:#fff!important;}}
          table.perf-table th.metric-group-committed-live {{background:#0f766e!important;color:#fff!important;}}
          table.perf-table th.metric-group-forecast {{background:#4338ca!important;color:#fff!important;}}
          table.perf-table thead tr.column-header-row th[data-col-index] {{top:38px;z-index:7;cursor:pointer;}}
          table.perf-table thead tr.column-header-row th[data-col-index]:hover {{filter:brightness(.97);}}
        
        /* Shared table polish: softer surfaces, readable spacing and interaction cues */
        .monthly-kpi-table-container, .perf-table-container {{
            border: 1px solid #dbe5f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.055) !important;
            scrollbar-color: #cbd5e1 #f8fafc;
            scrollbar-width: thin;
        }}
        .monthly-kpi-table, table.perf-table {{
            color: #1e293b;
            font-variant-numeric: tabular-nums;
        }}
        .monthly-kpi-table th, table.perf-table th {{
            padding-top: 12px !important;
            padding-bottom: 12px !important;
            letter-spacing: 0.045em;
            border-bottom: 1px solid #d8e2ee !important;
            box-shadow: 0 2px 3px rgba(15,23,42,0.025);
        }}
        .monthly-kpi-table td, table.perf-table td {{
            padding-top: 10px;
            padding-bottom: 10px;
            border-bottom-color: #edf1f7 !important;
            transition: background-color 120ms ease;
        }}
        .monthly-kpi-table tr.month-row:hover td,
        .monthly-kpi-table tr.daily-row:hover td,
        table.perf-table tbody tr:not(.totals-row):hover td {{
            background-color: #eff6ff;
        }}
        .monthly-kpi-table tr.totals-row td,
        table.perf-table tr.totals-row td {{
            font-weight: 800;
            border-top: 2px solid #c8d5e5 !important;
            box-shadow: 0 -2px 5px rgba(15,23,42,0.025);
        }}
        .expand-button {{
            border-radius: 8px !important;
            box-shadow: 0 1px 2px rgba(15,23,42,0.04);
            transition: background-color 120ms ease, transform 120ms ease;
        }}
        .expand-button:hover {{ transform: translateY(-1px); }}
</style>
        <div class="perf-table-container">
          <table id="{advisor_table_id}" class="perf-table">
        '''
        adv_html += render_grouped_table_header(visible_cols, header_styles=header_styles)
        adv_html += '<tbody>'

        for _, r in advisor_summary.iterrows():
            adv_display = str(r["Quality Officer"])
            adv_tooltips_local = raw_tooltips.get(adv_display, {})
            adv_html += "<tr>"
            for c in visible_cols:
                if c == "Quality Officer":
                    name = escape(str(r[c]))
                    lname = name.strip().lower()
                    tags_html = ""
                    adv_html += f"<td data-sort=\"{escape(name)}\">{name}{tags_html}</td>"
                elif c == "QA Pass Rate %":
                    val = float(r["QA Pass Rate % Val"])
                    raw_text = adv_tooltips_local.get("QA APPROVED", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_qa_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_qa_pill(val)}</td>'
                elif c == "Welcome Done %":
                    val = float(r["Welcome Done % Val"])
                    raw_text = adv_tooltips_local.get("WELCOME DONE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_welcome_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_welcome_pill(val)}</td>'
                elif c == "Live Conversion %":
                    val = float(r["Live Conversion % Val"])
                    raw_text = adv_tooltips_local.get("LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_live_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_live_pill(val)}</td>'
                elif c == "PROJECTED LIVE":
                    val = int(r.get("PROJECTED LIVE", 0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val}" title="{tooltip_html}" style="cursor:help;">{val:,}</td>'
                    else:
                        adv_html += f'<td data-sort="{val}">{val:,}</td>'
                elif c == "Projected Live %":
                    val = float(r.get("Projected Live % Val", 0.0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    pill_html = render_live_pill(val)
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{pill_html}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{pill_html}</td>'
                else:
                    val = r.get(c)
                    raw_text = adv_tooltips_local.get(c, "")
                    if isinstance(val, (int, np.integer)):
                        formatted_val = "-" if int(val) == 0 else f"{int(val):,}"
                        if raw_text and int(val) != 0:
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{int(val)}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{int(val)}">{formatted_val}</td>'
                    else:
                        formatted_val = "-" if (val == 0 or pd.isna(val)) else escape(str(val))
                        if raw_text and str(val) not in ("0", "-", ""):
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{escape(str(val))}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{escape(str(val))}">{formatted_val}</td>'
            adv_html += "</tr>"

        # totals row
        adv_html += '<tr class="totals-row">'
        for c in visible_cols:
            if c == "Quality Officer":
                adv_html += "<td data-sort='Total'>Total</td>"
            elif c == "QA Pass Rate %":
                adv_html += f'<td data-sort="{total_qa_pass_pct:.6f}">' + f'{render_qa_pill(total_qa_pass_pct)}</td>'
            elif c == "Welcome Done %":
                adv_html += f'<td data-sort="{total_welcome_pct:.6f}">' + f'{render_welcome_pill(total_welcome_pct)}</td>'
            elif c == "Live Conversion %":
                adv_html += f'<td data-sort="{total_live_pct:.6f}">' + f'{render_live_pill(total_live_pct)}</td>'
            elif c == "PROJECTED LIVE":
                tot_proj = int(round(
                    advisor_summary["PROJECTED LIVE"].sum()
                ))
                tooltip_text = totals_tooltips.get("PROJECTED LIVE", "")
                if tooltip_text and tot_proj != 0:
                    tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                    adv_html += f'<td data-sort="{tot_proj}" title="{tooltip_html}" style="cursor:help;">{tot_proj:,}</td>'
                else:
                    adv_html += f'<td data-sort="{tot_proj}">{tot_proj:,}</td>'
            elif c == "Projected Live %":
                tot_proj_pct = ( (advisor_summary["PROJECTED LIVE"].sum() / totals_series.get("APPLICATIONS", 1)) * 100 ) if totals_series.get("APPLICATIONS",0) > 0 else 0.0
                adv_html += f'<td data-sort="{tot_proj_pct:.6f}">'+f'{render_live_pill(tot_proj_pct)}</td>'
            else:
                if c in numeric_cols:
                    tot_val = int(totals_series.get(c, 0))
                    formatted = "-" if tot_val == 0 else f"{tot_val:,}"
                    tooltip_text = totals_tooltips.get(c, "")
                    if tooltip_text and tot_val != 0:
                        tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{tot_val}" title="{tooltip_html}" style="cursor:help;">{formatted}</td>'
                    else:
                        adv_html += f'<td data-sort="{tot_val}">{formatted}</td>'
                else:
                    adv_html += "<td data-sort='-'>-</td>"
        adv_html += "</tr>"

        adv_html += "</tbody></table></div>"

        # Sorting JS for advisor table; keeps totals-row at bottom
        adv_html += f"""
        <script>
        (function() {{
          function makeSortable(tableId) {{
            const table = document.getElementById(tableId);
            if(!table) return;
            const tbody = table.tBodies[0];
            const headers = table.querySelectorAll('thead tr.column-header-row th[data-col-index]');
            headers.forEach((th) => {{
              const index = Number(th.getAttribute('data-col-index'));
              if (!Number.isFinite(index)) return;
              th.addEventListener('click', () => {{
                const current = th.getAttribute('data-order') || 'desc';
                const newOrder = current === 'asc' ? 'desc' : 'asc';
                headers.forEach(h => h.removeAttribute('data-order'));
                th.setAttribute('data-order', newOrder);
                const rows = Array.from(tbody.querySelectorAll('tr')).filter(r => !r.classList.contains('totals-row'));
                rows.sort((a,b) => {{
                  const aCell = a.children[index];
                  const bCell = b.children[index];
                  const aVal = aCell ? (aCell.getAttribute('data-sort') || aCell.innerText) : '';
                  const bVal = bCell ? (bCell.getAttribute('data-sort') || bCell.innerText) : '';
                  const aNum = parseFloat(aVal.toString().replace(/,/g,'')); 
                  const bNum = parseFloat(bVal.toString().replace(/,/g,''));
                  if(!isNaN(aNum) && !isNaN(bNum)) {{
                    return newOrder === 'asc' ? aNum - bNum : bNum - aNum;
                  }}
                  return newOrder === 'asc' ? aVal.toString().localeCompare(bVal.toString()) : bVal.toString().localeCompare(aVal.toString());
                }});
                rows.forEach(r => tbody.appendChild(r));
                const totals = tbody.querySelector('tr.totals-row');
                if(totals) tbody.appendChild(totals);
              }});
            }});
          }}
          makeSortable("{advisor_table_id}");
        }})();
        </script>
        """
        if performance_table_view == "Concise outcome view":
            compact_perf_html, compact_perf_height = render_compact_performance_table_html(
                master_df,
                "Quality Officer",
                advisor_summary["Quality Officer"].tolist(),
                "quality-compact-outcome-table",
                legacy_portal_df=performance_source_df,
                legacy_portal_entity_column="Quality Officer",
            )
            components.html(compact_perf_html, height=compact_perf_height, scrolling=False)
        else:
            components.html(adv_html, height=advisor_table_height, scrolling=False)
elif selected_performance_table == "🧪 Quality Officer Performance":
    st.info("No sales records available for the selected date or month filter.")


# ==========================================================
# 📞 WELCOME CALLER PERFORMANCE (same performance layout and KPI calculations)
# Add PROJECTED LIVE and Projected Live % to performance summary
# ==========================================================
if selected_performance_table == "📞 Welcome Caller Performance":
    render_section_heading("WELCOME TEAM", "Welcome Caller Performance", "Compare welcome completion, provisioning, and conversion outcomes by caller.")

if selected_performance_table == "📞 Welcome Caller Performance" and "Welcome Call By" in master_df.columns and not master_df.empty:
    advisor_summary = (
        performance_source_df.groupby("Welcome Call By", dropna=False)
            .agg(
                Applications=("Welcome Call By", "count"),
                QA_Rate_Denominator=("_QA_Rate_Denominator", "sum"),
                Conversion_Rate_Denominator=("_Conversion_Rate_Denominator", "sum"),
                QA_Approved=("Quality Status Clean", lambda x: (x == "Approved").sum()),
                QA_Rework=("Quality Status Clean", lambda x: (x == "Rework").sum()),
                QA_Cancelled=("Quality Status Clean", lambda x: (x == "Cancelled").sum()),
                QA_Pending=("Quality Status Clean", lambda x: (x == "Pending").sum()),
                Inbound_Cancelled=("Inbound Cancelled", lambda x: x.fillna(False).astype(bool).sum()),
                Welcome_Done=("Welcome Status Clean", lambda x: (x == "Done").sum()),
                Welcome_Cancelled=("Welcome Status Clean", lambda x: (x == "Cancelled").sum()),
                Welcome_Pending=("Welcome Status Clean", lambda x: (x == "Pending").sum()),
                Provisioning_Completed=("Provisioning Status Clean", lambda x: (x == "Completed").sum()),
                Provisioning_Pending=("Provisioning Status Clean", lambda x: (x == "Pending").sum()),
                Provisioning_Cancelled=("Provisioning Status Clean", lambda x: (x == "Cancelled").sum()),
                Committed=("Portal Status Clean", lambda x: (x == "Committed").sum()),
                Live=("Portal Status Clean", lambda x: (x == "Live").sum()),
                Live_Cancelled=("Portal Status Clean", lambda x: (x == "Cancelled").sum()),
            )
            .reset_index()
    )

    if advisor_summary.empty:
        st.info("No sales records match the selected tag filters.")
    else:
        advisor_summary["QA Pass Rate % Val"] = (
            advisor_summary["QA_Approved"]
            / advisor_summary["QA_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Welcome Done % Val"] = (
            advisor_summary["Welcome_Done"]
            / (advisor_summary["Welcome_Done"] + advisor_summary["Welcome_Cancelled"]).replace(0, np.nan)
            * 100
        ).fillna(0.0)
        advisor_summary["Live Conversion % Val"] = (
            advisor_summary["Live"]
            / advisor_summary["Conversion_Rate_Denominator"].replace(0, np.nan)
            * 100
        ).fillna(0.0)

        advisor_summary["PROJECTED LIVE"] = (
            advisor_summary["Live"]
            + advisor_summary["Committed"] * committed_frac
            + advisor_summary["Welcome_Pending"] * welcome_pending_frac
            + advisor_summary["QA_Pending"] * quality_pending_frac
        ).round().astype(int)

        advisor_summary["Projected Live % Val"] = (
            (advisor_summary["PROJECTED LIVE"] / advisor_summary["Applications"].replace(0, np.nan)) * 100
        ).fillna(0.0)

        # 4. Rename columns to match display standards
        advisor_summary = advisor_summary.rename(columns={
            "Welcome Call By": "Welcome Call By",
            "Applications": "APPLICATIONS",
            "QA_Approved": "QA APPROVED",
            "QA_Rework": "QA REWORK (LEGACY)",
            "QA_Cancelled": "QA CANCELLED",
            "QA_Pending": "QA PENDING",
            "Inbound_Cancelled": "INBOUND CANCELLED",
            "Welcome_Done": "WELCOME DONE",
            "Welcome_Cancelled": "WELCOME CANCELLED",
            "Welcome_Pending": "WELCOME PENDING",
            "Provisioning_Completed": "PROVISIONING COMPLETED",
            "Provisioning_Pending": "PROVISIONING PENDING",
            "Provisioning_Cancelled": "PROVISIONING CANCELLED",
            "Committed": "COMMITTED REM.",
            "Live": "LIVE",
            "Live_Cancelled": "LIVE CANCELLED",
        })

        advisor_summary["Welcome Call By"] = advisor_summary["Welcome Call By"].replace("", "Unassigned").fillna("Unassigned")
        advisor_summary = advisor_summary.sort_values(by="APPLICATIONS", ascending=False)

        # Build per-advisor raw breakdown tooltips once (use master_df as source)
        advisor_tooltip_mapping = {
            "QA APPROVED": ("Quality Status", "Quality Status Clean", "Approved"),
            "QA REWORK (LEGACY)": ("Quality Status", "Quality Status Clean", "Rework"),
            "QA CANCELLED": ("Quality Status", "Quality Status Clean", "Cancelled"),
            "QA PENDING": ("Quality Status", "Quality Status Clean", "Pending"),
            "INBOUND CANCELLED": ("Inbound Status", "Inbound Status Clean", "Inbound Cancelled"),
            "WELCOME DONE": ("Welcome Status", "Welcome Status Clean", "Done"),
            "WELCOME CANCELLED": ("Welcome Status", "Welcome Status Clean", "Cancelled"),
            "WELCOME PENDING": ("Welcome Status", "Welcome Status Clean", "Pending"),
            "PROVISIONING COMPLETED": ("Provisioning Status", "Provisioning Status Clean", "Completed"),
            "PROVISIONING PENDING": ("Provisioning Status", "Provisioning Status Clean", "Pending"),
            "PROVISIONING CANCELLED": ("Provisioning Status", "Provisioning Status Clean", "Cancelled"),
            "COMMITTED REM.": ("Portal Status", "Portal Status Clean", "Committed"),
            "LIVE": ("Portal Status", "Portal Status Clean", "Live"),
            "LIVE CANCELLED": ("Portal Status", "Portal Status Clean", "Cancelled"),
        }

        raw_tooltips = {}
        # Pre-normalize advisor column in master_df for matching
        master_df["_advisor_norm"] = master_df["Welcome Call By"].fillna("").astype(str).str.strip().str.lower()
        for _, r in advisor_summary.iterrows():
            adv_display = str(r["Welcome Call By"])
            adv_norm = adv_display.strip().lower()
            subset = master_df[master_df["_advisor_norm"] == adv_norm]
            adv_tooltips = {}
            for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
                adv_tooltips[k] = format_raw_breakdown(subset, raw_col, clean_col, target_val)
            # Add projection tooltip for this advisor
            adv_proj_tooltip = (
                f"Formula: Live + ({committed_pct_input}% × Committed) + "
                f"({welcome_pending_pct_input}% × Welcome Pending) + ({quality_pending_pct_input}% × QA Pending)\n"
                f"Components:\nLive: {int(r.get('LIVE',0))}\nCommitted: {int(r.get('COMMITTED REM.',0))}\n"
                f"Welcome Pending: {int(r.get('WELCOME PENDING',0))}\nQA Pending: {int(r.get('QA PENDING',0))}\n"
                f"Projected (rounded): {int(r.get('PROJECTED LIVE',0))}"
            )
            adv_tooltips["PROJECTED LIVE"] = adv_proj_tooltip
            raw_tooltips[adv_display] = adv_tooltips
        # drop the helper column
        master_df.drop(columns=["_advisor_norm"], inplace=True, errors=True)

        numeric_cols = {
            "APPLICATIONS", "QA APPROVED", "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED",
            "WELCOME DONE", "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "LIVE CANCELLED", "PROJECTED LIVE"
        }

        base_col_order = [
            "Welcome Call By", "APPLICATIONS", "QA APPROVED", "QA Pass Rate %",
            "QA REWORK (LEGACY)", "QA CANCELLED", "QA PENDING", "INBOUND CANCELLED", "WELCOME DONE", "Welcome Done %",
            "WELCOME CANCELLED", "WELCOME PENDING",
            "PROVISIONING COMPLETED", "PROVISIONING PENDING", "PROVISIONING CANCELLED",
            "COMMITTED REM.", "LIVE", "Live Conversion %", "LIVE CANCELLED", "PROJECTED LIVE", "Projected Live %"
        ]

        visible_cols = ["Welcome Call By"]
        for col in base_col_order[1:]:
            if col in numeric_cols:
                if (advisor_summary.get(col, pd.Series(dtype=int)) > 0).any():
                    visible_cols.append(col)
            elif col == "QA Pass Rate %":
                if "QA APPROVED" in visible_cols:
                    visible_cols.append(col)
            elif col == "Welcome Done %":
                if "WELCOME DONE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Live Conversion %":
                if "LIVE" in visible_cols:
                    visible_cols.append(col)
            elif col == "Projected Live %":
                if "PROJECTED LIVE" in visible_cols:
                    visible_cols.append(col)

        def render_qa_pill(v):
            if v >= 75.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5; color:#047857; border:1px solid #a7f3d0; border-radius:8px; padding:3px 12px; font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_welcome_pill(v):
            if v >= 61.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 51.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        def render_live_pill(v):
            if v >= 41.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#d1fae5;color:#047857;border:1px solid #a7f3d0;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            if v >= 21.0:
                return f'<span data-sort="{v:.6f}" style="background-color:#fef3c7;color:#b45309;border:1px solid #fde68a;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'
            return f'<span data-sort="{v:.6f}" style="background-color:#ffe4e6;color:#be123c;border:1px solid #fecdd3;border-radius:8px;padding:3px 12px;font-weight:700;">{v:.1f}%</span>'

        header_styles = {
            "Welcome Call By": "background-color:#f1f5f9;color:#334155;",
            "APPLICATIONS": "background-color:#eff6ff;color:#1e40af;",
            "QA APPROVED": "background-color:#f0fdf4;color:#15803d;",
            "QA Pass Rate %": "background-color:#f0fdf4;color:#15803d;",
            "QA REWORK (LEGACY)": "background-color:#fefce8;color:#a16207;",
            "QA CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "QA PENDING": "background-color:#fff7ed;color:#c2410c;",
            "INBOUND CANCELLED": "background-color:#fff7ed;color:#7c2d12;",
            "WELCOME DONE": "background-color:#f0fdf4;color:#15803d;",
            "Welcome Done %": "background-color:#f0fdf4;color:#15803d;",
            "WELCOME CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "WELCOME PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING COMPLETED": "background-color:#f0fdf4;color:#15803d;",
            "PROVISIONING PENDING": "background-color:#fefce8;color:#a16207;",
            "PROVISIONING CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "COMMITTED REM.": "background-color:#fff7ed;color:#c2410c;",
            "LIVE": "background-color:#f0fdfa;color:#0f766e;",
            "LIVE CANCELLED": "background-color:#fef2f2;color:#b91c1c;",
            "PROJECTED LIVE": "background-color:#eef2ff;color:#3730a3;",
            "Projected Live %": "background-color:#eef2ff;color:#3730a3;",
            "Live Conversion %": "background-color:#f0fdfa;color:#0f766e;",
        }

        # Compute totals across visible advisors for numeric columns
        totals_series = advisor_summary[[c for c in advisor_summary.columns if c in numeric_cols]].sum(numeric_only=True)
        total_apps = int(totals_series.get("APPLICATIONS", 0))
        total_qa_approved = int(totals_series.get("QA APPROVED", 0))
        total_welcome_done = int(totals_series.get("WELCOME DONE", 0))
        total_welcome_cancelled = int(totals_series.get("WELCOME CANCELLED", 0))
        total_live = int(totals_series.get("LIVE", 0))

        # totals percentages (overall)
        total_qa_rate_denominator = float(advisor_summary.get("QA_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_conversion_rate_denominator = float(advisor_summary.get("Conversion_Rate_Denominator", pd.Series(dtype=float)).sum())
        total_qa_pass_pct = (
            total_qa_approved / total_qa_rate_denominator * 100
            if total_qa_rate_denominator > 0 else 0.0
        )
        total_welcome_denominator = total_welcome_done + total_welcome_cancelled
        total_welcome_pct = (
            total_welcome_done / total_welcome_denominator * 100
            if total_welcome_denominator > 0 else 0.0
        )
        total_live_pct = (
            total_live / total_conversion_rate_denominator * 100
            if total_conversion_rate_denominator > 0 else 0.0
        )

        # totals tooltips using filtered master_df
        totals_tooltips = {}
        for k, (raw_col, clean_col, target_val) in advisor_tooltip_mapping.items():
            totals_tooltips[k] = format_raw_breakdown(master_df, raw_col, clean_col, target_val)
        # totals projection tooltip
        totals_tooltips["PROJECTED LIVE"] = (
            f"Aggregate projection using weights: {committed_pct_input}% committed, "
            f"{welcome_pending_pct_input}% welcome pending, {quality_pending_pct_input}% quality pending"
        )

        # Build advisor HTML table (use components.html to allow JS)
        advisor_table_id = "welcome-caller-perf-table"
        advisor_table_height = min(900, max(270, 132 + len(advisor_summary) * 45))
        adv_html = f'''
        <style>
          .perf-table-container {{
            width:100%;
            border:1px solid #dbe5f0;
            border-radius:14px;
            box-shadow: 0 8px 24px rgba(15,23,42,0.055);
            margin-bottom:16px;
            max-height:{advisor_table_height}px;
            overflow:auto;
          }}
          table.perf-table {{
            width:100%;
            border-collapse:collapse;
            font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial;
            font-size:0.88rem;
            background:#fff;
          }}
          table.perf-table th {{
            padding:10px 12px;
            font-weight:800;
            font-size:0.78rem;
            text-transform:uppercase;
            border-bottom:2px solid #e2e8f0;
            position:sticky;
            top:0;
            z-index:5;
            background:#fff;
            cursor:pointer;
          }}
          table.perf-table td {{
            padding:8px 12px;
            border-bottom:1px solid #f1f5f9;
          }}
          table.perf-table td:first-child {{
            text-align:left;
            font-weight:700;
            color:#0f172a;
          }}
          .tag{{padding:2px 6px;border-radius:6px;font-weight:700;margin-left:6px;font-size:0.68rem;display:inline-block;vertical-align:middle;}}
          .new{{background:#ede9fe;color:#6d28d9;}} .cs{{background:#e0f2fe;color:#0369a1;}} .left{{background:#fee2e2;color:#991b1b;}}
          .totals-row{{font-weight:800;background-color:#f8fafc;}}
          table.perf-table thead tr.group-header-row th.metric-group {{
            position:sticky;top:0;z-index:8;cursor:default!important;text-align:center;white-space:nowrap;
            color:#fff!important;font-size:.67rem;letter-spacing:.11em;font-weight:850;
            padding:10px 12px;border-right:1px solid rgba(255,255,255,.12);height:38px;
          }}
          table.perf-table th.metric-group-team-member, table.perf-table th.metric-group-overview {{background:#334155!important;color:#fff!important;}}
          table.perf-table th.metric-group-activity {{background:#1d4ed8!important;color:#fff!important;}}
          table.perf-table th.metric-group-quality {{background:#047857!important;color:#fff!important;}}
          table.perf-table th.metric-group-inbound {{background:#9a3412!important;color:#fff!important;}}
          table.perf-table th.metric-group-welcome {{background:#6d28d9!important;color:#fff!important;}}
          table.perf-table th.metric-group-committed-live {{background:#0f766e!important;color:#fff!important;}}
          table.perf-table th.metric-group-forecast {{background:#4338ca!important;color:#fff!important;}}
          table.perf-table thead tr.column-header-row th[data-col-index] {{top:38px;z-index:7;cursor:pointer;}}
          table.perf-table thead tr.column-header-row th[data-col-index]:hover {{filter:brightness(.97);}}
        
        /* Shared table polish: softer surfaces, readable spacing and interaction cues */
        .monthly-kpi-table-container, .perf-table-container {{
            border: 1px solid #dbe5f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.055) !important;
            scrollbar-color: #cbd5e1 #f8fafc;
            scrollbar-width: thin;
        }}
        .monthly-kpi-table, table.perf-table {{
            color: #1e293b;
            font-variant-numeric: tabular-nums;
        }}
        .monthly-kpi-table th, table.perf-table th {{
            padding-top: 12px !important;
            padding-bottom: 12px !important;
            letter-spacing: 0.045em;
            border-bottom: 1px solid #d8e2ee !important;
            box-shadow: 0 2px 3px rgba(15,23,42,0.025);
        }}
        .monthly-kpi-table td, table.perf-table td {{
            padding-top: 10px;
            padding-bottom: 10px;
            border-bottom-color: #edf1f7 !important;
            transition: background-color 120ms ease;
        }}
        .monthly-kpi-table tr.month-row:hover td,
        .monthly-kpi-table tr.daily-row:hover td,
        table.perf-table tbody tr:not(.totals-row):hover td {{
            background-color: #eff6ff;
        }}
        .monthly-kpi-table tr.totals-row td,
        table.perf-table tr.totals-row td {{
            font-weight: 800;
            border-top: 2px solid #c8d5e5 !important;
            box-shadow: 0 -2px 5px rgba(15,23,42,0.025);
        }}
        .expand-button {{
            border-radius: 8px !important;
            box-shadow: 0 1px 2px rgba(15,23,42,0.04);
            transition: background-color 120ms ease, transform 120ms ease;
        }}
        .expand-button:hover {{ transform: translateY(-1px); }}
</style>
        <div class="perf-table-container">
          <table id="{advisor_table_id}" class="perf-table">
        '''
        adv_html += render_grouped_table_header(visible_cols, header_styles=header_styles)
        adv_html += '<tbody>'

        for _, r in advisor_summary.iterrows():
            adv_display = str(r["Welcome Call By"])
            adv_tooltips_local = raw_tooltips.get(adv_display, {})
            adv_html += "<tr>"
            for c in visible_cols:
                if c == "Welcome Call By":
                    name = escape(str(r[c]))
                    lname = name.strip().lower()
                    tags_html = ""
                    adv_html += f"<td data-sort=\"{escape(name)}\">{name}{tags_html}</td>"
                elif c == "QA Pass Rate %":
                    val = float(r["QA Pass Rate % Val"])
                    raw_text = adv_tooltips_local.get("QA APPROVED", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_qa_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_qa_pill(val)}</td>'
                elif c == "Welcome Done %":
                    val = float(r["Welcome Done % Val"])
                    raw_text = adv_tooltips_local.get("WELCOME DONE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_welcome_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_welcome_pill(val)}</td>'
                elif c == "Live Conversion %":
                    val = float(r["Live Conversion % Val"])
                    raw_text = adv_tooltips_local.get("LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{render_live_pill(val)}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{render_live_pill(val)}</td>'
                elif c == "PROJECTED LIVE":
                    val = int(r.get("PROJECTED LIVE", 0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val}" title="{tooltip_html}" style="cursor:help;">{val:,}</td>'
                    else:
                        adv_html += f'<td data-sort="{val}">{val:,}</td>'
                elif c == "Projected Live %":
                    val = float(r.get("Projected Live % Val", 0.0))
                    raw_text = adv_tooltips_local.get("PROJECTED LIVE", "")
                    pill_html = render_live_pill(val)
                    if raw_text and val != 0:
                        tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{val:.6f}" title="{tooltip_html}" style="cursor:help;">{pill_html}</td>'
                    else:
                        adv_html += f'<td data-sort="{val:.6f}">{pill_html}</td>'
                else:
                    val = r.get(c)
                    raw_text = adv_tooltips_local.get(c, "")
                    if isinstance(val, (int, np.integer)):
                        formatted_val = "-" if int(val) == 0 else f"{int(val):,}"
                        if raw_text and int(val) != 0:
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{int(val)}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{int(val)}">{formatted_val}</td>'
                    else:
                        formatted_val = "-" if (val == 0 or pd.isna(val)) else escape(str(val))
                        if raw_text and str(val) not in ("0", "-", ""):
                            tooltip_html = escape(str(raw_text)).replace("\n", "&#10;")
                            adv_html += f'<td data-sort="{escape(str(val))}" title="{tooltip_html}" style="cursor:help;">{formatted_val}</td>'
                        else:
                            adv_html += f'<td data-sort="{escape(str(val))}">{formatted_val}</td>'
            adv_html += "</tr>"

        # totals row
        adv_html += '<tr class="totals-row">'
        for c in visible_cols:
            if c == "Welcome Call By":
                adv_html += "<td data-sort='Total'>Total</td>"
            elif c == "QA Pass Rate %":
                adv_html += f'<td data-sort="{total_qa_pass_pct:.6f}">' + f'{render_qa_pill(total_qa_pass_pct)}</td>'
            elif c == "Welcome Done %":
                adv_html += f'<td data-sort="{total_welcome_pct:.6f}">' + f'{render_welcome_pill(total_welcome_pct)}</td>'
            elif c == "Live Conversion %":
                adv_html += f'<td data-sort="{total_live_pct:.6f}">' + f'{render_live_pill(total_live_pct)}</td>'
            elif c == "PROJECTED LIVE":
                tot_proj = int(round(
                    advisor_summary["PROJECTED LIVE"].sum()
                ))
                tooltip_text = totals_tooltips.get("PROJECTED LIVE", "")
                if tooltip_text and tot_proj != 0:
                    tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                    adv_html += f'<td data-sort="{tot_proj}" title="{tooltip_html}" style="cursor:help;">{tot_proj:,}</td>'
                else:
                    adv_html += f'<td data-sort="{tot_proj}">{tot_proj:,}</td>'
            elif c == "Projected Live %":
                tot_proj_pct = ( (advisor_summary["PROJECTED LIVE"].sum() / totals_series.get("APPLICATIONS", 1)) * 100 ) if totals_series.get("APPLICATIONS",0) > 0 else 0.0
                adv_html += f'<td data-sort="{tot_proj_pct:.6f}">'+f'{render_live_pill(tot_proj_pct)}</td>'
            else:
                if c in numeric_cols:
                    tot_val = int(totals_series.get(c, 0))
                    formatted = "-" if tot_val == 0 else f"{tot_val:,}"
                    tooltip_text = totals_tooltips.get(c, "")
                    if tooltip_text and tot_val != 0:
                        tooltip_html = escape(str(tooltip_text)).replace("\n", "&#10;")
                        adv_html += f'<td data-sort="{tot_val}" title="{tooltip_html}" style="cursor:help;">{formatted}</td>'
                    else:
                        adv_html += f'<td data-sort="{tot_val}">{formatted}</td>'
                else:
                    adv_html += "<td data-sort='-'>-</td>"
        adv_html += "</tr>"

        adv_html += "</tbody></table></div>"

        # Sorting JS for advisor table; keeps totals-row at bottom
        adv_html += f"""
        <script>
        (function() {{
          function makeSortable(tableId) {{
            const table = document.getElementById(tableId);
            if(!table) return;
            const tbody = table.tBodies[0];
            const headers = table.querySelectorAll('thead tr.column-header-row th[data-col-index]');
            headers.forEach((th) => {{
              const index = Number(th.getAttribute('data-col-index'));
              if (!Number.isFinite(index)) return;
              th.addEventListener('click', () => {{
                const current = th.getAttribute('data-order') || 'desc';
                const newOrder = current === 'asc' ? 'desc' : 'asc';
                headers.forEach(h => h.removeAttribute('data-order'));
                th.setAttribute('data-order', newOrder);
                const rows = Array.from(tbody.querySelectorAll('tr')).filter(r => !r.classList.contains('totals-row'));
                rows.sort((a,b) => {{
                  const aCell = a.children[index];
                  const bCell = b.children[index];
                  const aVal = aCell ? (aCell.getAttribute('data-sort') || aCell.innerText) : '';
                  const bVal = bCell ? (bCell.getAttribute('data-sort') || bCell.innerText) : '';
                  const aNum = parseFloat(aVal.toString().replace(/,/g,'')); 
                  const bNum = parseFloat(bVal.toString().replace(/,/g,''));
                  if(!isNaN(aNum) && !isNaN(bNum)) {{
                    return newOrder === 'asc' ? aNum - bNum : bNum - aNum;
                  }}
                  return newOrder === 'asc' ? aVal.toString().localeCompare(bVal.toString()) : bVal.toString().localeCompare(aVal.toString());
                }});
                rows.forEach(r => tbody.appendChild(r));
                const totals = tbody.querySelector('tr.totals-row');
                if(totals) tbody.appendChild(totals);
              }});
            }});
          }}
          makeSortable("{advisor_table_id}");
        }})();
        </script>
        """
        if performance_table_view == "Concise outcome view":
            compact_perf_html, compact_perf_height = render_compact_performance_table_html(
                master_df,
                "Welcome Call By",
                advisor_summary["Welcome Call By"].tolist(),
                "welcome-compact-outcome-table",
                legacy_portal_df=performance_source_df,
                legacy_portal_entity_column="Welcome Call By",
            )
            components.html(compact_perf_html, height=compact_perf_height, scrolling=False)
        else:
            components.html(adv_html, height=advisor_table_height, scrolling=False)
elif selected_performance_table == "📞 Welcome Caller Performance":
    st.info("No sales records available for the selected date or month filter.")


# ==========================================================
# FOOTER
# ==========================================================
st.divider()
st.caption(f"Dashboard refreshed · {datetime.now().strftime('%d %b %Y %H:%M:%S')}")
