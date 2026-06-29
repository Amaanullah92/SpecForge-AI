import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import time
import textwrap
import streamlit as st
from src import db
from src.auth import render_auth_ui
from src.agents import orchestrator
from src.agents.extractor import extract_text_from_pdf, extract_text_from_docx
from src.exporter import generate_docx_bytes, generate_pdf_bytes

if os.getenv("STREAMLIT_TEST_MODE") == "true":
    class DummyRes:
        url = "https://mock-google-login.com"
    class MockAuth:
        def sign_in_with_oauth(self, config):
            return DummyRes()
    db.supabase.auth = MockAuth()
    import src.auth
    src.auth.supabase.auth = MockAuth()

st.set_page_config(
    page_title="SpecForge AI",
    layout="wide",
    initial_sidebar_state="expanded"
)

LIGHT_PALETTE = {
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "text-primary": "#0F172A",
    "text-secondary": "#475569",
    "accent": "#2563EB",
    "accent-soft": "#EFF6FF",
    "border": "#E2E8F0",
    "shadow": "0 4px 20px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.04)",
}

DARK_PALETTE = {
    "bg": "#020617",
    "surface": "#1E293B",
    "text-primary": "#F8FAFC",
    "text-secondary": "#94A3B8",
    "accent": "#38BDF8",
    "accent-soft": "#0C3E5A",
    "border": "#334155",
    "shadow": "0 4px 20px rgba(0, 0, 0, 0.45), 0 1px 3px rgba(0, 0, 0, 0.2)",
}

if "theme" not in st.session_state:
    st.session_state["theme"] = "light"

active_palette = LIGHT_PALETTE if st.session_state["theme"] == "light" else DARK_PALETTE
css_vars = "; ".join(f"--{k}: {v}" for k, v in active_palette.items())

if "session" not in st.session_state or st.session_state["session"] is None:
    if st.session_state.get("theme", "light") == "dark":
        bg_style = "radial-gradient(circle at 50% 50%, rgba(56, 189, 248, 0.07) 0%, rgba(11, 15, 25, 0) 60%), var(--bg) !important"
    else:
        bg_style = "radial-gradient(circle at 50% 50%, rgba(37, 99, 235, 0.05) 0%, rgba(248, 250, 252, 0) 70%), var(--bg) !important"
else:
    bg_style = "var(--bg) !important"

if st.session_state.get("theme", "light") == "dark":
    badge_css = """
    .badge-must { background-color: #1E3A8A !important; color: #93C5FD !important; }
    .badge-should { background-color: #78350F !important; color: #FCD34D !important; }
    .badge-could { background-color: #064E3B !important; color: #6EE7B7 !important; }
    .badge-wont { background-color: #334155 !important; color: #CBD5E1 !important; }
    .badge-status-draft { border: 1px solid var(--border) !important; color: var(--text-secondary) !important; background-color: transparent !important; }
    .badge-status-confirmed { background-color: var(--accent-soft) !important; color: var(--accent) !important; }
    .badge-status-conflicted { background-color: #7F1D1D !important; color: #FCA5A5 !important; }
    """
else:
    badge_css = """
    .badge-must { background-color: #DBEAFE !important; color: #1E40AF !important; }
    .badge-should { background-color: #FEF3C7 !important; color: #92400E !important; }
    .badge-could { background-color: #D1E7DD !important; color: #0F5132 !important; }
    .badge-wont { background-color: #F1F5F9 !important; color: #475569 !important; }
    .badge-status-draft { border: 1px solid var(--border) !important; color: var(--text-secondary) !important; background-color: transparent !important; }
    .badge-status-confirmed { background-color: var(--accent-soft) !important; color: var(--accent) !important; }
    .badge-status-conflicted { background-color: #FEE2E2 !important; color: #991B1B !important; }
    """

css_code = f"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,100..900;1,9..144,100..900&family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
<style>
    :root {{
        {css_vars};
    }}
    .stApp {{
        background: {bg_style};
        color: var(--text-primary) !important;
        font-family: 'Inter', sans-serif !important;
    }}
    div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > .st-key-login_card) {{
        max-width: 450px !important;
        margin: 20px auto !important;
    }}
    div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > .st-key-login_card) > div {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 12px !important;
        box-shadow: var(--shadow) !important;
        padding: 0 !important;
    }}
    div.st-key-login_card {{
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        padding: 28px !important;
        margin: 0 !important;
        max-width: 100% !important;
        overflow: hidden !important;
    }}
    /* Force all flex children inside login_card to respect content box */
    div.st-key-login_card > div {{
        min-width: 0 !important;
        max-width: 100% !important;
        width: 100% !important;
    }}
    div.st-key-login_card [data-testid="stVerticalBlock"] {{
        min-width: 0 !important;
        max-width: 100% !important;
        width: 100% !important;
    }}
    div.st-key-login_card [data-testid="stElementContainer"] {{
        min-width: 0 !important;
        max-width: 100% !important;
        width: 100% !important;
    }}
    div.st-key-login_card [data-testid="stMarkdown"] {{
        min-width: 0 !important;
        max-width: 100% !important;
        width: 100% !important;
        color: var(--text-primary) !important;
    }}
    div.st-key-login_card [data-testid="stMarkdownContainer"] {{
        min-width: 0 !important;
        max-width: 100% !important;
        width: 100% !important;
    }}
    div.st-key-login_card [data-testid="stMarkdownContainer"] > div {{
        max-width: 100% !important;
        text-align: center !important;
        color: var(--text-primary) !important;
    }}
    /* Constrain Google button */
    div.st-key-login_card a {{
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        gap: 12px !important;
        width: 100% !important;
        max-width: 100% !important;
        margin: 12px 0 !important;
        box-sizing: border-box !important;
    }}
    div.st-key-login_card [data-testid="stMarkdownContainer"] > p {{
        max-width: 100% !important;
        width: 100% !important;
        margin: 0 !important;
        color: var(--text-primary) !important;
    }}
    div.st-key-chat_container,
    div.st-key-completeness_container,
    div.st-key-requirements_container,
    div.st-key-srs_container {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 12px !important;
        box-shadow: var(--shadow) !important;
        overflow: hidden !important;
        padding: 20px !important;
        margin: 12px !important;
        width: calc(100% - 24px) !important;
        box-sizing: border-box !important;
    }}
    div.st-key-chat_container div[data-testid="stScrollableContainer"] > div,
    div.st-key-completeness_container div[data-testid="stScrollableContainer"] > div,
    div.st-key-requirements_container div[data-testid="stScrollableContainer"] > div,
    div.st-key-srs_container div[data-testid="stScrollableContainer"] > div {{
        padding-right: 24px !important;
        padding-left: 8px !important;
        box-sizing: border-box !important;
    }}
    div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-testid="stTextInputRootElement"], div[data-testid="stTextAreaRootElement"] {{
        border: 1px solid var(--border) !important;
        background-color: var(--bg) !important;
        border-radius: 6px !important;
        transition: all 0.2s ease !important;
    }}
    div[data-baseweb="input"] input, div[data-baseweb="textarea"] textarea, div[data-testid="stTextInputRootElement"] input, div[data-testid="stTextAreaRootElement"] textarea {{
        background-color: transparent !important;
        color: var(--text-primary) !important;
    }}
    div[data-baseweb="input"]:focus-within, div[data-baseweb="textarea"]:focus-within, div[data-testid="stTextInputRootElement"]:focus-within, div[data-testid="stTextAreaRootElement"]:focus-within {{
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 1px var(--accent) !important;
    }}
    .chat-container {{
        display: flex;
        flex-direction: column;
        gap: 16px;
        margin-bottom: 24px;
        padding: 8px;
    }}
    .user-bubble {{
        display: block;
        box-sizing: border-box !important;
        background-color: var(--accent-soft) !important;
        color: var(--text-primary) !important;
        padding: 12px 16px !important;
        border-radius: 12px 12px 2px 12px !important;
        max-width: 80%;
        margin-left: auto !important;
        margin-right: 60px !important;
        margin-bottom: 24px !important;
        margin-top: 24px !important;
        border: 1px solid var(--accent) !important;
        font-size: 0.95em;
        line-height: 1.5;
        box-shadow: 0 1px 2px rgba(0,0,0,0.05);
    }}
    .agent-bubble {{
        display: block;
        box-sizing: border-box !important;
        background-color: var(--surface) !important;
        color: var(--text-primary) !important;
        padding: 12px 16px !important;
        border-radius: 12px 12px 12px 2px !important;
        max-width: 80%;
        margin-right: 24px !important;
        margin-left: 16px !important;
        margin-bottom: 24px !important;
        margin-top: 24px !important;
        border: 1px solid var(--border) !important;
        font-size: 0.95em;
        line-height: 1.5;
        box-shadow: 0 1px 2px rgba(0,0,0,0.02);
    }}
    .completeness-card {{
        width: calc(100% - 60px) !important;
        margin-right: 60px !important;
        box-sizing: border-box !important;
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 8px !important;
        padding: 28px !important;
        margin-bottom: 24px !important;
        box-shadow: 0 1px 2px rgba(0,0,0,0.02) !important;
    }}
    .completeness-header {{
        width: 100% !important;
        box-sizing: border-box !important;
        display: flex;
        justify-content: space-between;
        margin-bottom: 6px;
        font-size: 0.9em;
        font-weight: 600;
        color: var(--text-primary);
    }}
    .completeness-bar-track {{
        width: 100% !important;
        box-sizing: border-box !important;
        height: 6px;
        background-color: var(--border);
        border-radius: 3px;
        overflow: hidden;
        margin-bottom: 12px;
    }}
    .completeness-bar-fill {{
        height: 100%;
        background-color: var(--accent);
        border-radius: 3px;
        transition: width 0.3s ease;
    }}
    .requirement-card {{
        width: calc(100% - 60px) !important;
        margin-right: 60px !important;
        box-sizing: border-box !important;
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 20px !important;
        padding: 32px !important;
        margin-bottom: 20px !important;
        box-shadow: 0 1px 2px rgba(0,0,0,0.02) !important;
    }}
    .conflict-card {{
        width: calc(100% - 60px) !important;
        margin-right: 60px !important;
        box-sizing: border-box !important;
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-left: 4px solid #EF4444 !important;
        border-radius: 8px !important;
        padding: 32px !important;
        margin-bottom: 20px !important;
        box-shadow: 0 1px 2px rgba(0,0,0,0.02) !important;
    }}
    div.st-key-requirements_container div[data-testid="stAlert"],
    div.st-key-srs_container div[data-testid="stAlert"],
    div.st-key-requirements_container div[data-testid="stButton"],
    div.st-key-srs_container div[data-testid="stButton"] {{
        width: calc(100% - 60px) !important;
        margin-right: 60px !important;
    }}
    div.st-key-srs_container div[data-testid="stMarkdownContainer"] {{
        padding-right: 60px !important;
        box-sizing: border-box !important;
    }}
    .badge {{
        display: inline-block !important;
        padding: 3px 8px !important;
        border-radius: 9999px !important;
        font-size: 0.75em !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        margin-right: 6px !important;
    }}
    {badge_css}
    button[data-baseweb="tab"] {{
        color: var(--text-secondary) !important;
        font-weight: 500 !important;
        font-size: 14px !important;
        font-family: 'Inter', sans-serif !important;
        transition: all 0.2s ease !important;
    }}
    button[data-baseweb="tab"]:hover {{
        color: var(--accent) !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: var(--accent) !important;
        font-weight: 600 !important;
        border-bottom: 2px solid var(--accent) !important;
    }}
    div[data-testid="stTabBar"] {{
        border-bottom: 1px solid var(--border) !important;
    }}
    div[data-testid="stAppViewBlockContainer"] {{
        opacity: 1 !important;
    }}
    div[data-testid="stAppViewContainer"] {{
        opacity: 1 !important;
    }}
    .stApp.stRunning {{
        opacity: 1 !important;
    }}

    /* Streamlit Native Widget Overrides */
    
    /* Buttons */
    div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button {{
        background-color: var(--text-primary) !important;
        color: var(--bg) !important;
        border: none !important;
    }}
    div.st-key-login_card div[data-testid="stButton"] button p, 
    div.st-key-login_card div[data-testid="stDownloadButton"] button p,
    div[data-testid="stButton"] button p, 
    div[data-testid="stDownloadButton"] button p {{
        color: var(--bg) !important;
    }}
    div[data-testid="stButton"] button:hover, div[data-testid="stDownloadButton"] button:hover {{
        background-color: var(--accent) !important;
        color: #FFFFFF !important;
    }}
    div[data-testid="stButton"] button:hover p, div[data-testid="stDownloadButton"] button:hover p {{
        color: #FFFFFF !important;
    }}
    
    /* Selectbox */
    div[data-baseweb="select"] > div {{
        background-color: var(--bg) !important;
        color: var(--text-primary) !important;
        border-color: var(--border) !important;
    }}
    div[data-baseweb="select"] > div:hover {{
        border-color: var(--accent) !important;
    }}
    div[data-baseweb="popover"] {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
    }}
    ul[role="listbox"] {{
        background-color: var(--surface) !important;
        color: var(--text-primary) !important;
    }}
    ul[role="listbox"] li {{
        color: var(--text-primary) !important;
    }}
    ul[role="listbox"] li:hover, ul[role="listbox"] li[aria-selected="true"] {{
        background-color: var(--accent-soft) !important;
        color: var(--accent) !important;
    }}
    
    /* Toggle */
    label[data-testid="stToggle"] {{
        color: var(--text-primary) !important;
    }}
    
    /* File Uploader */
    section[data-testid="stFileUploader"] {{
        background-color: var(--surface) !important;
    }}
    [data-testid="stFileUploaderDropzone"] {{
        background-color: var(--bg) !important;
        border: 1px dashed var(--border) !important;
        color: var(--text-primary) !important;
    }}
    [data-testid="stFileUploaderDropzone"]:hover {{
        border-color: var(--accent) !important;
    }}
    [data-testid="stFileUploaderDropzone"] > div {{
        color: var(--text-primary) !important;
    }}
    [data-testid="stFileUploaderDropzone"] svg {{
        fill: var(--text-secondary) !important;
    }}
    
    /* Expander */
    details[data-testid="stExpander"] {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 8px !important;
    }}
    details[data-testid="stExpander"] summary {{
        color: var(--text-primary) !important;
    }}
    details[data-testid="stExpander"] summary:hover {{
        color: var(--accent) !important;
    }}
    details[data-testid="stExpander"] summary svg {{
        fill: var(--text-primary) !important;
    }}
    
    /* Chat Input */
    div[data-testid="stChatInput"] {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
    }}
    div[data-testid="stChatInput"] textarea {{
        color: var(--text-primary) !important;
        background-color: transparent !important;
    }}
    div[data-testid="stChatInput"]:focus-within {{
        border-color: var(--accent) !important;
    }}
    
    /* Popover */
    div[data-testid="stPopoverBody"] {{
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-primary) !important;
    }}
    
    /* Sidebar */
    section[data-testid="stSidebar"] {{
        background-color: var(--surface) !important;
        border-right: 1px solid var(--border) !important;
    }}
    section[data-testid="stSidebar"] > div {{
        color: var(--text-primary) !important;
    }}
    
    /* Alerts (Info, Success, Error, Warning) */
    div[data-testid="stAlert"] {{
        background-color: var(--bg) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-primary) !important;
    }}
    div[data-testid="stAlert"] [data-testid="stMarkdownContainer"] p {{
        color: var(--text-primary) !important;
    }}
    
    /* Headings */
    h1, h2, h3, h4, h5, h6 {{
        color: var(--text-primary) !important;
    }}
    
    /* Labels */
    label, .stTextInput label, .stSelectbox label, .stTextArea label {{
        color: var(--text-primary) !important;
    }}
    
    /* Spinner */
    [data-testid="stSpinner"] > div {{
        color: var(--text-primary) !important;
    }}

    ::-webkit-scrollbar {{
        width: 6px;
        height: 6px;
    }}
    ::-webkit-scrollbar-track {{
        background: transparent;
    }}
    ::-webkit-scrollbar-thumb {{
        background: var(--border);
        border-radius: 3px;
    }}
    ::-webkit-scrollbar-thumb:hover {{
        background: var(--text-secondary);
    }}
</style>

"""

st.markdown(" ".join(css_code.split()), unsafe_allow_html=True)

# 1. Check if we need to handle logout parameter
if "logout" in st.query_params:
    st.query_params.clear()
    st.session_state["session"] = None
    st.session_state.pop("project_id", None)
    st.session_state.pop("cookies_persisted", None)
    st.rerun()

# 2. Check if we need to restore session from URL parameters (guarantees race-condition safety on login/redirect)
params = st.query_params
if "restore_access_token" in params:
    restore_token = params["restore_access_token"]
    restore_refresh = params.get("restore_refresh_token", "")
    try:
        res = db.supabase.auth.set_session(restore_token, restore_refresh)
        if res.session:
            st.session_state["session"] = res.session
            st.session_state["user_id"] = res.session.user.id
            st.session_state["cookies_persisted"] = True
            profile = db.get_profile(res.session.user.id)
            if profile:
                st.session_state["theme"] = profile.get("theme_preference", "light")
            else:
                st.session_state["theme"] = "light"
    except Exception:
        pass
    st.query_params.clear()
    st.rerun()

# 3. Check cookies for session restoration (for standard refreshes)
cookies = st.context.cookies
access_token = cookies.get("sb_access_token")
refresh_token = cookies.get("sb_refresh_token")

if access_token and ("session" not in st.session_state or st.session_state["session"] is None):
    try:
        res = db.supabase.auth.set_session(access_token, refresh_token or "")
        if res.session:
            st.session_state["session"] = res.session
            st.session_state["user_id"] = res.session.user.id
            st.session_state["cookies_persisted"] = True
            profile = db.get_profile(res.session.user.id)
            if profile:
                st.session_state["theme"] = profile.get("theme_preference", "light")
            else:
                st.session_state["theme"] = "light"
    except Exception:
        pass

if "session" not in st.session_state or st.session_state["session"] is None:
    if st.session_state.get("logout_in_progress"):
        st.session_state["logout_in_progress"] = False
        st.components.v1.html(f"""
        <script>
        window.parent.document.cookie = "sb_access_token=; path=/; max-age=0; SameSite=Lax";
        window.parent.document.cookie = "sb_refresh_token=; path=/; max-age=0; SameSite=Lax";
        </script>
        """, height=0, width=0)
        
    render_auth_ui()
    st.stop()

if not st.session_state.get("cookies_persisted"):
    sess = st.session_state["session"]
    st.components.v1.html(f"""
    <script>
    window.parent.document.cookie = "sb_access_token={sess.access_token}; path=/; max-age=2592000; SameSite=Lax";
    window.parent.document.cookie = "sb_refresh_token={sess.refresh_token}; path=/; max-age=2592000; SameSite=Lax";
    </script>
    """, height=0, width=0)
    st.session_state["cookies_persisted"] = True

user_id = st.session_state["user_id"]
profile = db.get_profile(user_id)
if profile:
    pass # Removed theme sync to force light mode
st.session_state["theme"] = "light"

# 3. Sidebar: Theme Preference, Project Selector, Ingestion Status
with st.sidebar:
    st.markdown("<div style='font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary); margin-bottom: 12px;'>Profile Settings</div>", unsafe_allow_html=True)
    st.write(f"Logged in as: `{st.session_state['session'].user.email}`")
    
    # Dark mode toggle removed as requested
        
    st.markdown("<div style='border-top: 1px solid var(--border); margin: 20px 0;'></div>", unsafe_allow_html=True)
    st.markdown("<div style='font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary); margin-bottom: 12px;'>Projects</div>", unsafe_allow_html=True)
    
    projects = db.get_projects(user_id)
    project_names = [p["name"] for p in projects] if projects else []
    
    # Create project trigger
    with st.expander("New Project"):
        new_proj_name = st.text_input("Project Name")
        new_proj_type = st.selectbox("Project Type", ["Web App", "Mobile App", "Desktop Software", "API Service", "Data Pipeline", "General"])
        if st.button("Create Project", use_container_width=True):
            if new_proj_name:
                created_p = db.create_project(user_id, new_proj_name, new_proj_type)
                if created_p:
                    st.session_state["project_id"] = created_p["id"]
                    db.add_message(created_p["id"], "system", f"Project initialized: {new_proj_name} ({new_proj_type})")
                    # Seed first message from interviewer
                    db.add_message(created_p["id"], "interviewer_agent", "Hello, I am your Business Analyst. Let's gather the requirements for this project! What is the primary purpose of this software?")
                    st.success("Project created!")
                    st.rerun()
            else:
                st.error("Enter project name")

    # Auth routing
    token = st.query_params.get("token")
    if "user_id" not in st.session_state and not token:
        auth.show_auth_page()
        st.stop()
    if projects:
        selected_index = 0
        if "project_id" in st.session_state:
            # Match current selection
            for idx, p in enumerate(projects):
                if p["id"] == st.session_state["project_id"]:
                    selected_index = idx
                    break
        else:
            st.session_state["project_id"] = projects[0]["id"]
            
        selected_proj_name = st.selectbox("Select Active Project", project_names, index=selected_index)
        
        # Sync selection back to state
        for p in projects:
            if p["name"] == selected_proj_name:
                if st.session_state.get("project_id") != p["id"]:
                    st.session_state["project_id"] = p["id"]
                    st.session_state.pop("srs_markdown", None)  # Reset SRS cache
                    st.rerun()
                break
        
        active_proj_sidebar = projects[selected_index]
        st.markdown(f"""
        <div style="
            background-color: var(--accent-soft);
            border: 1px solid var(--accent);
            border-radius: 6px;
            padding: 10px 14px;
            margin-top: 16px;
            margin-bottom: 8px;
        ">
            <div style="font-size: 11px; font-weight: 600; text-transform: uppercase; color: var(--accent);">Active Project</div>
            <div style="font-size: 14px; font-weight: 700; color: var(--text-primary); margin-top: 2px;">{active_proj_sidebar.get('name', 'N/A')}</div>
            <div style="font-size: 11px; color: var(--text-secondary); margin-top: 2px;">Type: {active_proj_sidebar.get('project_type', 'General')}</div>
        </div>
        """, unsafe_allow_html=True)
                
    st.markdown("<div style='border-top: 1px solid var(--border); margin: 20px 0;'></div>", unsafe_allow_html=True)
    if st.button("Sign Out", use_container_width=True):
        try:
            db.supabase.auth.sign_out()
        except Exception:
            pass
        st.session_state["session"] = None
        st.session_state.pop("project_id", None)
        st.session_state.pop("cookies_persisted", None)
        st.session_state["logout_in_progress"] = True
        st.rerun()

# Stop execution if there are no active projects
if "project_id" not in st.session_state:
    st.info("Please create a new project in the sidebar to begin.")
    st.stop()

# 4. Main Two-Column Dashboard Layout
project_id = st.session_state["project_id"]
active_project = db.get_project(project_id)
requirements_list = db.get_requirements(project_id)
completeness_list = db.get_completeness_scores(project_id)
conflict_flags = db.get_conflict_flags(project_id, resolved=False)

col_chat, col_data = st.columns([1.1, 1.0])

# --- LEFT COLUMN: Chat Interview & Documents ---
with col_chat:
    st.markdown(f"<h1>Interview & Documents</h1>", unsafe_allow_html=True)
    st.markdown(f"Active Project: **{active_project.get('name', 'N/A')}** | Phase: `{active_project.get('phase', 'intake').upper()}`")
    
    # Document Upload Panel
    with st.expander("Upload Source Documents (PDF, DOCX, TXT)"):
        uploaded_file = st.file_uploader("Drop requirements documents, notes, or RFP here", type=["pdf", "docx", "txt"])
        if uploaded_file is not None:
            if st.button("Ingest Document", use_container_width=True):
                with st.spinner("Extracting content from document..."):
                    try:
                        file_bytes = uploaded_file.read()
                        file_name = uploaded_file.name
                        
                        # Preprocessing text extraction
                        file_text = ""
                        if file_name.endswith(".pdf"):
                            file_text = extract_text_from_pdf(file_bytes)
                        elif file_name.endswith(".docx"):
                            file_text = extract_text_from_docx(file_bytes)
                        else:
                            file_text = file_bytes.decode("utf-8", errors="ignore")
                            
                        # Save document record & upload to storage
                        doc = db.upload_document(project_id, file_name, file_bytes)
                        if doc:
                            # Run async orchestrator ingestion
                            asyncio.run(orchestrator.run_document_extraction(project_id, doc["id"], file_text))
                            st.success("Document ingested successfully!")
                            st.rerun()
                    except Exception as e:
                        st.error(f"Failed to extract document: {str(e)}")

    st.markdown("<div style='margin-bottom: 16px;'></div>", unsafe_allow_html=True)
    # Chat Transcript Panel
    messages = db.get_messages(project_id)
    
    # Display message bubbles
    chat_container = st.container(height=520, key="chat_container")
    with chat_container:
        for m in messages:
            if m["role"] == "user":
                st.markdown(f"<div class='user-bubble'><strong>You</strong><br/>{m['content']}</div>", unsafe_allow_html=True)
            elif m["role"] == "interviewer_agent":
                st.markdown(f"<div class='agent-bubble'><strong>Business Analyst Agent</strong><br/>{m['content']}</div>", unsafe_allow_html=True)
        
    # Message Input
    user_input = st.chat_input("Reply to the Business Analyst...")
    
    if user_input:
        with chat_container:
            # Show bubble immediately
            st.markdown(f"<div class='user-bubble'><strong>You</strong><br/>{user_input}</div>", unsafe_allow_html=True)
            
            with st.spinner("Agent is analyzing and formulating reply..."):
                # Run async orchestration turn
                asyncio.run(orchestrator.run_chat_turn(project_id, user_input))
                st.rerun()

# --- RIGHT COLUMN: Structured Requirements, Completeness & Export ---
with col_data:
    st.markdown(f"<h1>Requirements Dashboard</h1>", unsafe_allow_html=True)
    
    tab_progress, tab_requirements, tab_srs = st.tabs(["Completeness", "Gathered Requirements", "Generate SRS"])
    
    with tab_progress:
        with st.container(height=580, key="completeness_container"):
            st.markdown("### Category Completeness Scores")
            
            # Core categories to track
            core_categories = ["functional", "non_functional", "constraint", "assumption"]
            nfr_categories = ["performance", "security", "usability", "scalability", "reliability", "maintainability"]
            
            # Load scores into dictionary
            scores_dict = {c["category"]: float(c["score"]) for c in completeness_list}
            
            st.write("#### Core Requirements:")
            for cat in core_categories:
                score = scores_dict.get(cat, 0.0)
                st.markdown(
                    f"""
                    <div class="completeness-card">
                        <div class="completeness-header">
                            <span style="text-transform: capitalize;">{cat.replace('_', ' ')}</span>
                            <span style="flex-shrink: 0; padding-left: 8px;">{score * 100:.0f}%</span>
                        </div>
                        <div class="completeness-bar-track">
                            <div class="completeness-bar-fill" style="width: {score * 100}%;"></div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                
            st.write("#### Non-Functional Requirements (NFR) Subcategories:")
            for cat in nfr_categories:
                score = scores_dict.get(cat, 0.0)
                st.markdown(
                    f"""
                    <div class="completeness-card">
                        <div class="completeness-header">
                            <span style="text-transform: capitalize;">{cat}</span>
                            <span style="flex-shrink: 0; padding-left: 8px;">{score * 100:.0f}%</span>
                        </div>
                        <div class="completeness-bar-track">
                            <div class="completeness-bar-fill" style="width: {score * 100}%;"></div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

    with tab_requirements:
        with st.container(height=580, key="requirements_container"):
            st.markdown("### Gathered Requirements List")
            
            if conflict_flags:
                st.markdown("#### ⚠️ Open Issues & Conflicts")
                for flag in conflict_flags:
                    st.markdown(
                        f"""
                        <div class="conflict-card">
                            <strong>{flag['flag_type'].upper()}:</strong> {flag['explanation']}<br/>
                            <em style="color: var(--text-secondary);">Clarifying focus: "{flag['suggested_question']}"</em>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                        
            # Render Categorized requirements
            categories = ["functional", "non_functional", "constraint", "assumption"]
            
            for cat in categories:
                cat_reqs = [r for r in requirements_list if r["category"] == cat]
                
                with st.expander(f"{cat.upper()} ({len(cat_reqs)})", expanded=True):
                    if not cat_reqs:
                        st.write("No requirements gathered yet in this category.")
                    for req in cat_reqs:
                        # Priority badges
                        p_badge = f"<span class='badge badge-{req['priority']}'>{req['priority']}</span>" if req['priority'] else ""
                        # Status badge
                        s_badge = f"<span class='badge badge-status-{req['status']}'>{req['status']}</span>"
                        
                        # Traceability detail
                        trace_refs = db.get_source_refs(req["id"])
                        trace_details = []
                        for ref in trace_refs:
                            ref_details = f"Sourced from {ref['source_type']}"
                            if ref['excerpt']:
                                ref_details += f" (excerpt: \"{ref['excerpt']}\")"
                            trace_details.append(ref_details)
                        trace_str = "<br/>".join(trace_details) if trace_details else "Gathered via conversational consensus"
                        
                        st.markdown(
                            f"""
                            <div class="requirement-card">
                                <div style="margin-bottom: 6px;">
                                    {p_badge} {s_badge}
                                </div>
                                <div style="font-size: 0.95em; color: var(--text-primary); margin-bottom: 8px;">
                                    {req['text']}
                                </div>
                                <div style="font-size: 0.8em; color: var(--text-secondary); border-top: 1px solid var(--border); padding-top: 6px; margin-top: 6px;">
                                    <strong>Traceability:</strong><br/>{trace_str}
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True
                        )
                        
                        # Quick Actions
                        col_act1, col_act2 = st.columns([1.2, 2.0])
                        with col_act1:
                            if req["status"] != "confirmed":
                                if st.button("Confirm", key=f"conf_{req['id']}", use_container_width=True):
                                    db.update_requirement(req["id"], {"status": "confirmed"})
                                    st.rerun()
                        with col_act2:
                            with st.popover("Edit Requirement", use_container_width=True):
                                edited_text = st.text_area("Edit Statement", value=req["text"], key=f"edit_txt_{req['id']}")
                                if st.button("Save", key=f"save_{req['id']}", use_container_width=True):
                                    db.update_requirement(req["id"], {"text": edited_text, "status": "clarified"})
                                    st.rerun()

    with tab_srs:
        with st.container(height=580, key="srs_container"):
            st.markdown("### Generate SRS Document")
            
            # Check completeness recommendation
            low_completeness = any(scores_dict.get(cat, 0.0) < 0.7 for cat in core_categories)
            if low_completeness:
                st.warning("⚠️ Some core requirements categories are below 70% completeness. It is recommended to continue the interview process, but you can still generate the draft SRS.")
                
            if st.button("Generate IEEE 29148 SRS", use_container_width=True):
                with st.spinner("Generating document structure and text..."):
                    srs_md = asyncio.run(orchestrator.generate_srs(project_id))
                    st.session_state["srs_markdown"] = srs_md
                    st.rerun()
                    
            if "srs_markdown" in st.session_state:
                st.markdown("<hr style='border:0; border-top:1px solid var(--border); margin:16px 0;'/>", unsafe_allow_html=True)
                st.write("#### Generated SRS Preview:")
                
                # Show markdown preview
                st.markdown(st.session_state["srs_markdown"])
                
                st.markdown("<hr style='border:0; border-top:1px solid var(--border); margin:16px 0;'/>", unsafe_allow_html=True)
                st.write("#### Export Document:")
                
                docx_data = generate_docx_bytes(st.session_state["srs_markdown"])
                pdf_data = generate_pdf_bytes(st.session_state["srs_markdown"])
                
                col_exp1, col_exp2 = st.columns(2)
                with col_exp1:
                    st.download_button(
                        label="Download DOCX",
                        data=docx_data,
                        file_name=f"{active_project.get('name', 'SRS')}_Specification.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True
                    )
                with col_exp2:
                    st.download_button(
                        label="Download PDF",
                        data=pdf_data,
                        file_name=f"{active_project.get('name', 'SRS')}_Specification.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
