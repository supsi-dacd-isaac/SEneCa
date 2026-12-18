"""Regression tests for the live scenario comparison and accessible chart controls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

import pysd_explore_config as cfg
from pv_batteries.i18n import catalog
from pv_batteries.scenario_downloads import _session_download

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pv_batteries"))
from echarts_charts import build_line_options, build_radar_options, build_stacked_bar_options, render_echarts


class InterfaceTests(unittest.TestCase):
    def test_run_button_is_sent_only_after_the_policy_widgets(self):
        button = DeltaGenerator.button
        snapshots = []

        def observe_button(container, *args, **kwargs):
            if kwargs.get("key") == "run_scenario":
                snapshots.append(st.session_state.to_dict())
            return button(container, *args, **kwargs)

        page = Path(__file__).resolve().parents[1] / "pages" / "9_Esplora_SURE_PySD.py"
        with patch.object(DeltaGenerator, "button", observe_button):
            app = AppTest.from_file(str(page), default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(snapshots), 1)
        for inp in cfg.ALL_INPUTS:
            key = f"exp_{inp.name}"
            self.assertIn(key, snapshots[0])
            if not inp.binary and not inp.choice_labels:
                self.assertEqual(snapshots[0][key], inp.default)

    def test_live_rerun_keeps_defaults_for_sliders_still_loading_in_the_browser(self):
        page = Path(__file__).resolve().parents[1] / "pages" / "9_Esplora_SURE_PySD.py"
        app = AppTest.from_file(str(page), default_timeout=30).run()
        app.run()
        self.assertFalse(app.exception)
        for inp in cfg.ALL_INPUTS:
            if not inp.binary and not inp.choice_labels:
                slider = app.select_slider(key=f"exp_{inp.name}")
                # A late-mounted slider uses the default in the message sent to the browser.
                self.assertEqual(list(slider.proto.default), [list(inp.live_values).index(inp.default)])
        key = "exp_PV rebate cantonal"
        app.select_slider(key=key).set_value(.11).run()
        self.assertEqual(app.select_slider(key=key).value, .11)
        app.button(key="reset_policy_inputs").click().run()
        self.assertEqual(app.select_slider(key=key).value, .10)

    def test_pending_changes_include_old_and_new_values_and_clear_on_revert(self):
        applied = cfg.base_ui_values()
        current = applied.copy()
        current["PV rebate cantonal"] = .11
        with patch("pv_batteries.i18n.language", return_value="it"):
            rows = list(cfg.input_rows(current, applied, changes_only=True))
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0][1].startswith("10%"))
            self.assertTrue(rows[0][2].startswith("11%"))
            self.assertFalse(list(cfg.input_rows(applied, applied, changes_only=True)))
            self.assertEqual(len(list(cfg.input_rows(current, applied))), 21)

    def test_download_is_lazy_and_reused_only_for_that_snapshot(self):
        generate = Mock(side_effect=[b"first", b"new"])
        with patch("pv_batteries.scenario_downloads.get_script_run_ctx", return_value=None):
            first = _session_download(generate, "scenario.zip", "application/zip")
            second = _session_download(generate, "scenario.zip", "application/zip")
        generate.assert_not_called()
        self.assertEqual(first(), b"first")
        self.assertEqual(first(), b"first")
        self.assertEqual(second(), b"new")
        self.assertEqual(generate.call_count, 2)

    def test_chart_has_localized_title_data_and_keyboard_access(self):
        options = build_line_options([2020, 2050], {"PV": [0., 10.]}, unit="MW")
        with (patch("echarts_charts.st.session_state", {}), patch("echarts_charts.st.iframe") as iframe,
              patch("pv_batteries.i18n.language", return_value="en")):
            render_echarts(options, chart_key="test", title="A & B")
        html = iframe.call_args.args[0]
        self.assertIn("<title>A &amp; B</title>", html)
        self.assertIn('role="img"', html)
        self.assertEqual(html.count('aria-controls="values"'), 1)
        self.assertIn('aria-label="Show chart data"', html)
        self.assertIn("<span>Table</span>", html)
        self.assertIn('<table aria-label="A &amp; B"></table>', html)
        self.assertNotIn('<caption', html)
        self.assertNotIn('"trend"', html)
        self.assertIn('el.setAttribute("aria-label", [document.title, description]', html)
        self.assertLess(html.index('toggle.addEventListener("click"'), html.index('toggle.hidden = false'))
        self.assertLess(html.index('toggle.hidden = false'), html.index("document.addEventListener('DOMContentLoaded'"))
        self.assertNotIn('"dataView"', html)
        self.assertIn('"magicType"', html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertEqual(iframe.call_args.kwargs["tab_index"], 0)

    def test_radar_uses_one_table_control_without_a_footer(self):
        options = build_radar_options(["PV", "Costi", "CO2"], [2, 3, 1], [1, 2, 1])
        with (patch("echarts_charts.st.session_state", {}), patch("echarts_charts.st.iframe") as iframe,
              patch("pv_batteries.i18n.language", return_value="it")):
            render_echarts(options, chart_key="radar", height=360)
        html = iframe.call_args.args[0]
        self.assertLess(html.index('aria-controls="values"'), html.index('role="img"'))
        self.assertIn("<span>Tabella</span>", html)
        self.assertIn("(pointer: coarse)", html)
        self.assertNotIn('"dataView"', html)
        self.assertNotIn('"magicType"', html)
        self.assertEqual(iframe.call_args.kwargs["height"], 360)

    def test_monthly_chart_keeps_full_names_in_the_data_table(self):
        for prefix in ("M", "H"):
            labels = [f"{prefix}{i}" for i in range(1, 13)]
            options = build_stacked_bar_options(labels, {"PV": list(range(12))}, unit="GWh")
            with (self.subTest(prefix=prefix), patch("echarts_charts.st.session_state", {}),
                  patch("echarts_charts.st.iframe") as iframe, patch("pv_batteries.i18n.language", return_value="it")):
                render_echarts(options, chart_key="power")
                html = iframe.call_args.args[0]
                if prefix == "M":
                    self.assertIn("const monthly = true;", html)
                    self.assertIn('"Gennaio"', html)
                    self.assertIn('"Dicembre"', html)
                else:
                    self.assertIn("const monthly = false;", html)
                self.assertEqual(options["xAxis"]["data"], labels)

    def test_new_controls_are_translated(self):
        for lang in ("en", "fr", "de"):
            for text in ("Tabella", "Grafico", "Mostra i dati del grafico", "Ricalcola", "Tutti i parametri simulati",
                         "Preparazione del file Excel…", "Preparazione del file ZIP…"):
                self.assertNotEqual(catalog(lang).gettext(text), text)
