"""Redesigned Executive Bento Theme System (Editorial Slate Light / Obsidian Terminal Dark).

Includes bulletproof React Portal / BaseWeb popover overrides so every selectbox,
multiselect option, tag, calendar date-picker, radio pill, tooltip, and sidebar
element maintains WCAG AA contrast in both Light and Dark modes.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from src.config import get_theme


def inject_theme_css(theme_mode: str = "light") -> dict[str, str]:
    """Inject complete CSS variable system and responsive Bento layout rules."""
    t = get_theme(theme_mode)
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        :root {{
            color-scheme: {t['color_scheme']};
            --z-bg: {t['bg']};
            --z-sidebar: {t['sidebar_bg']};
            --z-surface: {t['surface']};
            --z-surface-alt: {t['surface_alt']};
            --z-input-bg: {t['input_bg']};
            --z-popover-bg: {t['popover_bg']};
            --z-opt-hover-bg: {t['option_hover_bg']};
            --z-opt-hover-text: {t['option_hover_text']};
            --z-tag-bg: {t['tag_bg']};
            --z-tag-text: {t['tag_text']};
            --z-hover: {t['hover_bg']};
            --z-border: {t['border']};
            --z-border-subtle: {t['border_subtle']};
            --z-text: {t['text']};
            --z-text-secondary: {t['text_secondary']};
            --z-text-muted: {t['text_muted']};
            --z-accent: {t['accent']};
            --z-accent-text: {t['accent_text']};
            --z-night: {t['night']};
            --z-day: {t['day']};
            --z-pos: {t['positive']};
            --z-pos-bg: {t['positive_bg']};
            --z-neg: {t['negative']};
            --z-neg-bg: {t['negative_bg']};
            --z-warn: {t['warning']};
            --z-warn-bg: {t['warning_bg']};
        }}

        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
            background-color: var(--z-bg) !important;
            color: var(--z-text) !important;
            color-scheme: {t['color_scheme']} !important;
        }}

        [data-testid="stHeader"] {{
            background-color: transparent !important;
        }}
        [data-testid="stHeader"] button, [data-testid="stHeader"] svg {{
            color: var(--z-text) !important;
            fill: var(--z-text) !important;
        }}

        .stApp {{
            overflow-x: hidden;
        }}

        [data-testid="stAppViewBlockContainer"],
        .main .block-container,
        .block-container {{
            padding-top: 3.9rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1440px !important;
        }}

        /* Universal text contrast */
        .stApp p, .stApp li, .stApp label,
        .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li,
        [data-testid="stMarkdownContainer"] strong,
        [data-testid="stWidgetLabel"] p,
        [data-testid="stWidgetLabel"] label {{
            color: var(--z-text) !important;
        }}
        [data-testid="stCaptionContainer"] p,
        .stApp small {{
            color: var(--z-text-muted) !important;
        }}

        /* Left Rail Sidebar */
        section[data-testid="stSidebar"] {{
            background-color: var(--z-sidebar) !important;
            border-right: 1px solid var(--z-border) !important;
        }}
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] h4 {{
            color: var(--z-text) !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
            color: var(--z-text-muted) !important;
        }}
        section[data-testid="stSidebar"] hr {{
            border-color: var(--z-border-subtle) !important;
            margin: 0.7rem 0 !important;
        }}
        .sidebar-brand-card {{
            background-color: var(--z-surface-alt);
            border: 1px solid var(--z-border);
            border-radius: 10px;
            padding: 0.75rem 0.9rem;
            margin-bottom: 0.65rem;
        }}
        .sidebar-brand-title {{
            font-size: 0.92rem;
            font-weight: 800;
            letter-spacing: 0.04em;
            color: var(--z-text);
            line-height: 1.2;
        }}
        .sidebar-brand-sub {{
            font-size: 0.74rem;
            color: var(--z-text-muted);
            margin-top: 0.15rem;
        }}

        /* Radio Navigation (Sidebar Sections + Top Pill Bar) — Always 100% visible! */
        [data-testid="stRadio"] > div,
        [data-testid="stRadio"] [role="radiogroup"] {{
            gap: 0.35rem !important;
            flex-wrap: wrap !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] > div,
        section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {{
            flex-direction: column !important;
            width: 100% !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] label {{
            width: 100% !important;
            box-sizing: border-box !important;
            justify-content: flex-start !important;
        }}
        [data-testid="stRadio"] label {{
            background-color: var(--z-surface) !important;
            border: 1px solid var(--z-border) !important;
            border-radius: 8px !important;
            padding: 0.42rem 0.75rem !important;
            margin: 0 !important;
            cursor: pointer !important;
            transition: all 0.15s ease !important;
        }}
        [data-testid="stRadio"] label:hover,
        section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {{
            border-color: var(--z-accent) !important;
            background-color: var(--z-hover) !important;
        }}
        [data-testid="stRadio"] label p,
        section[data-testid="stSidebar"] [data-testid="stRadio"] label p {{
            font-size: 0.82rem !important;
            font-weight: 500 !important;
            color: var(--z-text) !important;
            -webkit-text-fill-color: var(--z-text) !important;
        }}
        [data-testid="stRadio"] label:has(input:checked),
        section[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {{
            background-color: var(--z-accent) !important;
            border-color: var(--z-accent) !important;
        }}
        [data-testid="stRadio"] label:has(input:checked) p,
        [data-testid="stRadio"] label:has(input:checked) span,
        section[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) p,
        section[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) span {{
            color: var(--z-accent-text) !important;
            -webkit-text-fill-color: var(--z-accent-text) !important;
            font-weight: 600 !important;
        }}
        [data-testid="stRadio"] label > div:first-child {{
            display: none !important;
        }}

        /* Toggle & Checkbox labels */
        [data-testid="stToggle"] label p,
        [data-testid="stCheckbox"] label p {{
            color: var(--z-text) !important;
            font-size: 0.84rem !important;
            font-weight: 500 !important;
        }}

        /* Inputs, Selectbox, Multiselect, DateInput, NumberInput */
        [data-baseweb="select"] > div,
        [data-baseweb="select"] [role="combobox"],
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"],
        .stDateInput input,
        .stTextInput input,
        .stNumberInput input,
        .stTextArea textarea {{
            background-color: var(--z-input-bg) !important;
            color: var(--z-text) !important;
            border-color: var(--z-border) !important;
            border-radius: 7px !important;
        }}
        [data-baseweb="select"] div,
        [data-baseweb="select"] span,
        [data-baseweb="select"] input,
        [data-baseweb="select"] svg,
        [data-baseweb="input"] input,
        [data-baseweb="input"] svg,
        section[data-testid="stSidebar"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-baseweb="select"] input,
        section[data-testid="stSidebar"] [data-baseweb="select"] svg {{
            color: var(--z-text) !important;
            fill: var(--z-text) !important;
            -webkit-text-fill-color: var(--z-text) !important;
        }}
        input::placeholder,
        textarea::placeholder,
        [data-baseweb="select"] input::placeholder {{
            color: var(--z-text-muted) !important;
            -webkit-text-fill-color: var(--z-text-muted) !important;
            opacity: 0.85 !important;
        }}

        /* Multiselect selected chips (high contrast + clean wrapping) */
        span[data-baseweb="tag"],
        section[data-testid="stSidebar"] span[data-baseweb="tag"] {{
            background-color: var(--z-tag-bg) !important;
            border: 1px solid var(--z-accent) !important;
            color: var(--z-tag-text) !important;
            border-radius: 6px !important;
            max-width: 100% !important;
            height: auto !important;
            white-space: normal !important;
            margin: 2px 3px 2px 0 !important;
        }}
        span[data-baseweb="tag"] span,
        span[data-baseweb="tag"] svg,
        section[data-testid="stSidebar"] span[data-baseweb="tag"] span,
        section[data-testid="stSidebar"] span[data-baseweb="tag"] svg {{
            color: var(--z-tag-text) !important;
            fill: var(--z-tag-text) !important;
            -webkit-text-fill-color: var(--z-tag-text) !important;
        }}

        /* === BULLETPROOF REACT PORTAL / DROPDOWN / CALENDAR DARK & LIGHT OVERRIDES === */
        body div[data-baseweb="popover"],
        body div[data-baseweb="popover"] > div,
        body div[data-baseweb="menu"],
        body ul[role="listbox"],
        body [data-testid="stSelectboxVirtualDropdown"],
        body [data-testid="stSelectboxVirtualDropdown"] *,
        body [data-testid="stVirtualDropdown"],
        body [data-testid="stVirtualDropdown"] *,
        body [data-baseweb="calendar"],
        body [data-baseweb="calendar"] div {{
            background-color: var(--z-popover-bg) !important;
            color: var(--z-text) !important;
            border-color: var(--z-border) !important;
        }}
        body div[data-baseweb="popover"] input {{
            background-color: var(--z-input-bg) !important;
            color: var(--z-text) !important;
            -webkit-text-fill-color: var(--z-text) !important;
            border-color: var(--z-border) !important;
        }}
        body div[data-baseweb="popover"] {{
            border: 1px solid var(--z-border) !important;
            border-radius: 8px !important;
            box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35) !important;
        }}
        body ul[role="listbox"] li,
        body [data-baseweb="menu"] li,
        body [role="option"],
        body [role="option"] > div,
        body [role="option"] span,
        body [role="option"] p {{
            background-color: var(--z-popover-bg) !important;
            color: var(--z-text) !important;
            -webkit-text-fill-color: var(--z-text) !important;
        }}
        body [role="option"][aria-disabled="true"],
        body [role="option"][aria-disabled="true"] span {{
            color: var(--z-text-muted) !important;
            -webkit-text-fill-color: var(--z-text-muted) !important;
            opacity: 0.7 !important;
        }}
        body [role="option"]:hover,
        body [role="option"]:hover > div,
        body [role="option"]:hover span,
        body [role="option"]:hover p,
        body [role="option"][aria-selected="true"],
        body [role="option"][aria-selected="true"] > div,
        body [role="option"][aria-selected="true"] span,
        body [role="option"][aria-selected="true"] p,
        body [role="option"][aria-highlighted="true"],
        body [role="option"][aria-highlighted="true"] > div,
        body [role="option"][aria-highlighted="true"] span,
        body [role="option"][aria-highlighted="true"] p {{
            background-color: var(--z-opt-hover-bg) !important;
            color: var(--z-opt-hover-text) !important;
            -webkit-text-fill-color: var(--z-opt-hover-text) !important;
        }}
        body [data-testid="stTooltipContent"],
        body [data-baseweb="tooltip"] div {{
            background-color: var(--z-popover-bg) !important;
            color: var(--z-text) !important;
            border: 1px solid var(--z-border) !important;
        }}
        body [data-baseweb="calendar"] button,
        body [data-baseweb="calendar"] div {{
            color: var(--z-text) !important;
        }}
        body [data-baseweb="calendar"] [aria-selected="true"] {{
            background-color: var(--z-accent) !important;
            color: var(--z-accent-text) !important;
        }}

        /* Buttons & Download buttons */
        .stButton > button, .stDownloadButton > button {{
            background-color: var(--z-surface) !important;
            color: var(--z-text) !important;
            border: 1px solid var(--z-border) !important;
            border-radius: 7px !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            transition: all 0.15s ease !important;
        }}
        .stButton > button p, .stDownloadButton > button p {{
            color: var(--z-text) !important;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover {{
            border-color: var(--z-accent) !important;
            background-color: var(--z-hover) !important;
        }}
        .stButton > button[kind="primary"],
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
            background-color: var(--z-accent) !important;
            border-color: var(--z-accent) !important;
        }}
        .stButton > button[kind="primary"] p,
        .stButton > button[kind="primary"] span,
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p,
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] span {{
            color: var(--z-accent-text) !important;
            -webkit-text-fill-color: var(--z-accent-text) !important;
        }}

        /* Alerts & NumberInput +/- steppers */
        [data-testid="stAlert"] {{
            background-color: var(--z-surface) !important;
            border: 1px solid var(--z-border) !important;
            color: var(--z-text) !important;
            border-radius: 8px !important;
        }}
        [data-testid="stAlert"] p,
        [data-testid="stAlert"] span {{
            color: var(--z-text) !important;
        }}
        [data-testid="stNumberInput"] button {{
            background-color: var(--z-surface-alt) !important;
            color: var(--z-text) !important;
            border-color: var(--z-border) !important;
        }}
        [data-testid="stNumberInput"] button svg {{
            fill: var(--z-text) !important;
        }}
        /* Slider labels */
        [data-testid="stSlider"] [data-testid="stTickBarMin"],
        [data-testid="stSlider"] [data-testid="stTickBarMax"],
        [data-testid="stSlider"] [data-testid="stThumbValue"] {{
            color: var(--z-text-secondary) !important;
        }}

        /* Expanders & Tabs */
        [data-testid="stExpander"] {{
            background-color: var(--z-surface) !important;
            border: 1px solid var(--z-border) !important;
            border-radius: 9px !important;
            margin-bottom: 0.55rem !important;
        }}
        [data-testid="stExpander"] summary,
        [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary svg {{
            color: var(--z-text) !important;
            fill: var(--z-text) !important;
        }}
        button[data-baseweb="tab"] p {{
            color: var(--z-text-secondary) !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] p {{
            color: var(--z-accent) !important;
            font-weight: 600 !important;
        }}

        /* st.metric contrast */
        [data-testid="stMetricLabel"] p {{
            color: var(--z-text-muted) !important;
            font-weight: 600 !important;
            font-size: 0.74rem !important;
        }}
        [data-testid="stMetricValue"] {{
            color: var(--z-text) !important;
            font-weight: 700 !important;
        }}

        /* Code blocks & DataFrames */
        code {{
            background-color: var(--z-surface-alt) !important;
            color: var(--z-accent) !important;
            padding: 0.1rem 0.35rem;
            border-radius: 4px;
        }}
        [data-testid="stCodeBlock"],
        [data-testid="stCodeBlock"] pre {{
            background-color: var(--z-surface-alt) !important;
            color: var(--z-text) !important;
            border: 1px solid var(--z-border) !important;
            border-radius: 8px !important;
        }}
        [data-testid="stDataFrame"], [data-testid="stTable"] {{
            max-width: 100% !important;
            overflow-x: auto !important;
            border: 1px solid var(--z-border) !important;
            border-radius: 8px !important;
        }}

        /* Redesigned Two-Column Bento Header Strip */
        .bento-header {{
            display: grid;
            grid-template-columns: 1.75fr 1fr;
            gap: 0.85rem;
            margin-bottom: 0.85rem;
        }}
        .bento-hero {{
            background-color: var(--z-surface);
            border: 1px solid var(--z-border);
            border-left: 4px solid var(--z-accent);
            border-radius: 10px;
            padding: 1rem 1.25rem;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
        }}
        .bento-verdict {{
            background-color: var(--z-surface);
            border: 1px solid var(--z-border);
            border-top: 3px solid var(--z-warn);
            border-radius: 10px;
            padding: 0.9rem 1.1rem;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
        }}
        .verdict-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.8rem;
            color: var(--z-text-secondary);
            padding: 0.2rem 0;
            border-bottom: 1px dashed var(--z-border-subtle);
        }}
        .verdict-row:last-child {{ border-bottom: none; }}
        .verdict-row strong {{ color: var(--z-text); font-variant-numeric: tabular-nums; }}
        .app-brand {{
            font-size: 0.7rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
            color: var(--z-accent);
            margin-bottom: 0.2rem;
        }}
        .app-title {{
            font-size: clamp(1.12rem, 1.8vw, 1.45rem);
            font-weight: 800;
            color: var(--z-text) !important;
            margin: 0;
            letter-spacing: -0.02em;
            line-height: 1.22;
        }}
        .app-desc {{
            font-size: 0.84rem;
            color: var(--z-text-secondary) !important;
            margin: 0.25rem 0 0.6rem 0;
        }}
        .app-meta-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.4rem;
        }}
        .meta-tag {{
            font-size: 0.73rem;
            color: var(--z-text-secondary);
            background-color: var(--z-surface-alt);
            border: 1px solid var(--z-border-subtle);
            border-radius: 5px;
            padding: 0.18rem 0.5rem;
        }}
        .meta-tag strong {{ color: var(--z-text); }}

        /* Breadcrumb & Filter Chips */
        .breadcrumb-bar {{
            font-size: 0.76rem;
            color: var(--z-text-muted);
            margin: 0.35rem 0 0.2rem 0;
        }}
        .breadcrumb-bar strong {{ color: var(--z-text); }}
        .page-sub {{
            font-size: 0.83rem;
            color: var(--z-text-muted);
            margin-bottom: 0.55rem;
        }}
        .filter-pill-bar {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.35rem;
            margin-bottom: 0.75rem;
        }}
        .filter-pill {{
            font-size: 0.73rem;
            background-color: var(--z-surface);
            border: 1px solid var(--z-border);
            color: var(--z-text-secondary);
            border-radius: 5px;
            padding: 0.16rem 0.48rem;
        }}
        .filter-pill strong {{ color: var(--z-text); }}

        /* Left-Accent KPI Bento Cards */
        .metric-card {{
            background-color: var(--z-surface);
            border: 1px solid var(--z-border);
            border-left: 3px solid var(--z-accent);
            border-radius: 9px;
            padding: 0.8rem 0.95rem;
            margin-bottom: 0.55rem;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
            transition: border-color 0.15s ease, transform 0.15s ease;
        }}
        .metric-card:hover {{
            border-color: var(--z-accent);
            transform: translateY(-1px);
        }}
        .metric-card.pos {{ border-left-color: var(--z-pos); }}
        .metric-card.neg {{ border-left-color: var(--z-neg); }}
        .metric-card.warn {{ border-left-color: var(--z-warn); }}
        .metric-card.night {{ border-left-color: var(--z-night); }}
        .metric-card.day {{ border-left-color: var(--z-day); }}
        .metric-card.accent {{ border-left-color: var(--z-accent); }}
        .metric-label {{
            font-size: 0.7rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--z-text-muted);
            margin-bottom: 0.25rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .metric-value {{
            font-size: clamp(1.12rem, 1.65vw, 1.38rem);
            font-weight: 800;
            font-variant-numeric: tabular-nums;
            color: var(--z-text);
            line-height: 1.2;
        }}
        .metric-sub {{
            margin-top: 0.28rem;
            font-size: 0.74rem;
            color: var(--z-text-muted);
        }}
        .txt-pos {{ color: var(--z-pos); font-weight: 600; }}
        .txt-neg {{ color: var(--z-neg); font-weight: 600; }}
        .txt-accent {{ color: var(--z-accent); font-weight: 600; }}

        /* Section Headings & Callout Panels */
        .section-heading {{
            font-size: 0.96rem;
            font-weight: 700;
            color: var(--z-text);
            margin: 0.85rem 0 0.45rem 0;
            padding-bottom: 0.28rem;
            border-bottom: 1px solid var(--z-border);
            letter-spacing: -0.01em;
        }}
        .note-panel {{
            background-color: var(--z-surface);
            border: 1px solid var(--z-border);
            border-left: 3px solid var(--z-accent);
            border-radius: 8px;
            padding: 0.8rem 1rem;
            margin-bottom: 0.65rem;
            font-size: 0.84rem;
            color: var(--z-text-secondary);
            line-height: 1.5;
        }}
        .note-panel.neg {{ border-left-color: var(--z-neg); }}
        .note-panel.pos {{ border-left-color: var(--z-pos); }}
        .note-panel.warn {{ border-left-color: var(--z-warn); }}
        .note-panel strong {{ color: var(--z-text); }}

        .hypo-banner {{
            background-color: var(--z-warn-bg);
            border: 1px solid var(--z-warn);
            color: var(--z-text);
            border-radius: 8px;
            padding: 0.6rem 0.9rem;
            font-size: 0.82rem;
            font-weight: 600;
            margin-bottom: 0.75rem;
        }}

        .badge {{
            display: inline-block;
            font-size: 0.7rem;
            font-weight: 700;
            padding: 0.16rem 0.5rem;
            border-radius: 4px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        .badge-continue {{ background: var(--z-pos-bg); color: var(--z-pos); }}
        .badge-modify {{ background: var(--z-warn-bg); color: var(--z-warn); }}
        .badge-stop {{ background: var(--z-neg-bg); color: var(--z-neg); }}

        /* Tablet / Laptop (<= 1024px) */
        @media (max-width: 1024px) {{
            .bento-header {{ grid-template-columns: 1fr; }}
            [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.55rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
            [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
                flex: 1 1 calc(50% - 0.55rem) !important;
                min-width: calc(50% - 0.55rem) !important;
            }}
        }}

        /* Phone (<= 640px) */
        @media (max-width: 640px) {{
            [data-testid="stAppViewBlockContainer"],
            .main .block-container,
            .block-container {{
                padding-top: 3.85rem !important;
                padding-left: 0.65rem !important;
                padding-right: 0.65rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
            [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
                flex: 1 1 100% !important;
                min-width: 100% !important;
            }}
            .stButton > button,
            .stDownloadButton > button,
            [data-baseweb="select"] > div,
            [data-testid="stRadio"] label {{
                min-height: 44px !important;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    return t


def style_chart(fig: go.Figure, t: dict[str, str], height: int = 350) -> go.Figure:
    """Apply consistent high-contrast Plotly styling for both Light and Dark modes."""
    fig.update_layout(
        template=t["plotly_template"],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=t["plot_bg"],
        font=dict(family="Inter, sans-serif", color=t["text"], size=12),
        title=dict(font=dict(color=t["text"], size=14)),
        height=height,
        margin=dict(l=16, r=16, t=46, b=26),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(0,0,0,0)",
            font=dict(color=t["text_secondary"], size=11),
        ),
        hoverlabel=dict(bgcolor=t["popover_bg"], font_color=t["text"], bordercolor=t["border"]),
        hovermode="x unified",
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=t["border"],
        tickfont=dict(color=t["text_secondary"], size=11),
        title_font=dict(color=t["text_secondary"], size=12),
    )
    fig.update_yaxes(
        gridcolor=t["grid_color"],
        zerolinecolor=t["border"],
        tickfont=dict(color=t["text_secondary"], size=11),
        title_font=dict(color=t["text_secondary"], size=12),
    )
    return fig
