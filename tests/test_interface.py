"""Regression tests for the live scenario comparison and accessible chart controls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import pysd_explore_config as cfg
from pv_batteries.i18n import catalog
from pv_batteries.scenario_downloads import _session_download

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pv_batteries"))
from echarts_charts import build_line_options, render_echarts


class InterfaceTests(unittest.TestCase):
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
        self.assertIn('aria-controls="values"', html)
        self.assertIn("Show chart data", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertEqual(iframe.call_args.kwargs["tab_index"], 0)

    def test_new_controls_are_translated(self):
        for lang in ("en", "fr", "de"):
            for text in ("Mostra i dati del grafico", "Ricalcola", "Tutti i parametri simulati",
                         "Preparazione del file Excel…", "Preparazione del file ZIP…"):
                self.assertNotEqual(catalog(lang).gettext(text), text)
