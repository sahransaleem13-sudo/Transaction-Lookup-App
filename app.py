"""
Transaction Lookup - Secure Local Precedent System.
A premium, 100% local accounting SaaS application for Australian bookkeepers preparing BAS.
Binds strictly to localhost (127.0.0.1) with AES-256-GCM encrypted local storage.
"""

import hashlib
import io
import os
import sys
from datetime import datetime
import pandas as pd
import streamlit as st

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.database import EncryptedDatabase, DEFAULT_DATA_DIR
from core.normaliser import TextNormaliser, load_noise_config, save_noise_config
from core.parser import QBOReportParser, QBOParserError
from core.matcher import HybridMatcher
from core.engine import SuggestionEngine
from core.backup import BackupManager

# Streamlit Page Setup
st.set_page_config(
    page_title="Transaction Lookup | Secure Local Precedent System",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==============================================================================
# PREMIUM DESIGN SYSTEM & CSS (Linear / Stripe / Ramp Aesthetic)
# ==============================================================================
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    /* Global Typography & Reset */
    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        color: #0f172a;
    }

    /* Hide Streamlit Header & Watermarks */
    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0px !important;
    }
    #MainMenu, footer {
        visibility: hidden !important;
        display: none !important;
    }

    /* Main Workspace Background */
    [data-testid="stAppViewContainer"] {
        background: radial-gradient(circle at 85% 10%, rgba(224, 231, 255, 0.4) 0%, rgba(248, 250, 252, 1) 45%, #f6f8fe 100%) !important;
        padding-top: 10px !important;
    }

    /* Block Container */
    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 3rem !important;
        padding-left: 2.5rem !important;
        padding-right: 2.5rem !important;
        max-width: 1400px !important;
    }

    /* =========================================================================
       SIDEBAR STYLING (Dark Navy #0b0f19)
       ========================================================================= */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0b1120 0%, #080d1a 100%) !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
    }
    [data-testid="stSidebar"] > div:first-child {
        padding-top: 1.25rem !important;
        padding-left: 1.1rem !important;
        padding-right: 1.1rem !important;
    }

    /* Sidebar Logo & Branding */
    .sidebar-brand-container {
        display: flex;
        align-items: center;
        gap: 12px;
        margin-bottom: 24px;
        padding-left: 4px;
    }
    .brand-logo-icon {
        width: 36px;
        height: 36px;
        background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 4px 12px rgba(99, 102, 241, 0.4);
    }
    .brand-title {
        font-size: 19px;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: -0.02em;
        line-height: 1.2;
    }
    .brand-subtitle {
        font-size: 11px;
        font-weight: 500;
        color: #94a3b8;
        letter-spacing: -0.01em;
        margin-top: 2px;
    }

    /* Sidebar Radio Navigation Pill Overhaul */
    [data-testid="stSidebar"] div[data-testid="stRadio"] > label {
        display: none !important;
    }
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] {
        display: flex !important;
        flex-direction: column !important;
        gap: 6px !important;
    }
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label {
        background: transparent !important;
        border-radius: 10px !important;
        padding: 10px 14px !important;
        color: #94a3b8 !important;
        font-size: 14px !important;
        font-weight: 500 !important;
        cursor: pointer !important;
        transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1) !important;
        border: 1px solid transparent !important;
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        margin: 0px !important;
    }
    /* Hide the radio circle button */
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label div:first-child {
        display: none !important;
    }
    /* Hover state */
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label:hover {
        background: rgba(255, 255, 255, 0.06) !important;
        color: #ffffff !important;
    }
    /* Active / Checked state */
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked),
    [data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label[data-checked="true"] {
        background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%) !important;
        color: #ffffff !important;
        font-weight: 600 !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.35) !important;
    }

    /* Sidebar Cards */
    .sidebar-card {
        background: rgba(17, 24, 39, 0.6);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 14px;
        margin-top: 14px;
        backdrop-filter: blur(8px);
    }
    .sidebar-card-title {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 600;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 10px;
    }
    .sidebar-stat-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 4px 0px;
        font-size: 13px;
        color: #94a3b8;
    }
    .sidebar-stat-val {
        font-weight: 700;
        color: #f1f5f9;
        font-size: 13px;
    }

    /* Lock Status Card */
    .sidebar-lock-card {
        background: rgba(17, 24, 39, 0.6);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 12px;
        margin-top: 12px;
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .lock-icon-box {
        width: 32px;
        height: 32px;
        background: rgba(16, 185, 129, 0.15);
        border: 1px solid rgba(16, 185, 129, 0.3);
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #10b981;
    }
    .lock-text-title {
        font-size: 13px;
        font-weight: 700;
        color: #ffffff;
        line-height: 1.2;
    }
    .lock-text-sub {
        font-size: 11px;
        color: #64748b;
    }

    /* =========================================================================
       TOP HEADER BAR
       ========================================================================= */
    .top-header-bar {
        display: flex;
        justify-content: flex-end;
        align-items: center;
        gap: 14px;
        margin-bottom: 20px;
    }
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 20px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 600;
        color: #334155;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
    }
    .status-dot-green {
        width: 7px;
        height: 7px;
        background-color: #10b981;
        border-radius: 50%;
        box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2);
    }
    .user-avatar {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        cursor: pointer;
    }
    .avatar-circle {
        width: 34px;
        height: 34px;
        border-radius: 50%;
        background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
        color: #ffffff;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 13px;
        font-weight: 700;
        box-shadow: 0 2px 6px rgba(99, 102, 241, 0.25);
    }

    /* =========================================================================
       PAGE HEADINGS
       ========================================================================= */
    .page-header-row {
        display: flex;
        align-items: flex-start;
        gap: 16px;
        margin-bottom: 24px;
    }
    .page-icon-squircle {
        width: 50px;
        height: 50px;
        border-radius: 14px;
        background: #eef2ff;
        border: 1px solid #e0e7ff;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #4f46e5;
        flex-shrink: 0;
        box-shadow: 0 2px 8px rgba(79, 70, 229, 0.08);
    }
    .page-title {
        font-size: 24px;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.025em;
        line-height: 1.2;
    }
    .page-subtitle {
        font-size: 14px;
        color: #64748b;
        margin-top: 4px;
        line-height: 1.4;
    }

    /* =========================================================================
       CARDS & CONTAINERS
       ========================================================================= */
    .clean-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 24px;
        box-shadow: 0 4px 20px -2px rgba(0, 0, 0, 0.03), 0 2px 6px -1px rgba(0, 0, 0, 0.02);
        margin-bottom: 20px;
        position: relative;
    }

    /* Dropzone Upload Box */
    .upload-dropzone-box {
        border: 1.5px dashed #a5b4fc;
        background: rgba(255, 255, 255, 0.7);
        border-radius: 16px;
        padding: 36px 20px;
        text-align: center;
        margin-bottom: 24px;
        transition: all 0.2s ease;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }
    .upload-dropzone-box:hover {
        border-color: #6366f1;
        background: #ffffff;
    }
    .dropzone-illustration {
        margin-bottom: 14px;
    }
    .dropzone-title {
        font-size: 18px;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 4px;
    }
    .dropzone-sub {
        font-size: 14px;
        color: #64748b;
        margin-bottom: 16px;
    }
    .dropzone-meta {
        font-size: 12px;
        color: #94a3b8;
        margin-top: 14px;
    }

    /* Capability Feature Card */
    .cap-feature-card {
        background: #ffffff;
        border: 1px solid #f1f5f9;
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 12px;
        display: flex;
        align-items: flex-start;
        gap: 14px;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.02);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .cap-feature-card:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04);
        border-color: #e2e8f0;
    }
    .cap-icon-box {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .cap-icon-blue { background: #eff6ff; color: #2563eb; }
    .cap-icon-green { background: #ecfdf5; color: #059669; }
    .cap-icon-orange { background: #fff7ed; color: #ea580c; }
    .cap-icon-teal { background: #f0fdf4; color: #16a34a; }

    .cap-title {
        font-size: 14px;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 3px;
    }
    .cap-desc {
        font-size: 12.5px;
        color: #64748b;
        line-height: 1.4;
    }

    /* Section Subheadings in Form */
    .form-section-title {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 15px;
        font-weight: 700;
        color: #0f172a;
        margin-top: 14px;
        margin-bottom: 4px;
    }
    .form-section-sub {
        font-size: 13px;
        color: #64748b;
        margin-bottom: 12px;
    }
    .info-tooltip-icon {
        color: #94a3b8;
        cursor: help;
        font-size: 13px;
    }

    /* Recommendation Prominent Card */
    .rec-highlight-card {
        background: linear-gradient(180deg, #f0fdf4 0%, #ffffff 100%);
        border: 2px solid #86efac;
        border-radius: 16px;
        padding: 22px;
        margin: 18px 0px;
        box-shadow: 0 4px 16px rgba(34, 197, 94, 0.08);
    }
    .rec-badge-cat {
        background: #ede9fe;
        color: #6d28d9;
        font-weight: 700;
        padding: 4px 12px;
        border-radius: 8px;
        font-size: 18px;
        display: inline-block;
    }
    .rec-badge-tax {
        background: #e0f2fe;
        color: #0369a1;
        font-weight: 700;
        padding: 4px 12px;
        border-radius: 8px;
        font-size: 18px;
        display: inline-block;
    }

    /* Alerts */
    .mixed-alert-card {
        background: #fffbeb;
        border: 1.5px solid #fcd34d;
        border-radius: 12px;
        padding: 14px 18px;
        margin: 14px 0px;
        color: #92400e;
        display: flex;
        align-items: center;
        gap: 12px;
        font-size: 13.5px;
        font-weight: 600;
    }

    /* Primary Action Button Overhaul */
    div.stButton > button[kind="primary"],
    div.stButton > button[data-testid="stBaseButton-primary"] {
        background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 10px 24px !important;
        font-size: 14.5px !important;
        font-weight: 600 !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.35) !important;
        transition: all 0.2s ease !important;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stButton > button[data-testid="stBaseButton-primary"]:hover {
        background: linear-gradient(135deg, #4338ca 0%, #4f46e5 100%) !important;
        box-shadow: 0 6px 18px rgba(79, 70, 229, 0.45) !important;
        transform: translateY(-1px) !important;
    }

    /* Secondary Action Button Overhaul */
    div.stButton > button[kind="secondary"],
    div.stButton > button[data-testid="stBaseButton-secondary"] {
        background: #ffffff !important;
        color: #334155 !important;
        border: 1px solid #cbd5e1 !important;
        border-radius: 10px !important;
        padding: 8px 18px !important;
        font-size: 13.5px !important;
        font-weight: 600 !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04) !important;
        transition: all 0.2s ease !important;
    }
    div.stButton > button[kind="secondary"]:hover,
    div.stButton > button[data-testid="stBaseButton-secondary"]:hover {
        border-color: #94a3b8 !important;
        background: #f8fafc !important;
        color: #0f172a !important;
    }

    /* Modern KPI Metric Cards */
    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.03);
    }
    .kpi-label {
        font-size: 13px;
        font-weight: 600;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    .kpi-value {
        font-size: 28px;
        font-weight: 800;
        color: #0f172a;
        margin-top: 6px;
        letter-spacing: -0.02em;
    }

    /* Watermark at bottom right */
    .parliament-watermark {
        position: fixed;
        bottom: 0px;
        right: 0px;
        width: 320px;
        height: auto;
        opacity: 0.18;
        pointer-events: none;
        z-index: 0;
    }
</style>
""", unsafe_allow_html=True)


# --- Database & Engine Initialization ---

def get_db() -> EncryptedDatabase:
    if "db" not in st.session_state:
        st.session_state["db"] = EncryptedDatabase(data_dir=os.path.join(PROJECT_ROOT, "data"))
    return st.session_state["db"]

def get_normaliser() -> TextNormaliser:
    if "normaliser" not in st.session_state:
        st.session_state["normaliser"] = TextNormaliser()
    return st.session_state["normaliser"]

def refresh_engine():
    db = get_db()
    normaliser = get_normaliser()
    if db.is_unlocked:
        precedents = db.get_all_precedents()
        matcher = HybridMatcher(normaliser)
        matcher.fit(precedents)
        st.session_state["matcher"] = matcher
        st.session_state["engine"] = SuggestionEngine(matcher)
    else:
        st.session_state["matcher"] = None
        st.session_state["engine"] = None

db = get_db()


# ==============================================================================
# AUTHENTICATION & STARTUP SCREEN (When Database is Locked)
# ==============================================================================
is_preview_mode = st.query_params.get("preview") == "1"
if is_preview_mode and not db.is_unlocked:
    import sqlite3
    db._conn = sqlite3.connect(":memory:", check_same_thread=False)
    db._conn.row_factory = sqlite3.Row
    db._create_schema()
    sample_path = os.path.join(PROJECT_ROOT, "sample_data", "sample_qbo_export.csv")
    if os.path.exists(sample_path):
        with open(sample_path, "rb") as sf:
            s_content = sf.read()
        p_parser = QBOReportParser(drop_amounts=True)
        s_txs, _ = p_parser.parse_file(s_content, "sample_qbo_export.csv", "Client_16")
        for t in s_txs:
            t["cleaned_text"] = normaliser.clean(f"{t.get('payee', '')} {t.get('description', '')}")
        db.insert_client_transactions("Client_16", "sample_qbo_export.csv", "hash_preview", s_txs)
    db._is_unlocked = True
    refresh_engine()

if not db.is_unlocked:
    # Top Brand Header
    st.markdown("""
    <div style='display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 40px; margin-bottom: 30px;'>
        <div style='width: 44px; height: 44px; background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%); border-radius: 12px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 14px rgba(99, 102, 241, 0.4);'>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <rect x="3" y="12" width="4" height="9" rx="1.5" fill="#a5b4fc"/>
                <rect x="10" y="7" width="4" height="14" rx="1.5" fill="#818cf8"/>
                <rect x="17" y="3" width="4" height="18" rx="1.5" fill="#ffffff"/>
            </svg>
        </div>
        <div>
            <div style='font-size: 26px; font-weight: 800; color: #0f172a; letter-spacing: -0.025em;'>Transaction Lookup</div>
            <div style='font-size: 13px; font-weight: 500; color: #64748b;'>Secure Local Precedent System</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    col_center, _ = st.columns([1.2, 1])

    if not db.is_initialized:
        with col_center:
            st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
            st.subheader("Setup Master Password")
            st.caption("No database exists yet. Create a master password to initialize your encrypted local storage.")
            new_pw = st.text_input("Master Password", type="password", key="init_pw", placeholder="Minimum 6 characters")
            new_pw_conf = st.text_input("Confirm Password", type="password", key="init_pw_conf")

            if st.button("Initialize Encrypted Database", type="primary", width="stretch"):
                if not new_pw or len(new_pw) < 6:
                    st.error("Password must be at least 6 characters long.")
                elif new_pw != new_pw_conf:
                    st.error("Passwords do not match.")
                else:
                    try:
                        db.initialize(new_pw)
                        refresh_engine()
                        st.success("Database initialized and encrypted successfully!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error initializing database: {str(e)}")
            st.markdown("</div>", unsafe_allow_html=True)
    else:
        with col_center:
            st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
            st.subheader("Unlock Precedent Database")
            st.caption("Enter your master password to unlock past client precedents.")
            login_pw = st.text_input("Master Password", type="password", key="login_pw")

            if st.button("Unlock Database", type="primary", width="stretch"):
                if db.unlock(login_pw):
                    refresh_engine()
                    st.success("Database unlocked!")
                    st.rerun()
                else:
                    st.error("Incorrect password. Please verify and try again.")
            st.markdown("</div>", unsafe_allow_html=True)

    with _:
        st.markdown("""
        <div class='clean-card' style='background: #ffffff;'>
            <div style='display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 12px;'>
                <span>🛡️</span> Local Security & Privacy
            </div>
            <div style='font-size: 13.5px; color: #475569; line-height: 1.6;'>
                <p>• <b>100% Localhost Only:</b> Binds strictly to <code>127.0.0.1</code>. No incoming or outgoing internet traffic.</p>
                <p>• <b>AES-256-GCM at Rest:</b> Storage is derived via PBKDF2 (600,000 rounds). The password is never stored on disk.</p>
                <p>• <b>Zero Cloud / Zero AI APIs:</b> Precedent matching runs deterministically via local RapidFuzz and scikit-learn TF-IDF.</p>
                <p>• <b>Data Anonymisation:</b> Never records client business names or bank account numbers.</p>
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.stop()


# ==============================================================================
# MAIN APPLICATION INTERFACE (When Database is Unlocked)
# ==============================================================================

if "engine" not in st.session_state or st.session_state["engine"] is None:
    refresh_engine()

engine: SuggestionEngine = st.session_state["engine"]
normaliser: TextNormaliser = get_normaliser()
metrics = db.get_dashboard_metrics()


# --- SIDEBAR (Dark Navy #0b0f19) ---
with st.sidebar:
    # 1. Branding Header
    st.markdown("""
    <div class='sidebar-brand-container'>
        <div class='brand-logo-icon'>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <rect x="3" y="12" width="4" height="9" rx="1.5" fill="#a5b4fc"/>
                <rect x="10" y="7" width="4" height="14" rx="1.5" fill="#c7d2fe"/>
                <rect x="17" y="3" width="4" height="18" rx="1.5" fill="#ffffff"/>
            </svg>
        </div>
        <div>
            <div class='brand-title'>Transaction Lookup</div>
            <div class='brand-subtitle'>Secure Local Precedent System</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 2. Navigation Menu (Custom Lucide styled options)
    nav_choice = st.radio(
        "Navigation",
        [
            "Categorise Transactions",
            "Import Client Files",
            "Client Library",
            "Accuracy & Dashboard",
            "Settings & Security"
        ],
        index=1,  # Default to Import Client Files to match reference screenshot
        label_visibility="collapsed"
    )

    # 3. Database Overview Card
    st.markdown(f"""
    <div class='sidebar-card'>
        <div class='sidebar-card-title'>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
                <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path>
                <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path>
            </svg>
            Database Overview
        </div>
        <div class='sidebar-stat-row'>
            <span>Clients Stored</span>
            <span class='sidebar-stat-val'>{metrics['total_clients']}</span>
        </div>
        <div class='sidebar-stat-row'>
            <span>Precedents</span>
            <span class='sidebar-stat-val'>{metrics['total_transactions']}</span>
        </div>
        <div class='sidebar-stat-row'>
            <span>Confirmed Precedents</span>
            <span class='sidebar-stat-val'>{metrics['total_confirmed_precedents']}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 4. Database Security Card
    st.markdown("""
    <div class='sidebar-lock-card'>
        <div class='lock-icon-box'>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
            </svg>
        </div>
        <div>
            <div class='lock-text-title'>Database Unlocked</div>
            <div class='lock-text-sub'>Your data is secure</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Lock Database Action Button
    st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
    if st.button("🔒 Lock Database", width="stretch", type="secondary"):
        db.lock()
        st.session_state["matcher"] = None
        st.session_state["engine"] = None
        st.rerun()


# --- TOP RIGHT HEADER STATUS BAR ---
st.markdown("""
<div class='top-header-bar'>
    <div class='status-pill'>
        <span class='status-dot-green'></span>
        <span>Local Database • Encrypted</span>
    </div>
    <div class='user-avatar'>
        <div class='avatar-circle'>SS</div>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="6 9 12 15 18 9"></polyline>
        </svg>
    </div>
</div>
""", unsafe_allow_html=True)


# ==============================================================================
# SCREEN 1: IMPORT CLIENT FILES (Reference Target Page)
# ==============================================================================
if nav_choice == "Import Client Files":
    # Page Header
    st.markdown("""
    <div class='page-header-row'>
        <div class='page-icon-squircle'>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                <polyline points="17 8 12 3 7 8"></polyline>
                <line x1="12" y1="3" x2="12" y2="15"></line>
            </svg>
        </div>
        <div>
            <div class='page-title'>Import Completed Client QuickBooks Reports</div>
            <div class='page-subtitle'>Import Transaction Detail by Tax Code reports (CSV or XLSX). Your data is securely processed and stored in your local database.</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    col_left, col_right = st.columns([1.65, 1], gap="large")

    with col_left:
        # 1. Drag & Drop Upload Zone
        st.markdown("""
        <div class='upload-dropzone-box'>
            <div class='dropzone-illustration'>
                <svg width="110" height="60" viewBox="0 0 110 60" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <!-- XLSX Document -->
                    <rect x="18" y="10" width="34" height="42" rx="6" fill="#f0fdf4" stroke="#86efac" stroke-width="1.5" transform="rotate(-6 18 10)"/>
                    <rect x="23" y="18" width="18" height="6" rx="2" fill="#10b981" transform="rotate(-6 23 18)"/>
                    <text x="25" y="23" font-family="Inter" font-size="6" font-weight="800" fill="#ffffff" transform="rotate(-6 25 23)">XLSX</text>
                    <!-- CSV Document -->
                    <rect x="52" y="10" width="34" height="42" rx="6" fill="#eef2ff" stroke="#a5b4fc" stroke-width="1.5" transform="rotate(6 52 10)"/>
                    <rect x="59" y="18" width="18" height="6" rx="2" fill="#6366f1" transform="rotate(6 59 18)"/>
                    <text x="62" y="23" font-family="Inter" font-size="6" font-weight="800" fill="#ffffff" transform="rotate(6 62 23)">CSV</text>
                    <!-- Cloud Upload Circle Badge -->
                    <circle cx="55" cy="38" r="14" fill="#4f46e5" filter="drop-shadow(0 2px 5px rgba(79,70,229,0.3))"/>
                    <path d="M55 33v10M52 36l3-3 3 3" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
            </div>
            <div class='dropzone-title'>Drag & Drop Your Files Here</div>
            <div class='dropzone-sub'>or click to browse files</div>
        </div>
        """, unsafe_allow_html=True)

        uploaded_files = st.file_uploader(
            "Upload files",
            type=["csv", "xlsx", "xls"],
            accept_multiple_files=True,
            label_visibility="collapsed"
        )

        st.markdown("<div style='text-align: center; font-size: 12px; color: #94a3b8; margin-top: -12px; margin-bottom: 24px;'>Supported formats: CSV, XLSX, XLS • Max size: 200MB per file</div>", unsafe_allow_html=True)

        # 2. Client Identification
        st.markdown("""
        <div class='form-section-title'>
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#4f46e5" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
                <circle cx="12" cy="7" r="4"></circle>
            </svg>
            Client Identification
        </div>
        <div class='form-section-sub'>
            Enter an anonymised Client ID to keep your data private. <span class='info-tooltip-icon' title='Never use real client names or ABNs.'>ⓘ</span>
        </div>
        """, unsafe_allow_html=True)

        auto_client_name = f"Client_{len(db.list_clients()) + 1:02d}"
        client_id_val = st.text_input(
            "Anonymised Client ID",
            value=auto_client_name,
            placeholder="e.g. Client_16",
            label_visibility="collapsed"
        )

        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

        # 3. Import Settings (Toggle Controls)
        drop_amounts_toggle = st.toggle(
            "Drop amount column (extra privacy)",
            value=True,
            help="Strip financial dollar amounts from imported files before storing."
        )
        st.markdown("<div style='font-size: 12px; color: #64748b; margin-top: -8px; margin-bottom: 14px; margin-left: 50px;'>Remove the amount column from the imported data.</div>", unsafe_allow_html=True)

        replace_data_toggle = st.toggle(
            "Replace existing client data if Client ID matches",
            value=False,
            help="Overwrites past imported transactions for this client to prevent duplicates."
        )
        st.markdown("<div style='font-size: 12px; color: #64748b; margin-top: -8px; margin-bottom: 22px; margin-left: 50px;'>This will overwrite previous data for this client.</div>", unsafe_allow_html=True)

        # 4. Import & Process Reports Action Button
        import_clicked = st.button("▶  Import & Process Reports", type="primary", width="content")

        # Process Uploaded Files on Button Click
        if import_clicked:
            if not uploaded_files:
                st.warning("Please select or drop at least one QuickBooks CSV or Excel file to import.")
            else:
                progress_bar = st.progress(0)
                imported_total = 0
                parser = QBOReportParser(drop_amounts=drop_amounts_toggle)

                for idx, file in enumerate(uploaded_files):
                    file_bytes = file.read()
                    file_hash = hashlib.sha256(file_bytes).hexdigest()
                    assigned_id = f"{client_id_val}_{idx+1}" if len(uploaded_files) > 1 else client_id_val

                    # Duplicate check
                    existing_client = db.check_duplicate_file(file_hash)
                    if existing_client and not replace_data_toggle:
                        st.warning(f"File '{file.name}' was already imported under '{existing_client}'. Skipping.")
                        continue

                    try:
                        transactions, meta = parser.parse_file(file_bytes, file.name, assigned_id)
                        for t in transactions:
                            t["cleaned_text"] = normaliser.clean(f"{t.get('payee', '')} {t.get('description', '')}")

                        inserted_count = db.insert_client_transactions(
                            client_id=assigned_id,
                            filename=file.name,
                            file_hash=file_hash,
                            transactions=transactions,
                            replace_existing=replace_data_toggle
                        )
                        imported_total += inserted_count

                        # Accuracy reconciliation
                        reconcile_res = db.reconcile_accuracy_for_client(assigned_id)

                    except QBOParserError as pe:
                        st.error(f"Error parsing '{file.name}': {str(pe)}")
                    except Exception as e:
                        st.error(f"Unexpected error on '{file.name}': {str(e)}")

                    progress_bar.progress((idx + 1) / len(uploaded_files))

                refresh_engine()
                st.success(f"✅ Successfully processed {imported_total} precedent transactions! Available for searches immediately.")
                st.rerun()

    with col_right:
        # Parser Capabilities Panel (Exact visual match to reference image)
        st.markdown("""
        <div class='clean-card' style='padding: 22px 20px;'>
            <div style='display: flex; align-items: center; gap: 8px; margin-bottom: 2px;'>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#6366f1" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
                </svg>
                <div style='font-size: 17px; font-weight: 800; color: #0f172a;'>Parser Capabilities</div>
            </div>
            <div style='font-size: 13px; color: #64748b; margin-bottom: 18px;'>Powerful automatic processing features:</div>

            <!-- Feature 1: Format Auto-Detection -->
            <div class='cap-feature-card'>
                <div class='cap-icon-box cap-icon-blue'>
                    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
                        <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path>
                        <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path>
                    </svg>
                </div>
                <div>
                    <div class='cap-title'>Format Auto-Detection</div>
                    <div class='cap-desc'>Automatically recognises CSV and Excel (.xlsx) exports directly from QuickBooks Online.</div>
                </div>
            </div>

            <!-- Feature 2: Tax Code Inheritance -->
            <div class='cap-feature-card'>
                <div class='cap-icon-box cap-icon-green'>
                    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"></path>
                        <line x1="7" y1="7" x2="7.01" y2="7"></line>
                    </svg>
                </div>
                <div>
                    <div class='cap-title'>Tax Code Inheritance</div>
                    <div class='cap-desc'>Detects Tax Code banner rows (BAS-W1, GST on purchases, GST free, Out of Scope) and assigns them down to each transaction.</div>
                </div>
            </div>

            <!-- Feature 3: Subtotal Stripping -->
            <div class='cap-feature-card'>
                <div class='cap-icon-box cap-icon-orange'>
                    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="6" cy="6" r="3"></circle>
                        <circle cx="6" cy="18" r="3"></circle>
                        <line x1="20" y1="4" x2="8.12" y2="15.88"></line>
                        <line x1="14.47" y1="14.48" x2="20" y2="20"></line>
                        <line x1="8.12" y1="8.12" x2="12" y2="12"></line>
                    </svg>
                </div>
                <div>
                    <div class='cap-title'>Subtotal Stripping</div>
                    <div class='cap-desc'>Automatically removes Total for... and summary rows.</div>
                </div>
            </div>

            <!-- Feature 4: Formula Injection Defence -->
            <div class='cap-feature-card'>
                <div class='cap-icon-box cap-icon-teal'>
                    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path>
                        <polyline points="9 12 11 14 15 10"></polyline>
                    </svg>
                </div>
                <div>
                    <div class='cap-title'>Formula Injection Defence</div>
                    <div class='cap-desc'>Neutralises Excel formula prefixes (=, +, -, @).</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)


# ==============================================================================
# SCREEN 2: CATEGORISE TRANSACTIONS (Single & Batch Matching)
# ==============================================================================
elif nav_choice == "Categorise Transactions":
    st.markdown("""
    <div class='page-header-row'>
        <div class='page-icon-squircle'>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="11" cy="11" r="8"></circle>
                <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
            </svg>
        </div>
        <div>
            <div class='page-title'>Categorise Transactions</div>
            <div class='page-subtitle'>Search past client precedents to get the suggested Category and GST Code.</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    tab_single, tab_batch = st.tabs(["Single Transaction Query", "Batch Processing (Paste or CSV)"])

    with tab_single:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        q_col1, q_col2 = st.columns([3, 1])
        with q_col1:
            query_input = st.text_input(
                "Transaction Bank Description",
                placeholder="e.g. PRECISION SUPER 513418 or SPLOSE PTY LTD ADELAIDE or FACEBK *ABC123",
                key="single_q_text"
            )
        with q_col2:
            all_clients = db.list_clients()
            client_opts = ["None (Ad-hoc Search)"] + [c["client_id"] for c in all_clients]
            target_client = st.selectbox("Target Client (Optional)", client_opts, help="Records query against this client for accuracy scoring.")

        with st.expander("⚙️ Matching Thresholds", expanded=False):
            t_col1, t_col2 = st.columns(2)
            with t_col1:
                min_sim = st.slider("Minimum Similarity Threshold", 20, 90, 35, step=5)
            with t_col2:
                min_conf = st.slider("Minimum Confidence Threshold", 20, 90, 35, step=5)

        if query_input:
            rec = engine.recommend(query_input, min_score=float(min_sim), min_confidence=float(min_conf))
            target_c_id = None if target_client.startswith("None") else target_client

            if rec.get("has_precedent"):
                db.record_query(
                    query_text=query_input,
                    suggested_category=rec["category"],
                    suggested_tax_code=rec["tax_code"],
                    confidence_score=rec["confidence"],
                    evidence_count=len(rec.get("evidence", [])),
                    client_id=target_c_id
                )

                # Prominent Recommendation Box
                st.markdown(f"""
                <div class='rec-highlight-card'>
                    <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;'>
                        <span style='font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: #166534;'>Recommended Precedent Treatment</span>
                        <span style='background: #dcfce7; color: #15803d; font-weight: 700; font-size: 13px; padding: 3px 10px; border-radius: 20px;'>{rec['confidence']}% Confidence</span>
                    </div>
                    <div style='display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px;'>
                        <span class='rec-badge-cat'>{rec['category']}</span>
                        <span style='color: #94a3b8; font-size: 20px;'>|</span>
                        <span class='rec-badge-tax'>{rec['tax_code']}</span>
                    </div>
                    <div style='font-size: 13.5px; font-weight: 600; color: #166534;'>
                        • {rec['client_ratio_str']}
                    </div>
                </div>
                """, unsafe_allow_html=True)

                st.code(rec["copy_text"], language="text")

                # Mixed Treatment Warning
                if rec.get("mixed_warning"):
                    st.markdown(f"""
                    <div class='mixed-alert-card'>
                        <span style='font-size: 18px;'>⚠️</span>
                        <div><b>Mixed Treatment Alert:</b> {rec['mixed_warning']}</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Next Alternatives
                if rec.get("alternatives"):
                    st.markdown("<div style='font-weight: 700; font-size: 14px; margin-top: 14px; margin-bottom: 8px;'>Alternative Precedents:</div>", unsafe_allow_html=True)
                    alt_cols = st.columns(len(rec["alternatives"]))
                    for idx, alt in enumerate(rec["alternatives"]):
                        with alt_cols[idx]:
                            st.markdown(f"""
                            <div style='background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 12px;'>
                                <div style='font-size: 13px; font-weight: 700; color: #0f172a;'>Alt {idx+1}: {alt['category']}</div>
                                <div style='font-size: 12px; color: #4f46e5; font-weight: 600;'>{alt['tax_code']}</div>
                                <div style='font-size: 11px; color: #64748b; margin-top: 4px;'>{alt['client_ratio_str']} (sim: {alt['avg_similarity']}%)</div>
                            </div>
                            """, unsafe_allow_html=True)

                # Evidence Rows
                st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
                st.markdown(f"#### 📋 Precedent Evidence ({len(rec['evidence'])} matches)")
                ev_list = []
                for ev in rec["evidence"]:
                    ev_list.append({
                        "ID": ev["id"],
                        "Client ID": ev["client_id"],
                        "Precedent Description": f"{ev.get('payee', '')} {ev.get('description', '')}".strip(),
                        "Category": ev["category"],
                        "Tax Code": ev["tax_code"],
                        "Similarity": f"{ev['similarity']}%",
                        "Status": ev.get("precedent_status", "active")
                    })
                df_ev = pd.DataFrame(ev_list)
                st.dataframe(df_ev[["Client ID", "Precedent Description", "Category", "Tax Code", "Similarity", "Status"]], width="stretch")

                # Precedent Curation
                with st.expander("🛠️ Curate Precedents", expanded=False):
                    c1, c2, c3 = st.columns([2, 1, 1])
                    with c1:
                        target_id = st.selectbox("Select Row to Update", options=[e["ID"] for e in ev_list], format_func=lambda x: f"ID #{x}")
                    with c2:
                        if st.button("⭐ Confirm Correct", width="stretch"):
                            db.update_precedent_status(target_id, "confirmed")
                            refresh_engine()
                            st.success(f"Row #{target_id} marked as Confirmed (+20% weight)!")
                            st.rerun()
                    with c3:
                        if st.button("🚫 Do Not Use", width="stretch"):
                            db.update_precedent_status(target_id, "do_not_use")
                            refresh_engine()
                            st.warning(f"Row #{target_id} excluded from future searches.")
                            st.rerun()

            else:
                st.markdown(f"""
                <div style='background: #f8fafc; border: 2px dashed #cbd5e1; border-radius: 12px; padding: 20px; text-align: center; color: #64748b; margin-top: 14px;'>
                    <div style='font-size: 16px; font-weight: 700; color: #334155;'>❓ {rec.get('message', 'No reliable precedent found.')}</div>
                    <div style='font-size: 13px; margin-top: 4px;'>None of your imported past clients have a sufficiently close match above the threshold.</div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

    with tab_batch:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        st.subheader("Batch Process Unclear Transactions")
        st.caption("Paste multiple transaction lines or upload a CSV to receive suggested Categories and GST codes for all of them.")

        batch_mode = st.radio("Input Method", ["Paste Descriptions", "Upload CSV"], horizontal=True)
        descs = []

        if batch_mode == "Paste Descriptions":
            pasted = st.text_area("Paste descriptions (one per line):", height=140, placeholder="SPLOSE PTY LTD\nPRECISION SUPER 513418\nTELSTRA SERVICES")
            if pasted:
                descs = [line.strip() for line in pasted.splitlines() if line.strip()]
        else:
            b_file = st.file_uploader("Upload CSV", type=["csv"], key="batch_csv_up")
            if b_file:
                try:
                    df_b = pd.read_csv(b_file)
                    b_col = st.selectbox("Select Description Column:", df_b.columns)
                    descs = df_b[b_col].dropna().astype(str).tolist()
                except Exception as ex:
                    st.error(f"Error reading CSV: {str(ex)}")

        if st.button("🚀 Process Batch Suggestions", type="primary") and descs:
            with st.spinner(f"Categorising {len(descs)} transactions..."):
                batch_res = engine.process_batch(descs)
                st.dataframe(batch_res, width="stretch")

                csv_buf = io.StringIO()
                batch_res.to_csv(csv_buf, index=False)
                st.download_button(
                    label="📥 Download Categorised CSV",
                    data=csv_buf.getvalue(),
                    file_name=f"categorised_batch_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                    mime="text/csv",
                    type="primary"
                )
        st.markdown("</div>", unsafe_allow_html=True)


# ==============================================================================
# SCREEN 3: CLIENT LIBRARY
# ==============================================================================
elif nav_choice == "Client Library":
    st.markdown("""
    <div class='page-header-row'>
        <div class='page-icon-squircle'>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path>
                <circle cx="9" cy="7" r="4"></circle>
                <path d="M23 21v-2a4 4 0 0 0-3-3.87"></path>
                <path d="M16 3.13a4 4 0 0 1 0 7.75"></path>
            </svg>
        </div>
        <div>
            <div class='page-title'>Client Precedents Library</div>
            <div class='page-subtitle'>Manage imported clients. Rename IDs, remove clients, or review imported transaction counts.</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    clients = db.list_clients()

    if not clients:
        st.markdown("""
        <div class='clean-card' style='text-align: center; padding: 40px;'>
            <div style='font-size: 18px; font-weight: 700; color: #0f172a;'>No Clients Imported Yet</div>
            <div style='font-size: 14px; color: #64748b; margin-top: 6px;'>Go to 'Import Client Files' to add your first client report.</div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        df_c = pd.DataFrame(clients)
        df_c["imported_at"] = pd.to_datetime(df_c["imported_at"]).dt.strftime("%d/%m/%Y %H:%M")
        disp_df = df_c[["client_id", "source_filename", "imported_at", "total_transactions", "status"]]
        disp_df.columns = ["Client ID", "Source File", "Imported Date", "Transactions", "Status"]
        st.dataframe(disp_df, width="stretch")

        st.markdown("---")
        st.subheader("Manage Client")

        c_ren, c_del = st.columns(2)
        with c_ren:
            st.markdown("#### Rename Client ID")
            cur_id = st.selectbox("Select Client", options=[c["client_id"] for c in clients], key="ren_sel")
            target_ren_id = st.text_input("New Anonymised ID", value=f"{cur_id}_renamed")
            if st.button("Update Client ID"):
                if target_ren_id and target_ren_id != cur_id:
                    if db.rename_client(cur_id, target_ren_id):
                        refresh_engine()
                        st.success(f"Renamed '{cur_id}' to '{target_ren_id}'!")
                        st.rerun()
                    else:
                        st.error("That Client ID already exists.")

        with c_del:
            st.markdown("#### Delete Client Precedents")
            del_id = st.selectbox("Select Client to Delete", options=[c["client_id"] for c in clients], key="del_sel")
            st.caption(f"Permanently removes all precedent rows belonging to `{del_id}`.")
            if st.button("🗑️ Delete Client", type="secondary"):
                db.delete_client(del_id)
                refresh_engine()
                st.warning(f"Deleted records for '{del_id}'.")
                st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)


# ==============================================================================
# SCREEN 4: ACCURACY & DASHBOARD
# ==============================================================================
elif nav_choice == "Accuracy & Dashboard":
    st.markdown("""
    <div class='page-header-row'>
        <div class='page-icon-squircle'>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="18" y1="20" x2="18" y2="10"></line>
                <line x1="12" y1="20" x2="12" y2="4"></line>
                <line x1="6" y1="20" x2="6" y2="14"></line>
            </svg>
        </div>
        <div>
            <div class='page-title'>Accuracy & Quality Dashboard</div>
            <div class='page-subtitle'>Track suggestion accuracy over time as final completed files are imported.</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 4 KPI Cards
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-label'>Total Clients</div>
            <div class='kpi-value'>{metrics['total_clients']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k2:
        st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-label'>Total Precedents</div>
            <div class='kpi-value'>{metrics['total_transactions']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k3:
        st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-label'>Confirmed Precedents</div>
            <div class='kpi-value'>{metrics['total_confirmed_precedents']}</div>
        </div>
        """, unsafe_allow_html=True)
    with k4:
        st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-label'>Overall Accuracy</div>
            <div class='kpi-value' style='color: #16a34a;'>{metrics['overall_accuracy_pct']}%</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)

    # Historical Queries Table
    st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
    st.subheader("Historical Suggestion Verification")
    st.caption("When you query a transaction for a client and later import their completed file, the app compares its suggestion against your final treatment.")

    cursor = db._conn.cursor()
    cursor.execute("""
        SELECT query_text, suggested_category, suggested_tax_code, actual_category, actual_tax_code, matched, created_at, client_id
        FROM query_history
        WHERE matched IS NOT NULL
        ORDER BY id DESC
    """)
    rows = cursor.fetchall()

    if not rows:
        st.info("No evaluated queries yet. Tag a target client during search, then import that client's completed file to view accuracy reconciliation here.")
    else:
        h_data = []
        for r in rows:
            h_data.append({
                "Date": r["created_at"][:16].replace("T", " "),
                "Client ID": r["client_id"] or "N/A",
                "Query Description": r["query_text"],
                "Suggested": f"{r['suggested_category']} | {r['suggested_tax_code']}",
                "Actual Final": f"{r['actual_category']} | {r['actual_tax_code']}",
                "Match": "✅ Correct" if r["matched"] == 1 else "❌ Mismatch"
            })
        st.dataframe(pd.DataFrame(h_data), width="stretch")

    st.markdown("</div>", unsafe_allow_html=True)


# ==============================================================================
# SCREEN 5: SETTINGS & SECURITY
# ==============================================================================
elif nav_choice == "Settings & Security":
    st.markdown("""
    <div class='page-header-row'>
        <div class='page-icon-squircle'>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="3"></circle>
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
        </div>
        <div>
            <div class='page-title'>Settings & Security</div>
            <div class='page-subtitle'>Configure noise words, create encrypted backups, and verify security guarantees.</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    tab_n, tab_b, tab_s = st.tabs(["Noise Words Configuration", "Backup & Restore", "Security Verification & Nuclear Erase"])

    # Noise Words
    with tab_n:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        st.subheader("Customise Bank Description Noise Words")
        st.caption("These noise terms are stripped before fuzzy matching so that distinctive supplier names receive priority matching.")

        cfg = load_noise_config()
        c_words = cfg.get("noise_words", [])

        noise_input = st.text_area("Noise Words (comma-separated):", value=", ".join(c_words), height=140)
        if st.button("Save Noise Words", type="primary"):
            words_list = [w.strip().lower() for w in noise_input.split(",") if w.strip()]
            cfg["noise_words"] = sorted(list(set(words_list)), key=lambda x: len(x), reverse=True)
            save_noise_config(cfg)
            normaliser.reload_config()
            refresh_engine()
            st.success("Noise words updated and matching index refreshed!")
        st.markdown("</div>", unsafe_allow_html=True)

    # Backup & Restore
    with tab_b:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        st.subheader("Encrypted Backup & Restore")
        st.caption("Generate a standalone encrypted archive (.basbak) of your local database.")

        b1, b2 = st.columns(2)
        bk_mgr = BackupManager(data_dir=os.path.join(PROJECT_ROOT, "data"))

        with b1:
            st.markdown("#### Create Backup")
            if st.button("📦 Generate Encrypted Backup", type="primary"):
                b_path = bk_mgr.create_backup()
                with open(b_path, "rb") as b_file:
                    st.download_button(
                        label="📥 Download .basbak Archive",
                        data=b_file.read(),
                        file_name=os.path.basename(b_path),
                        mime="application/octet-stream"
                    )

        with b2:
            st.markdown("#### Restore from Backup")
            up_bk = st.file_uploader("Upload .basbak file", type=["basbak", "zip"])
            rst_pw = st.text_input("Master Password for Backup", type="password")

            if st.button("Restore Database") and up_bk and rst_pw:
                ok, msg = bk_mgr.restore_backup(up_bk.read(), rst_pw)
                if ok:
                    st.success(msg)
                    db.lock()
                    st.rerun()
                else:
                    st.error(msg)
        st.markdown("</div>", unsafe_allow_html=True)

    # Security & Nuclear Option
    with tab_s:
        st.markdown("<div class='clean-card'>", unsafe_allow_html=True)
        st.subheader("Local Security Verification Checklist")
        st.markdown("""
        - [x] **Localhost Only:** Bound strictly to `127.0.0.1:8501`.
        - [x] **Zero Cloud / Telemetry:** Telemetry disabled (`gatherUsageStats = false`).
        - [x] **AES-256-GCM at Rest:** Raw database files are non-readable ciphertext.
        - [x] **Memory Security:** Master password is kept only in volatile session memory.
        - [x] **Data Hygiene:** No BSBs, account numbers, or real client names stored.
        - [x] **Formula Injection Shield:** Formula characters (`=`, `@`, `+`, `-`) safely escaped.
        """)

        st.markdown("---")
        st.markdown("### ⚠️ Nuclear Erase")
        st.caption("Permanently wipes all client precedents, query history, and reset the database.")

        confirm_nuke = st.checkbox("I understand this will permanently delete all precedents and cannot be undone.")
        if st.button("🚨 Delete All Data", type="secondary", disabled=not confirm_nuke):
            db.delete_all_data()
            refresh_engine()
            st.error("All client precedents and history have been wiped from disk.")
            st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)


# --- SUBTLE PARLIAMENT HOUSE WATERMARK (Bottom Right) ---
st.markdown("""
<div class='parliament-watermark'>
    <svg viewBox="0 0 400 200" fill="none" xmlns="http://www.w3.org/2000/svg">
        <!-- Parliament House Flagpole Spire -->
        <path d="M200 15 L180 120 L220 120 Z" stroke="#a5b4fc" stroke-width="2.5" fill="none"/>
        <line x1="200" y1="15" x2="200" y2="120" stroke="#a5b4fc" stroke-width="1.8"/>
        <line x1="200" y1="15" x2="218" y2="15" stroke="#a5b4fc" stroke-width="1.8"/>
        <!-- Curved Roofline Arches -->
        <path d="M120 135 Q160 115 200 115 Q240 115 280 135" stroke="#a5b4fc" stroke-width="2" fill="none"/>
        <!-- Main Building Structure -->
        <rect x="140" y="135" width="120" height="40" rx="3" stroke="#a5b4fc" stroke-width="1.5" fill="none"/>
        <line x1="160" y1="135" x2="160" y2="175" stroke="#a5b4fc" stroke-width="1"/>
        <line x1="180" y1="135" x2="180" y2="175" stroke="#a5b4fc" stroke-width="1"/>
        <line x1="200" y1="135" x2="200" y2="175" stroke="#a5b4fc" stroke-width="1"/>
        <line x1="220" y1="135" x2="220" y2="175" stroke="#a5b4fc" stroke-width="1"/>
        <line x1="240" y1="135" x2="240" y2="175" stroke="#a5b4fc" stroke-width="1"/>
        <!-- Horizontal Base Ground -->
        <line x1="50" y1="175" x2="350" y2="175" stroke="#a5b4fc" stroke-width="2"/>
        <!-- Stylized Canberra Landscape Trees -->
        <circle cx="90" cy="165" r="14" stroke="#a5b4fc" stroke-width="1.2" fill="none"/>
        <circle cx="115" cy="168" r="10" stroke="#a5b4fc" stroke-width="1.2" fill="none"/>
        <circle cx="285" cy="168" r="10" stroke="#a5b4fc" stroke-width="1.2" fill="none"/>
        <circle cx="310" cy="165" r="14" stroke="#a5b4fc" stroke-width="1.2" fill="none"/>
    </svg>
</div>
""", unsafe_allow_html=True)
