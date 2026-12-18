"""Esplora scenari SURE — backend PySD.

Sidebar con gli stessi input delle pagine Risultati, raggruppati per sezione.
I risultati sono divisi in quattro sottopagine selezionabili, impaginate come le
pagine Risultati omonime.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from pv_batteries.i18n import tr, display_frame
from pv_batteries.scenario_export import Scenario

PROJECT_DIR = Path(__file__).resolve().parent.parent
PVBAT = PROJECT_DIR / "pv_batteries"
for p in (str(PROJECT_DIR), str(PVBAT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pysd_explore_config as cfg  # noqa: E402
importlib.reload(cfg)  # evita config stale se Streamlit tiene sys.modules
import sure_paths as paths  # noqa: E402
import sure_pysd as sp  # noqa: E402
import sure_backend as backend
from sure_live import get_engine, run_with_progress
import elettricita_config as elec_cfg  # noqa: E402
import explore_results_charts as erc  # noqa: E402
import section_ui_hourly as _sui_h  # noqa: E402
importlib.reload(elec_cfg)
importlib.reload(_sui_h)
importlib.reload(erc)
from explore_results_charts import (  # noqa: E402
    df_has_results_columns,
    render_elettricita_from_pysd,
    render_pv_topic_sections,
    render_risanamento_section,
    render_veicoli_section,
)
from section_ui import render_section_picker  # noqa: E402
from live_summary import build_comparison_table, render_live_summary, render_scenario_data  # noqa: E402
import risanamento_config as ris_cfg  # noqa: E402
import veicoli_config as vei_cfg  # noqa: E402

# Sottopagine dei risultati, con gli stessi titoli delle pagine pre-calcolate.
SUBPAGE_PV = "PV e Batterie"
SUBPAGE_RIS = "Riscaldamento e Risanamento"
SUBPAGE_VEI = "Veicoli"
SUBPAGE_ELEC = "Elettricità"
SUBPAGES = [SUBPAGE_PV, SUBPAGE_RIS, SUBPAGE_VEI, SUBPAGE_ELEC]
EXPLORE_SECTION_KEY = "explore_section"

# Bump per invalidare @st.cache_resource dopo cambio OUTPUTS / prune
ENGINE_CACHE_VERSION = "results_charts_v2_elec"

YEARS = range(2011, 2051)


def _params_fingerprint(params: dict[str, float]) -> str:
    from sure_julia.common import identity
    from sure_julia.catalog import parameters
    return identity(parameters(params))


# =============================================================
# ENGINE
# =============================================================
def default_variant() -> str:
    """Base supportata v8; le simulazioni usano il modello canonico corretto."""
    return paths.variant()


@st.cache_data(show_spinner=False, max_entries=64)
def run_live(engine_id: str, params_fp: str, params_json: str, _engine, _on_progress=None) -> pd.DataFrame:
    options = {"on_progress": _on_progress} if _engine.backend == "julia" else {}
    return _engine.run(json.loads(params_json), outputs=sp.LIVE_OUTPUTS, flatten=True, **options)


def get_scenario(ui: dict[str, float], variant: str, title="Scenario") -> tuple[pd.DataFrame, dict[str, float]]:
    if variant != "v8":
        raise ValueError("Il backend di produzione richiede SURE v8")
    from sure_julia.catalog import parameters
    params = parameters(cfg.ui_to_pysd_params(ui))
    engine_id = backend.engine_identity()
    if backend.backend_name() == "julia":
        df = run_with_progress(lambda update: run_live(
            engine_id, _params_fingerprint(params), json.dumps(params, sort_keys=True, allow_nan=False),
            get_engine(engine_id), update), title)
    else:
        with st.spinner(tr("Simulazione in corso...")):
            df = run_live(engine_id, _params_fingerprint(params),
                          json.dumps(params, sort_keys=True, allow_nan=False), get_engine(engine_id))
    return df, params


# =============================================================
# SIDEBAR
# =============================================================
def reset_policy_inputs() -> None:
    """Reset before widgets are instantiated on the next rerun."""
    for inp in cfg.ALL_INPUTS:
        key = f"exp_{inp.name}"
        if inp.choice_labels and inp.default in inp.choice_labels:
            st.session_state[key] = inp.choice_labels[inp.default]
        elif inp.binary:
            st.session_state[key] = "Sì" if inp.default else "No"
        else:
            st.session_state[key] = inp.default


def render_sidebar() -> tuple[dict[str, float], bool, str]:
    variant = default_variant()
    paths.set_variant(variant)

    st.sidebar.header(tr("Input di policy"))
    # Keep the action at the top, but don't allow a rerun with partial widget state.
    run_slot = st.sidebar.empty()
    n_ok = sum(1 for i in cfg.ALL_INPUTS if i.supported)
    n_tot = len(cfg.ALL_INPUTS)
    st.sidebar.caption(
        tr('Sezioni allineate alle pagine Simulazioni SEneCa. **{v0}/{v1}** leve applicate al modello SURE v8.', v0=n_ok, v1=n_tot)
    )
    ui: dict[str, float] = {}

    # A rerun may reach a browser that is still loading its widget components.
    # Keep sending the real defaults: None would initialize late sliders at zero.
    # Only the reset callback supplies explicit session-state values instead.
    resetting = st.session_state.get("reset_policy_inputs", False)
    for section_title, inputs in cfg.SECTIONS:
        with st.sidebar.expander(tr(section_title), expanded=(section_title.startswith("1."))):
            for inp in inputs:
                key = f"exp_{inp.name}"
                help_txt = inp.note or None
                label = tr(inp.control_label or inp.label)
                if inp.unit:
                    label = f"{label} [{tr(inp.unit)}]" if inp.unit != "-" else label

                if not inp.supported:
                    if inp.choice_labels:
                        st.selectbox(
                            tr(label),
                            options=[inp.choice_labels[v] for v in inp.values
                                     if v in inp.choice_labels],
                            format_func={value: tr(value) for value in inp.choice_labels.values()}.get,
                            index=None if resetting else
                            (list(inp.values).index(inp.default) if inp.default in inp.values else 0),
                            disabled=True,
                            help=tr(help_txt or "Non disponibile in PySD"),
                            key=key,
                        )
                    elif inp.binary:
                        st.radio(
                            tr(label), ("No", "Sì"),
                            format_func={value: tr(value) for value in ("No", "Sì")}.get,
                            index=None if resetting else int(inp.default),
                            horizontal=True,
                            disabled=True,
                            help=tr(help_txt or "Non disponibile in PySD"),
                            key=key,
                        )
                    else:
                        scale = inp.scale
                        st.select_slider(
                            tr(label),
                            options=inp.live_values,
                            value=None if resetting else inp.default,
                            format_func=lambda x, scale=scale: f"{x * scale:g}",
                            disabled=True,
                            help=tr(help_txt or "Non disponibile in PySD"),
                            key=key,
                        )
                    ui[inp.name] = float(inp.default)
                    continue

                if inp.choice_labels:
                    labels = [inp.choice_labels[v] for v in inp.values
                              if v in inp.choice_labels]
                    inv = {inp.choice_labels[v]: v for v in inp.values
                           if v in inp.choice_labels}
                    default_label = inp.choice_labels.get(
                        inp.default, labels[0] if labels else "")
                    idx = labels.index(default_label) if default_label in labels else 0
                    chosen = st.selectbox(
                        tr(label), options=labels, format_func={value: tr(value) for value in labels}.get,
                        index=None if resetting else idx,
                        help=tr(help_txt), key=key,
                    )
                    # widget senza valore (stato di sessione non valido): scenario base
                    ui[inp.name] = float(inv.get(chosen, inp.default))
                elif inp.binary:
                    choice = st.radio(
                        tr(label), ("No", "Sì"),
                        format_func={value: tr(value) for value in ("No", "Sì")}.get,
                        index=None if resetting else int(inp.default),
                        horizontal=True,
                        help=tr(help_txt), key=key,
                    )
                    ui[inp.name] = float(inp.default) if choice is None else (1.0 if choice == "Sì" else 0.0)
                else:
                    scale = inp.scale
                    ui[inp.name] = float(st.select_slider(
                        tr(label),
                        options=inp.live_values,
                        value=None if resetting else inp.default,
                        format_func=lambda x, scale=scale: f"{x * scale:g}",
                        help=tr(help_txt), key=key,
                    ))

    st.sidebar.button(
        tr("Ripristina scenario base"), width="stretch", key="reset_policy_inputs", on_click=reset_policy_inputs,
    )
    run_clicked = run_slot.button(
        tr("Simula e confronta vs base"), type="primary", width="stretch", key="run_scenario",
    )

    return ui, run_clicked, variant


# =============================================================
# PLOTS
# =============================================================


def show_changes(rows):
    st.markdown("\n".join(f"- **{name}** · {old} → {new}" for name, old, new in rows))


def pending_inputs(current, applied):
    changes = list(cfg.input_rows(current, applied, changes_only=True))
    if not changes:
        return False
    panel = st.empty()
    with panel.container():
        st.warning(tr("Parametri modificati. Grafici e download si riferiscono ancora all’ultima simulazione."))
        if len(changes) > 3:
            with st.expander(tr("Modifiche da simulare ({count})", count=len(changes))):
                show_changes(changes)
        else:
            show_changes(changes)
        recalculate = st.button(tr("Ricalcola"), type="primary", key="recalculate")
    if recalculate:
        panel.empty()
    return recalculate


def render_results(ui: dict[str, float], user_df: pd.DataFrame, base_df: pd.DataFrame,
                   scenario: Scenario):
    st.header(tr("Scenario scelto vs scenario base"))
    baseline = cfg.base_ui_values()
    changes = list(cfg.input_rows(ui, baseline, changes_only=True))
    if changes:
        st.markdown(tr("**Differenze rispetto allo scenario base**"))
        show_changes(changes[:3])
        if len(changes) > 3:
            st.caption(tr("Altri parametri modificati rispetto alla base: {count}", count=len(changes) - 3))
    else:
        st.markdown(tr("I parametri simulati coincidono con lo scenario base."))
    with st.expander(tr("Tutti i parametri simulati")):
        st.table(pd.DataFrame(cfg.input_rows(ui, baseline), columns=[
            tr("Parametro"), tr("Base"), tr("Scenario")
        ]), hide_index=True)
    st.caption(
        tr('Confronto con lo scenario Base: linee tratteggiate nei grafici assoluti, pannelli separati nelle viste relative.')
    )

    # Sottopagine al posto delle tab: ogni blocco impagina i risultati come la
    # pagina omonima, selettori interni inclusi.
    active = render_section_picker(SUBPAGES, key=EXPLORE_SECTION_KEY)
    st.subheader(tr(active))

    if active != SUBPAGE_ELEC:
        render_live_summary(active, user_df, base_df)
        st.divider()

    if active == SUBPAGE_PV:
        if not df_has_results_columns(user_df):
            st.warning(
                tr("Colonne Risultati assenti dalla simulazione: la traduzione PySD "
                "caricata non contiene le variabili di questa sezione.")
            )
        else:
            render_pv_topic_sections(
                user_df, df_base=base_df, section_selector=True,
            )
    elif active == SUBPAGE_RIS:
        render_risanamento_section(
            user_df, ris_cfg.OUTPUTS, ris_cfg.FINAL_YEAR, df_base=base_df,
            explanations=ris_cfg.EXPLANATIONS,
        )
    elif active == SUBPAGE_VEI:
        render_veicoli_section(
            user_df, vei_cfg.OUTPUTS, vei_cfg.OUTPUT_LAYOUT, vei_cfg.FINAL_YEAR,
            df_base=base_df,
        )
    else:
        render_elettricita_from_pysd(
            user_df, df_base_wide=base_df, section_selector=True,
        )

    st.divider()
    render_scenario_tables(user_df, base_df, scenario)


def render_scenario_tables(user_df: pd.DataFrame, base_df: pd.DataFrame, scenario: Scenario):
    st.markdown(tr("**Differenza al 2050** (indicatori chiave)"))
    delta = build_comparison_table(base_df, user_df)
    if not delta.empty:
        st.dataframe(display_frame(delta), width="stretch", hide_index=True,
                     column_config={
                         **{tr(col): st.column_config.NumberColumn(format="localized", step=0.0001)
                            for col in ("Base 2050", "Scelta 2050", "Variazione")},
                         tr("Variazione [%]"): st.column_config.NumberColumn(format="%.1f"),
                     })
        st.caption(tr("Variazione = scenario scelto − Base. La percentuale non è definita se il Base è zero."))
    else:
        st.caption(tr("Nessuna colonna delta disponibile in questo DataFrame."))

    render_scenario_data(user_df, scenario)


# =============================================================
# MAIN
# =============================================================
st.title(tr("Simulazione in tempo reale"))
st.caption(
    tr('Simulazione live con {v0} output Risultati (PV / Risanamento / Veicoli / Elettricità).', v0=len(sp.LIVE_OUTPUTS))
)

ui, run_clicked, variant = render_sidebar()

if not run_clicked and "exp_ui" in st.session_state:
    run_clicked = pending_inputs(ui, st.session_state["exp_ui"])

if run_clicked:
    base_ui = cfg.base_ui_values()
    user_df, params = get_scenario(ui, variant, "Scenario scelto")
    base_df, _ = get_scenario(base_ui, variant, "Scenario base")
    st.session_state["exp_user_df"] = user_df
    st.session_state["exp_base_df"] = base_df
    st.session_state["exp_ui"] = ui
    st.session_state["exp_scenario"] = Scenario.capture(params, variant, backend.backend_name())

if "exp_user_df" in st.session_state:
    render_results(
        st.session_state["exp_ui"],
        st.session_state["exp_user_df"],
        st.session_state["exp_base_df"],
        st.session_state["exp_scenario"],
    )
else:
    st.info(
        tr("Imposta gli input nella barra laterale (sezioni 1–4) e premi "
        "**Simula e confronta vs base**. I grafici (incl. Elettricità oraria) "
        "appaiono nelle quattro sottopagine allineate alle pagine Simulazioni SEneCa. "
        "Se hai risultati in cache da prima dell'aggiornamento, rilancia la simulazione.")
    )
