"""Presentation-only wrapping layouts for KPI cards and chart panels."""
import json
from pathlib import Path

import streamlit as st

from pv_batteries.i18n import tr


def apply_responsive_styles():
    st.html("""<style>
    .stAlert:not(.st-key-narrative_home *, .st-key-narrative_method *) p {
        max-inline-size: 70ch;
    }
    /* Use each section's full width, but avoid stretched word spacing in narrow cards. */
    :is(.st-key-narrative_method, .st-key-home_intro, .st-key-home_credits, .st-key-narrative_home .stExpander) :is(.stMarkdown, .stAlert) {
        container: narrative-prose / inline-size;
    }
    @container narrative-prose (min-width: 28rem) {
        [data-testid="stMarkdownContainer"] > p { text-align: justify; }
    }
    .stMarkdown :is(p, li), [data-testid="stCaptionContainer"] p, .stAlert p { text-wrap: pretty; }
    [data-scenario-status]:not(:empty) { display: block; margin-top: .5rem; color: #505B6B; }
    [data-testid="stWidgetLabel"] p, .stSlider label p,
    .stButtonGroup label p, .stExpander summary p, .stMain :is(h1,h2,h3,h4) { text-wrap: balance; }
    [data-testid="stCaptionContainer"] { opacity: 1; color: #505B6B; }
    [data-testid="stCaptionContainer"] p { color: inherit; }
    [data-testid="stDialog"] [aria-label="Close"] {
        width: 44px; height: 44px; min-width: 44px; display: grid; place-items: center;
    }
    .stSidebar [data-testid="stLogoSpacer"]::before {
        content: "SEneCa"; font-size: 1.75rem; font-weight: 750; letter-spacing: -.045em;
        color: #162336; line-height: 1.15;
    }
    .stSidebar [data-testid="stSidebarNavLink"] {
        min-height: 2.7rem; padding: .4rem .65rem;
    }
    .stSidebar [data-testid="stSidebarNavLink"] > span:last-child {
        font-size: .97rem; line-height: 1.2; white-space: normal;
    }
    .stSidebar [data-testid="stSidebarNavItems"] > li a > span:last-child { font-weight: 620; }
    .stSidebar [data-testid="stSidebarNavLink"][aria-current="page"] { background: #E3EAFB; }
    .stSidebar [data-testid="stSidebarNavLink"][aria-current="page"] span { color: #133FAF; }
    .stSidebar [data-testid="stNavSectionHeader"] span { color: #485970; font-size: .94rem; }
    /* st.bottom is main-only. Anchor the button to the sidebar and reserve
       its own space outside the scroll area, only when contact is enabled. */
    .stSidebar [data-testid="stSidebarContent"]:has(.st-key-open_contact) {
        --contact-space: calc(4.25rem + env(safe-area-inset-bottom, 0px));
        position: static;
        height: calc(100% - var(--contact-space));
    }
    .stSidebar [data-testid="stSidebarUserContent"]:has(.st-key-open_contact) {
        padding-bottom: 1.5rem;
    }
    /* Match keyboard navigation to the visual order where supported. */
    .stSidebar .stVerticalBlock:has(> .st-key-open_contact) {
        reading-flow: source-order;
    }
    .stSidebar .st-key-open_contact {
        reading-order: 1;
        position: absolute;
        inset-inline: 1.25rem;
        bottom: 0;
        width: auto;
        height: var(--contact-space);
        padding-bottom: env(safe-area-inset-bottom, 0px);
        display: grid;
        align-items: center;
        border-top: 1px solid #D9DEE8;
    }
    .stSidebar .st-key-open_contact button {
        min-height: 2.75rem;
    }
    /* Share title and body rows, including wrapped titles. */
    [class*="st-key-info_"] {
        container: info / inline-size;
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        align-items: stretch;
    }
    [class*="st-key-info_trio_"] { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    [class*="st-key-info_"] > [data-testid="stLayoutWrapper"] {
        display: contents;
    }
    [class*="st-key-info_"] > [data-testid="stLayoutWrapper"] > .stVerticalBlock {
        display: grid;
        grid-row: span var(--info-rows, 2);
        grid-template-columns: minmax(0, 1fr);
        grid-template-rows: var(--info-tracks, auto 1fr);
        grid-template-rows: subgrid;
        align-items: stretch;
    }
    [class*="st-key-info_"] h2 {
        font-size: 1.45rem; padding-block: .35rem .45rem; overflow-wrap: anywhere;
    }
    .stExpander [class*="st-key-info_"] { column-gap: 0; }
    @container info (width >= 48rem) {
        .stExpander [class*="st-key-info_"] > [data-testid="stLayoutWrapper"] > .stVerticalBlock {
            padding-inline: clamp(1rem, 2cqi, 1.75rem);
        }
        .stExpander [class*="st-key-info_"] > [data-testid="stLayoutWrapper"]:not(:first-child) > .stVerticalBlock {
            border-inline-start: 1px solid #D9DEE8;
        }
    }
    @container info (width < 48rem) {
        [class*="st-key-info_"] > [data-testid="stLayoutWrapper"] > .stVerticalBlock {
            grid-column: 1 / -1;
        }
        .stExpander [class*="st-key-info_"] > [data-testid="stLayoutWrapper"]:not(:first-child) > .stVerticalBlock {
            margin-block-start: .75rem;
        }
    }
    [class*="st-key-responsive_charts_"] > [data-testid="stLayoutWrapper"] {
        flex: 1 1 420px; min-width: min(420px, 100%); width: auto;
    }
    [class*="st-key-responsive_metrics_"] > [data-testid="stLayoutWrapper"] {
        flex: 1 1 250px; min-width: min(250px, 100%); width: auto;
    }
    [data-testid="stMetricLabel"] p, [data-testid="stMetricDelta"] > div {
        white-space: normal; overflow: visible; text-overflow: clip;
        overflow-wrap: anywhere;
    }
    [data-testid="stMetricValue"] {
        font-size: clamp(1.5rem, 2.3vw, 2rem);
        white-space: normal; overflow-wrap: anywhere; text-overflow: clip;
    }
    /* The grid's CSV omits the scenario parameters and can contain only
       a preview. Keep search and fullscreen available. */
    .stDataFrame button[aria-label="Download as CSV"] { display: none; }
    @media (max-width: 900px) {
        .stMainBlockContainer { padding-left: 1.25rem; padding-right: 1.25rem; }
    }
    </style>""")
    # Streamlit 1.64 exposes neither a deferred-download status message nor
    # the aria-labelledby references generated by its range widgets.
    messages = {"xlsx": tr("Preparazione del file Excel…"), "zip": tr("Preparazione del file ZIP…")}
    script = Path(__file__).with_name("widget_accessibility.html").read_text(encoding="utf-8")
    st.html(script.replace("/*messages*/", json.dumps(messages).replace("<", r"\u003c")),
            unsafe_allow_javascript=True)


def info_cards(count, *, key, nested=False):
    """Use the expander's outer border for nested groups, with dividers between columns."""
    layout = "pair" if count == 2 else "trio"
    with st.container(horizontal=True, key=f"info_{layout}_{key}"):
        return [st.container(border=not nested) for _ in range(count)]


def explanation_columns(key, *headings):
    """Line up translated headings and keep each column's body together."""
    columns = info_cards(len(headings), key=key, nested=True)
    for column, (title, icon) in zip(columns, headings):
        column.subheader(title, icon=f":material/{icon}:", anchor=False)
    return [column.container() for column in columns]


def card_heading(text):
    """Keep the existing translated heading and use the page's section level."""
    st.header(text.removeprefix("#### "), anchor=False)


def wrapping_columns(count, *, key, metrics=False):
    """Native containers wrap based on available panel width, including zoom."""
    kind = "metrics" if metrics else "charts"
    with st.container(horizontal=True, key=f"responsive_{kind}_{key}"):
        return [st.container(width="stretch") for _ in range(count)]
