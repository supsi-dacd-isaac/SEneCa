"""Shared scenario downloads. Defer work until the user asks for one format."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import mimetypes
from threading import Lock

import pandas as pd
import streamlit as st
from streamlit import runtime
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from pv_batteries.i18n import language, tr
from pv_batteries.scenario_export import Scenario, scenario_xlsx, scenario_zip

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Slim images lack /etc/mime.types. Streamlit infers the media URL suffix
# from the MIME type, independently of the Content-Disposition filename.
mimetypes.add_type(XLSX_MIME, ".xlsx")


def _session_download(generate, filename, mime):
    ctx = get_script_run_ctx()
    lock = Lock()
    data = None

    def download():
        # Only reuse bytes for the same rendered button. A new scenario,
        # language or session always creates a new closure.
        nonlocal data
        with lock:
            if data is None:
                data = generate()
        # Streamlit 1.64 leaves deferred bytes unreferenced. Other sessions'
        # reruns can therefore evict them between the response and the GET.
        # Keep one reference per format until this session reruns or closes.
        # The storage deduplicates by content, MIME type and filename.
        if ctx is not None and runtime.exists():
            rt = runtime.get_instance()
            if rt.is_active_session(ctx.session_id):
                # Never attach our session to Streamlit's shared worker pool.
                with ThreadPoolExecutor(1, initializer=add_script_run_ctx, initargs=(None, ctx)) as pool:
                    pool.submit(rt.media_file_mgr.add, data, mime, f"scenario.{mime}",
                                file_name=filename, is_for_static_download=True).result()
        return data

    return download


def render_downloads(frame: pd.DataFrame, scenario: Scenario) -> None:
    lang = language()
    with st.container(horizontal=True, key="scenario_downloads"):
        for title, export, suffix, mime, icon in (
            (tr("Scarica Excel"), scenario_xlsx, ".xlsx", XLSX_MIME, ":material/table_view:"),
            (tr("Scarica ZIP con CSV e JSON"), scenario_zip, ".zip", "application/zip", ":material/folder_zip:"),
        ):
            filename = scenario.basename + suffix
            st.download_button(
                title, data=_session_download(partial(export, frame, scenario, lang), filename, mime),
                file_name=filename, mime=mime, on_click="ignore", icon=icon,
                key=f"scenario_{suffix[1:]}",
            )


def render_trajectories(frame, config, values, basename):
    params = dict(zip(config.INPUT_ORDER, values, strict=True))
    st.dataframe(frame, width="stretch")
    st.caption(tr("Entrambi i formati includono le traiettorie e i parametri dello scenario selezionato."))
    render_downloads(frame, Scenario.precomputed(params, basename))
