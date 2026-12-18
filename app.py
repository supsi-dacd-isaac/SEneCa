"""Entrypoint Streamlit del modello SURE.

Router: Introduzione, Simulazioni SEneCa, Analisi esplorativa (policy mix e
simulazione live).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st
from contact.ui import contact_button
from pv_batteries.i18n import initialize_language, language_selector, tr
from pv_batteries.responsive import apply_responsive_styles

st.set_page_config(
    page_title="SEneCa", layout="wide",
    page_icon=Path(__file__).parent / "content" / "supsi.ico",
)
initialize_language()

pages = {
    "": [
        st.Page("pages/home.py", title=tr("Home"), icon=":material/home:", default=True),
        st.Page(
            "pages/0_Approccio_System_Dynamics.py", url_path="Approccio_System_Dynamics",
            title=tr("Metodologia"), icon=":material/menu_book:",
        ),
    ],
    tr("Simulazioni SEneCa"): [
        st.Page("pages/1_PV_e_Batterie.py", url_path="PV_e_Batterie", title=tr("PV e batterie"), icon=":material/light_mode:"),
        st.Page(
            "pages/2_Riscaldamento_e_Risanamento.py", url_path="Riscaldamento_e_Risanamento",
            title=tr("Riscaldamento e risanamento"), icon=":material/house:",
        ),
        st.Page("pages/3_Veicoli.py", url_path="Veicoli", title=tr("Veicoli"), icon=":material/directions_car:"),
        st.Page("pages/4_Elettricità.py", url_path="Elettricità", title=tr("Elettricità"), icon=":material/bolt:"),
    ],
    tr("Analisi esplorativa"): [
        st.Page(
            "pages/5_Analisi_Esplorativa.py", url_path="Analisi_Esplorativa",
            title=tr("Policy mix e incertezza"), icon=":material/layers:",
        ),
        st.Page(
            "pages/9_Esplora_SURE_PySD.py", url_path="Esplora_SURE_PySD",
            title=tr("Simulazione in tempo reale"), icon=":material/vital_signs:",
        ),
    ],
}

pg = st.navigation(pages, position="sidebar")
# Register navigation before shared widgets, including on the first cold visit.
# Otherwise the initial widget identity can be based on the legacy page context.
language_selector()
apply_responsive_styles()
# Register the pinned footer before pages that may call st.stop() on missing data.
contact_button(pg.url_path)
if pg.url_path in ("", "Approccio_System_Dynamics"):
    st.html(Path(__file__).parent / "content" / "narrative.css")
    with st.container(key="narrative_method" if pg.url_path else "narrative_home"):
        pg.run()
else:
    pg.run()
