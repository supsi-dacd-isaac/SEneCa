"""Pagina didattica - Approccio System Dynamics."""
from __future__ import annotations

import importlib
import sys
from html import escape
from pathlib import Path

import streamlit as st
from pv_batteries.i18n import tr

ROOT = Path(__file__).resolve().parent.parent
PVBAT = ROOT / "pv_batteries"
for p in (str(ROOT), str(PVBAT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import echarts_charts as _echarts_charts  # noqa: E402
import sd_explainer.loaders as _sd_loaders  # noqa: E402
import sd_explainer.paths as _sd_paths  # noqa: E402
import sd_explainer.render as _sd_render  # noqa: E402
# I moduli vanno ricaricati dalle dipendenze verso render, che li importa per nome.
importlib.reload(_echarts_charts)
importlib.reload(_sd_paths)
importlib.reload(_sd_loaders)
importlib.reload(_sd_render)
from sd_explainer.render import (  # noqa: E402
    render_sd_intro,
    render_participation,
    render_loop_badge_style,
    render_step_calibration,
    render_step_problem_definition,
    render_step_qualitative_model,
    render_step_quantitative_model,
)

STEPS = {
    "1 · Definizione del problema": render_step_problem_definition,
    "2 · Modello qualitativo": render_step_qualitative_model,
    "3 · Modello quantitativo": render_step_quantitative_model,
    "4 · Calibrazione": render_step_calibration,
}
STEP_LABELS = list(STEPS)
STEP_KEY = "sd_step"


def _go_to_step(offset: int = 0) -> None:
    """The selector and both footer controls share the same navigation event."""
    current = STEP_LABELS.index(st.session_state[STEP_KEY])
    target = min(max(current + offset, 0), len(STEP_LABELS) - 1)
    st.session_state[STEP_KEY] = STEP_LABELS[target]
    if st.query_params.get("step", "1") != str(target + 1):
        st.query_params["step"] = str(target + 1)
    st.session_state["sd_scroll_to_step"] = True


# Use stable numbers in shared links, independent of the interface language.
requested = st.query_params.get("step")
linked_steps = {str(i): label for i, label in enumerate(STEP_LABELS, 1)}
if STEP_KEY not in st.session_state or (
    requested in linked_steps and linked_steps[requested] != st.session_state[STEP_KEY]
):
    st.session_state[STEP_KEY] = linked_steps.get(requested, STEP_LABELS[0])
    st.session_state["sd_scroll_to_step"] = requested in linked_steps

st.title(tr("Metodologia"), anchor=False)
st.markdown(tr(
    "SEneCa è un modello di simulazione del sistema energetico cantonale sviluppato "
    "dalla SUPSI mediante l’approccio **System Dynamics (SD)**. La sua realizzazione "
    "ha coinvolto gli attori del settore energetico ticinese attraverso un percorso "
    "partecipativo articolato in otto workshop, tra il 2022 e il 2026."
))

# Stable section IDs keep internal links independent of the selected language.
sections = (
    ("partecipazione", tr("Percorso partecipativo")),
    ("system-dynamics", "System Dynamics"),
    ("percorso", tr("Sviluppo del modello")),
)
st.html(
    f'<nav class="sd-index" aria-label="{escape(tr("Metodologia"))}">'
    + "".join(f'<a href="#{anchor}" target="_self">{escape(label)}</a>' for anchor, label in sections)
    + "</nav>"
)

st.header(tr("Il percorso partecipativo"), anchor="partecipazione")
render_participation()

st.header(tr("Approccio System Dynamics"), anchor="system-dynamics")
render_loop_badge_style()
render_sd_intro()

with st.container(key="sd_path"):
    st.header(tr("### Lo sviluppo del modello in quattro passi").removeprefix("### "), anchor="percorso")
    st.markdown(
        tr("Dalla definizione del problema con gli stakeholder ai modelli "
        "qualitativi, ai dati storici e alla calibrazione. Il percorso prepara "
        "alla lettura delle sezioni Simulazioni SEneCa.")
    )
    active = st.segmented_control(
        tr("Passo del percorso"),
        STEP_LABELS,
        format_func={value: tr(value).partition(" · ")[-1] for value in STEP_LABELS}.get,
        key=STEP_KEY, required=True,
        label_visibility="collapsed", width="stretch",
        on_change=_go_to_step,
    )

index = STEP_LABELS.index(active)
with st.container(key=f"sd_content_{index + 1}"):
    STEPS[active]()

with st.container(horizontal=True, key="sd_navigation"):
    st.button(
        tr("Indietro"),
        type="tertiary", icon=":material/arrow_back:",
        disabled=index == 0,
        on_click=_go_to_step, args=(-1,),
    )
    st.markdown(tr("Passo {current} di {total}", current=index + 1, total=len(STEPS)), width="content")
    last = index == len(STEPS) - 1
    st.button(
        tr("Torna all’inizio") if last else tr("Avanti"),
        type="tertiary",
        icon=":material/arrow_upward:" if last else ":material/arrow_forward:",
        icon_position="right",
        on_click=_go_to_step, args=(-index if last else 1,),
    )

if st.session_state.pop("sd_scroll_to_step", False):
    # Scroll only on navigation. Changing a chart or opening a detail must keep
    # the reader at the current position in Streamlit's scrollable main area.
    st.html(f"""
        <script>
        requestAnimationFrame(() => {{
          // A same-page history change does not rerun Streamlit. Use the same
          // selector as a normal click, without adding a second history entry.
          window.senecaStepHistory?.abort();
          window.senecaStepHistory = new AbortController();
          const methodPath = location.pathname;
          window.addEventListener("popstate", () => {{
            if (location.pathname !== methodPath) return;
            const url = new URL(location.href);
            const number = url.searchParams.get("step");
            const i = /^[1-4]$/.test(number) ? Number(number) - 1 : 0;
            const step = document.querySelectorAll(".st-key-sd_step button")[i];
            if (step?.getAttribute("aria-checked") !== "false") return;
            // Streamlit keeps the previous query when the original URL had
            // none. Normalize this entry in place to preserve Forward.
            if (!number) {{
              url.searchParams.set("step", "1");
              history.replaceState(history.state, "", url);
            }}
            step.click();
          }}, {{signal: window.senecaStepHistory.signal}});
          const title = document.querySelector(".st-key-sd_path h2");
          if (!title || !document.querySelector(".st-key-sd_content_{index + 1}")) return;
          title.tabIndex = -1;
          title.focus({{preventScroll: true}});
          title.scrollIntoView({{block: "start", behavior: "instant"}});
        }});
        </script>
    """, unsafe_allow_javascript=True)
