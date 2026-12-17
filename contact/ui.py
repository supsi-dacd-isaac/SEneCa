"""Shared contact dialog. Simulation controls stay on the underlying page."""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import secrets

import streamlit as st

from contact.service import ACTION, Delivery, Report, Settings, valid_email
from pv_batteries.i18n import language, tr

_CAPTCHA_JS = Path(__file__).with_name("captcha.js").read_text(encoding="utf-8")


@st.cache_resource(show_spinner=False)
def _component():
    # Register only in an active Streamlit runtime, including isolated AppTest runs.
    return st.components.v2.component(
        "seneca_contact_proof",
        html='<input type="text" name="website" autocomplete="off" hidden tabindex="-1">',
        js=_CAPTCHA_JS,
    )


_INPUTS = {
    "PV_e_Batterie": ("pv_input_", "pv_compare_base"),
    "Riscaldamento_e_Risanamento": ("heat_input_", "heat_compare_base"),
    "Veicoli": ("vehicles_input_", "vehicles_compare_base"),
    "Elettricità": ("electricity_input_", "electricity_compare_base", "elec_section"),
    "Analisi_Esplorativa": ("expl_pol_", "expl_w_", "expl_weight_mode", "expl_subpage"),
}


def technical_details(page, state):
    """Only include the active page's scenario controls. Never dump session state."""
    info = [
        f"SEneCa {os.getenv('SENECA_VERSION', 'dev')} · {os.getenv('SENECA_DATA_RELEASE', 'dev')}",
        f"SURE {os.getenv('SURE_VARIANT', 'v8')} · {page or 'Home'} · {language()}",
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
    ]
    if page == "Esplora_SURE_PySD":
        from pysd_explore_config import ALL_INPUTS

        info.append(tr("Parametri selezionati"))
        for item in ALL_INPUTS:
            key = f"exp_{item.name}"
            if key in state:
                info.append(f"{item.name} = {state[key]}")
        if "exp_ui" in state:
            info.append(tr("Ultima simulazione eseguita"))
            for item in ALL_INPUTS:
                if item.name in state["exp_ui"]:
                    info.append(f"{item.name} = {state['exp_ui'][item.name]}")
    elif page in _INPUTS:
        for key in sorted(k for k in state if k.startswith(_INPUTS[page])):
            info.append(f"{key} = {state[key]}")
    return "\n".join(info)


@st.cache_resource
def _delivery():
    return Delivery()


def _clear():
    for key in list(st.session_state):
        if key.startswith("contact_"):
            del st.session_state[key]


def _form(page):
    kinds = {
        "info": tr("Richiesta di informazioni"),
        "bug": tr("Segnalazione di un bug"),
        "suggestion": tr("Suggerimento di miglioramento"),
        "other": tr("Altro"),
    }
    kind = st.selectbox(tr("Tipo di richiesta"), list(kinds), format_func=kinds.get, key="contact_kind")
    bug = kind == "bug"
    with st.form("contact_form", enter_to_submit=False, border=False):
        left, right = st.columns(2)
        name = left.text_input(tr("Nome e cognome (facoltativo)"), max_chars=100, key="contact_name")
        email = right.text_input(tr("Email per la risposta"), max_chars=254, key="contact_email")
        subject = st.text_input(tr("Oggetto"), max_chars=140, key="contact_subject")
        message = st.text_area(tr("Cosa è successo?") if bug else tr("Messaggio"),
                               max_chars=4000, height=110, key="contact_message")
        steps = expected = details = ""
        if bug:
            steps = st.text_area(tr("Come si riproduce il problema? (facoltativo)"),
                                 height=80, max_chars=1500, key="contact_steps")
            expected = st.text_input(tr("Risultato atteso (facoltativo)"), max_chars=1000,
                                     key="contact_expected")
            details = technical_details(page, st.session_state)
            with st.expander(tr("Dettagli tecnici inclusi nella segnalazione")):
                st.code(details, language=None, wrap_lines=True)
        st.caption(tr("Il team SEneCa riceverà i dati via email. Evita informazioni sensibili. "
                      "All’invio, Google reCAPTCHA usa un cookie per la verifica antispam."))
        if st.form_submit_button(tr("Invia messaggio"), type="primary", key="contact_send",
                                 icon=":material/send:", width="stretch"):
            return Report(kind, email.strip(), name.strip(), subject.strip(), message.strip(),
                          steps.strip(), expected.strip(), details)
    return None


def _dialog(settings, page):
    # Capture a fresh request only after submit. A re-render or late token must
    # not send the next draft, nor should an SMTP error erase a user's input.
    panel = st.empty()
    with panel.container():
        submitted = _form(page)
    if submitted:
        st.session_state.pop("contact_pending", None)
        if not valid_email(submitted.email):
            st.error(tr("Inserisci un indirizzo email valido."))
        elif not submitted.valid():
            st.error(tr("Controlla i campi e compila oggetto e messaggio."))
        else:
            st.session_state.contact_pending = (secrets.token_hex(16), submitted)

    attempt, report = st.session_state.get("contact_pending", (None, None))
    proof = _component()(
        key="contact_antispam",
        data={"siteKey": settings.site_key, "action": ACTION, "request": attempt},
        on_proof_change=lambda: None,
    ).get("proof")
    if not attempt:
        return
    if not isinstance(proof, dict) or proof.get("request") != attempt:
        st.info(tr("Verifica antispam in corso…"))
        return

    del st.session_state.contact_pending
    with st.spinner(tr("Invio in corso…")):
        outcome = _delivery().deliver(settings, report, proof.get("token"), st.context.ip_address or "unknown")
    if outcome == "sent":
        panel.empty()
        st.success(tr("Messaggio inviato. Grazie per averci scritto!"))
    else:
        st.error({
            "captcha": tr("Verifica antispam non riuscita. Controlla la connessione e riprova."),
            "duplicate": tr("Questo messaggio è già stato inviato o è in fase di invio."),
            "limit": tr("Troppi tentativi. Riprova tra dieci minuti."),
            "mail": tr("Invio non riuscito. Riprova più tardi."),
            "invalid": tr("Controlla i campi e compila oggetto e messaggio."),
        }[outcome])


def contact_button(page):
    settings = Settings.load()
    if settings is None:
        return
    title = tr("Contatti e segnalazioni")
    if st.sidebar.button(title, icon=":material/mail:", type="tertiary",
                         width="stretch", key="open_contact"):
        _clear()
        st.session_state.contact_page = page
    if st.session_state.get("contact_page") == page:
        st.dialog(title, width="medium", on_dismiss=_clear)(_dialog)(settings, page)
    elif "contact_page" in st.session_state:
        _clear()
