"""Home dell'app Streamlit del modello SURE.

I contenuti sintetizzano il Capitolo 1 della documentazione tecnica
(`SEneCa_documentation.pdf`): contesto del progetto, perimetro analitico del
modello e motivazione dell'applicazione web.
"""
from __future__ import annotations

from base64 import b64encode
from html import escape
import json
import os
from pathlib import Path

import streamlit as st
from pv_batteries.i18n import language, tr
from pv_batteries.responsive import explanation_columns

ROOT = Path(__file__).resolve().parent.parent
DOCS_SITE = ROOT / "documentation" / "_site"
LEGACY_PDF = ROOT / "SEneCa_documentation.pdf"
SURE_URL = "https://sweet-sure.ch/"
REPOSITORY_URL = "https://github.com/supsi-dacd-isaac/SEneCa"
SUPSI_URL = (
    "https://www.isaac.supsi.ch/sistemi-energetici"
    if language() == "it"
    else "https://www.isaac.supsi.ch/en/energy-systems"
)
SUPSI_PRIVACY_LINK = (
    "[Informativa privacy SUPSI ↗](https://www.supsi.ch/informativa-privacy)"
    if language() == "it"
    else "[SUPSI Privacy Policy ↗](https://www.supsi.ch/en/privacy-policy)"
)

CAN_ANSWER = [
    "Come possono evolvere nel lungo periodo la diffusione di **fotovoltaico, "
    "pompe di calore, risanamenti, batterie e veicoli elettrici** sotto "
    "differenti condizioni regolatorie.",
    "Quali effetti producono diverse combinazioni di **incentivi, tasse, "
    "supplementi sulla rete e regolamentazioni**.",
    "Come l'**elettrificazione di riscaldamento e trasporti** modifica la "
    "domanda elettrica cantonale e la sua ripartizione tra settori.",
    "Come **autoconsumo e produzione decentralizzata** incidono sulla domanda "
    "servita dalla rete, sui costi di distribuzione e sul prezzo dell'elettricità.",
    "Come evolvono **produzione cantonale, import/export e autosufficienza** "
    "sotto differenti scenari di domanda e offerta.",
    "Quali **interazioni** emergono tra strumenti di policy e meccanismi di "
    "finanziamento: incentivi PV e supplementi, tassa CO₂ e Programma Edifici.",
    "Quale effetto ha un **policy mix** su consumi, emissioni, costi per gli "
    "utenti, **equità distributiva** e differenze tra distretti.",
]

CANNOT_ANSWER = [
    "Prevedere con precisione l'**anno o il numero esatto** di future "
    "installazioni tecnologiche.",
    "Individuare automaticamente la combinazione **«ottimale»** di tecnologie o "
    "politiche minimizzando una funzione obiettivo.",
    "Rappresentare le **decisioni individuali** di singole famiglie, imprese o "
    "proprietari di edifici.",
    "Dimensionare impianti o svolgere valutazioni tecnico-economiche riferite a "
    "un **singolo edificio**.",
    "Verificare la **fattibilità elettrica locale**: power flow, congestioni, "
    "tensioni, capacità di linee e trasformatori.",
    "Simulare il funzionamento **operativo del mercato elettrico** o l'unit "
    "commitment degli impianti.",
    "Rappresentare in modo endogeno **cambiamenti macroeconomici** o "
    "trasformazioni strutturali dell'industria.",
]

WEBAPP_ADVANTAGES = [
    (
        "school",
        "Meno competenze tecniche",
        "Eseguire il modello non richiede più di conoscerne la struttura interna "
        "né di disporre dell'ambiente Vensim.",
    ),
    (
        "replay",
        "Scenari riproducibili",
        "La definizione di uno scenario si riduce a un insieme di leve "
        "selezionate, semplice da ricostruire e condividere.",
    ),
    (
        "forum",
        "Risultati discutibili",
        "Indicatori e visualizzazioni standardizzate facilitano il confronto tra "
        "utenti con competenze differenti.",
    ),
]


@st.cache_data(show_spinner=False)
def _documentation_bytes(path: str, modified_ns: int) -> bytes:
    return Path(path).read_bytes()


CONTENT = ROOT / "content"


def _logo_link(filename: str, label: str, url: str) -> str:
    image = b64encode((CONTENT / filename).read_bytes()).decode("ascii")
    return (
        f'<a href="{escape(url)}" target="_blank" rel="noopener">'
        f'<img src="data:image/png;base64,{image}" alt="{escape(label)}"></a>'
    )


def _explanation(key, heading, icon):
    """Align each heading with its paragraph and any associated resource link."""
    with st.container(horizontal=True, key=f"home_row_{key}"):
        st.subheader(heading, icon=f":material/{icon}:", anchor=False)
        return st.container(gap=None)


def _topic(page, icon, title, description):
    """Keep the title and its description in a single keyboard-accessible link."""
    st.page_link(
        page, label=f"**{title}** {description}", icon=f":material/{icon}:", width="stretch",
    )


def _scenario_charts(data):
    """Two small extracts keep the landing page independent of the full scenario stores."""
    template = (CONTENT / "home-chart.html").read_text(encoding="utf-8")
    labels = {
        "high": tr("Incentivi più alti"),
        "base": tr("Scenario base"),
        "low": tr("Incentivi più bassi"),
    }
    payload = {
        "lang": language(), "start": data["start_year"], "labels": labels,
        "year": tr("Anno simulato"),
        "pause": tr("Metti in pausa l’alternanza"),
        "play": tr("Riprendi l’alternanza"),
        "charts": [
            {
                "title": tr("Produzione fotovoltaica"), "unit": tr("GWh all’anno"),
                "show": tr("Mostra la produzione fotovoltaica"),
                "series": data["pv"]["series"], "domain": [200, 1400],
                "ticks": [400, 800, 1200], "decimals": 0,
            },
            {
                "title": tr("Consumi per il riscaldamento"), "unit": tr("kWh/m² all’anno"),
                "show": tr("Mostra i consumi per il riscaldamento"),
                "series": data["heat"]["series"], "domain": [45, 70],
                "ticks": [50, 60, 70], "decimals": 1,
            },
        ],
    }
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    st.html(template.replace("/*series*/", encoded), unsafe_allow_javascript=True)
    st.html(
        '<div class="seneca-legend">'
        + "".join(f'<span class="seneca-{key}">{escape(text)}</span>' for key, text in labels.items())
        + "</div>"
    )


st.set_page_config(page_title=f"{tr('Home')} · SEneCa")
st.html(CONTENT / "home.css")
# Original project logo from the header of https://sweet-sure.ch/
st.html(
    '<div class="seneca-masthead">'
    + _logo_link("supsi.png", "SUPSI", SUPSI_URL)
    + _logo_link("sweet-sure.png", "SWEET SURE", SURE_URL)
    + '</div>'
)
data = json.loads((CONTENT / "home-scenarios.json").read_text(encoding="utf-8"))
release = os.getenv("SENECA_DATA_RELEASE") or json.loads((ROOT / "data-release.json").read_text())["tag"]

with st.container(horizontal=True, key="home_hero", vertical_alignment="top"):
    with st.container(key="home_lead"):
        st.title(tr("Scenari energetici per il Ticino al 2050"), anchor=False)
        st.markdown(tr("**Esplora la transizione energetica con SEneCa, il simulatore sviluppato dalla SUPSI.**"))
        st.caption(tr("Confronta gli effetti delle politiche pubbliche sulla produzione e sui consumi di energia, sulle emissioni e sui costi per le famiglie."))
        with st.container(horizontal=True, key="home_actions", vertical_alignment="center"):
            with st.container(width="content"):
                st.html(
                    '<a class="seneca-primary" href="#ambiti" target="_self">'
                    + escape(tr("Esplora le simulazioni"))
                    + '<span aria-hidden="true">↓</span></a>'
                )
            st.page_link("pages/0_Approccio_System_Dynamics.py", label=tr("Scopri la metodologia"))
    if release == data["release"]:
        with st.container(key="home_chart"):
            _scenario_charts(data)

with st.container(key="home_topics"):
    st.header(tr("Scegli un ambito"), anchor="ambiti")
    with st.container(horizontal=True, key="home_routes"):
        _topic(
            "pages/1_PV_e_Batterie.py", "light_mode", tr("PV e batterie"),
            tr("Produzione solare, accumulo e autoconsumo."),
        )
        _topic(
            "pages/2_Riscaldamento_e_Risanamento.py", "house", tr("Riscaldamento e risanamento"),
            tr("Effetti dei risanamenti sui consumi e sulle emissioni."),
        )
        _topic(
            "pages/3_Veicoli.py", "directions_car", tr("Veicoli"),
            tr("Quota di auto elettriche ed emissioni di CO₂."),
        )
        _topic(
            "pages/4_Elettricità.py", "bolt", tr("Elettricità"),
            tr("Produzione locale e importazioni ora per ora."),
        )

intro = st.container(horizontal=True, key="home_intro")
intro.markdown(
    tr("""
**SEneCa** (Sistema Energetico Cantonale) è il simulatore con cui si esplora
la transizione energetica ticinese. Mostra come le politiche e i fattori
esterni di oggi possono plasmarne l'evoluzione fino al 2050: diffusione del
fotovoltaico, risanamento degli edifici, mobilità elettrica, domanda di
elettricità, costi per gli utenti ed equità tra distretti.
""")
)
intro.markdown(
    tr("""
Sviluppato da [**SUPSI**]({supsi_url}) nell'ambito del progetto [**SURE**]({sure_url}) **— Sustainable and
Resilient Energy for Switzerland**, il modello è uno strumento di analisi di
scenari. Questa webapp lo rende consultabile: si provano nuove politiche o
cambiamenti dei fattori esterni e si osserva come il sistema cantonale
potrebbe evolvere, compresi gli effetti che si propagano da un settore
all'altro.
""", supsi_url=SUPSI_URL, sure_url=SURE_URL)
)

with st.expander(tr("Contesto del progetto SURE"), expanded=False):
    st.markdown(
        tr("""
La transizione energetica svizzera non dipende soltanto dall'introduzione di
tecnologie a basse emissioni: richiede che il sistema resti sicuro,
economicamente sostenibile e socialmente accettabile lungo l'intero percorso.
È la domanda a cui risponde il progetto [**SURE**]({sure_url}) **— Sustainable and Resilient
Energy for Switzerland**, di cui il caso ticinese è la declinazione cantonale.
""", sure_url=SURE_URL)
    )

    with _explanation("ch", tr("SURE, livello nazionale"), "map"):
        st.markdown(
            tr("""
Consorzio del programma federale **SWEET** (Call 1-2020), dieci partner di
ricerca guidati dal **Paul Scherrer Institute**. Valuta in modo integrato
sostenibilità e resilienza della transizione lungo più dimensioni: impatti
ambientali, uso delle risorse, salute pubblica, costi e benefici economici,
sicurezza dell'approvvigionamento e benessere sociale.

Non si limita a identificare le configurazioni future possibili, ma indaga
**attraverso quali dinamiche** vi si arriva, quali compromessi emergono tra
obiettivi ambientali, economici e sociali, quanto i percorsi siano vulnerabili
agli shock e quali strategie reggano in una pluralità di futuri plausibili.
""")
        )
    with _explanation("ti", tr("Il caso Ticino, WP13"), "location_on"):
        st.markdown(
            tr("""
Nella struttura federale svizzera gli obiettivi climatici sono definiti a
Berna, ma sono i **Cantoni** ad avere le competenze attuative: devono tradurli
in percorsi di decarbonizzazione compatibili con risorse, infrastrutture e
accettazione politica e sociale del territorio.

Il WP13, condotto da **SUPSI**, costruisce lo strumento che collega i due
livelli. Il modello nasce da un percorso **partecipativo** con gli stakeholder
cantonali (amministrazione, aziende elettriche, associazioni, politica) che
ne hanno definito il problema, le variabili rilevanti e gli indicatori. Non è
quindi una semplice regionalizzazione di dati nazionali.
""")
        )

with st.expander(
    tr("Il modello SEneCa - Sistema Energetico Cantonale"), expanded=False,
):
    st.markdown(
        tr("""
**Il modello simula, non prevede e non ottimizza.** Permette di formulare
esperimenti *what-if*: si modificano politiche, regolamentazioni e ipotesi di
contesto e si osservano le conseguenze dinamiche che ne derivano, inclusi
effetti indiretti e inattesi tra settori. Il suo valore non sta nell'indicare
un unico percorso «corretto», ma nel fornire un ambiente trasparente in cui
confrontare alternative e capire quali relazioni causali generano le differenze
tra scenari.
"""),
    )

    st.markdown(
        tr("""Domande alle quali il modello può e non può contribuire:""")
    )

    col_can, col_cannot = explanation_columns(
        "home_scope",
        (tr("Può contribuire a rispondere a"), "check_circle"),
        (tr("Non è destinato a"), "block"),
    )
    with col_can:
        st.markdown(tr("\n".join(f"- {tr(item)}" for item in CAN_ANSWER)))
    with col_cannot:
        st.markdown(tr("\n".join(f"- {tr(item)}" for item in CANNOT_ANSWER)))

with st.expander(tr("Perché una web application"), expanded=False):
    st.markdown(
        tr("""
Il modello SEneCa è sviluppato in **Vensim**: usarlo direttamente richiede
di conoscerne la struttura interna e di disporre del relativo ambiente
software. Questa applicazione è lo **strato di accesso e comunicazione** che
apre le capacità di analisi del modello anche a utenti non specializzati:
limita la modifica agli input rilevanti, automatizza l'esecuzione delle
simulazioni e presenta i risultati in forma interpretabile. Non sostituisce il
modello, lo rende utilizzabile.
""")
    )

    for index, (icon, title, body) in enumerate(WEBAPP_ADVANTAGES):
        with _explanation(index, tr(title), icon):
            st.markdown(tr(body))

with st.expander(tr("Vuoi saperne di più?"), expanded=False):
    with _explanation("link", tr("Il progetto SWEET SURE"), "link"):
        st.markdown(
            tr("Consorzio, partner di ricerca, pubblicazioni e risultati a livello "
            "nazionale sul sito ufficiale del progetto.")
        )
        st.link_button(
            tr("Vai a sweet-sure.ch"), SURE_URL,
            type="tertiary", icon=":material/north_east:", icon_position="right",
        )
    with _explanation("doc", tr("Documentazione tecnica"), "menu_book"):
        st.markdown(
            tr("Struttura del modello, formulazioni matematiche, dati di input, "
            "calibrazione, architettura della web app e limitazioni.")
        )
        lang = language()
        localized = DOCS_SITE / lang
        if (DOCS_SITE / "index.html").is_file() and (localized / "index.html").is_file():
            st.link_button(
                tr("Consulta la documentazione online"), f"/docs/{lang}/",
                type="tertiary", icon=":material/north_east:", icon_position="right",
            )
            pdf = localized / f"SEneCa_documentation_{lang.upper()}.pdf"
        else:
            pdf = LEGACY_PDF
        if pdf.is_file():
            st.download_button(
                tr("Scarica la documentazione (PDF)"),
                data=_documentation_bytes(str(pdf), pdf.stat().st_mtime_ns),
                on_click="ignore",
                file_name=pdf.name,
                mime="application/pdf",
                type="tertiary", icon=":material/download:", icon_position="right",
            )
        else:
            st.caption(tr("Documentazione non trovata."))
    with _explanation("code", tr("Codice sorgente"), "code"):
        st.markdown(tr("Consulta il codice di SEneCa, le istruzioni per eseguire il modello e le versioni pubblicate."))
        st.link_button(
            tr("Esplora il codice su GitHub"), REPOSITORY_URL,
            type="tertiary", icon=":material/north_east:", icon_position="right",
        )

with st.container(key="home_funding"):
    st.header(tr("Contesto e finanziamenti"), anchor=False)
    with st.container(horizontal=True, key="home_credits"):
        with st.container():
            st.markdown(tr("Il progetto SURE è coordinato dal Paul Scherrer Institut e finanziato dall’Ufficio federale dell’energia (UFE) attraverso il programma SWEET (contratto n. SI/502266-01)."))
            st.markdown(tr("Lo sviluppo di SEneCa ha beneficiato anche del sostegno della Fondazione Aldo e Cele Daccò attraverso il finanziamento dell’Area strategica transdisciplinare [LowCarbon](https://www.supsi.ch/tlcs) della SUPSI."))
        with st.container():
            st.markdown(f"[{tr('Dati delle simulazioni')} {release.removeprefix('data-')} ↗]({REPOSITORY_URL}/releases/tag/{release})")
            if release == data["release"]:
                st.markdown(tr("pubblicati il 15 novembre 2026"))
                st.markdown(tr("Calibrazione del modello dell’11 novembre 2026"))
            st.markdown(SUPSI_PRIVACY_LINK)
