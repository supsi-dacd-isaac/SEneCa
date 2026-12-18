"""Italian/English pilot: locale isolation, stable choices and identical data."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import PropertyMock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'pv_batteries')]
from pv_batteries import i18n
from pv_batteries.policy_labels import POLICY_LABELS
import pv_batteries_config as cfg
import risanamento_config as heat_cfg


def numeric_chart(options):
    """All data, ranges and styling except explicitly localised presentation."""
    item = deepcopy(options)
    item.pop('toolbox', None)
    item.get('grid', {}).pop('containLabel', None)
    def strip(v):
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items() if k != 'name'}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return '<label>' if isinstance(v, str) else v
    return strip(item)


class TranslationTests(unittest.TestCase):
    def test_catalog_and_fallback(self):
        en = i18n.catalog('en')
        self.assertEqual(en.gettext('Potenza PV totale'), 'Total PV capacity')
        self.assertEqual(en.gettext('Unknown technical variable'), 'Unknown technical variable')
        self.assertEqual(i18n.catalog('it').gettext('Potenza PV totale'), 'Potenza PV totale')
        for name in cfg.INPUT_ORDER:
            for field in ('label', 'short_label', 'control_label', 'help'):
                message = POLICY_LABELS[name].get(field)
                if message:
                    self.assertNotEqual(en.gettext(message), message, (name, field))

    def test_chart_translation_is_pure_and_preserves_data(self):
        from echarts_charts import build_line_options
        from chart_views import add_historical_options
        source = build_line_options([2023, 2024], {'Produzione': [1.2, None]}, unit='GWh', compare={'Produzione':[1.0, 3.0]})
        add_historical_options(source, pd.DataFrame({'Produzione':[1.1, 2.0]}))
        original = deepcopy(source)
        with patch.object(i18n, 'language', return_value='en'):
            translated = i18n.chart_options(source)
        self.assertEqual(source, original)
        for before, after in zip(source["series"], translated["series"]):
            for field in ("lineStyle", "itemStyle", "data"):
                self.assertEqual(before.get(field), after.get(field))
        self.assertEqual(numeric_chart(source), numeric_chart(translated))
        self.assertEqual([s['name'] for s in translated['series']],
                         ['Generation', 'Generation (Baseline)', 'Generation (observed)'])
        self.assertEqual(translated['legend']['data'], [s['name'] for s in translated['series']])

    def test_readable_series_keep_colours_data_and_baseline_matching(self):
        from echarts_charts import build_line_options
        original = build_line_options([2024, 2025], {'SFH': [1., 2.], 'MFH': [3., 4.]},
                                      unit='MW', compare={'SFH': [2., 3.], 'MFH': [4., 5.]})
        for lang in ('it', 'en', 'fr', 'de'):
            with patch.object(i18n, 'language', return_value=lang):
                translated = i18n.chart_options(original)
            self.assertEqual(numeric_chart(original), numeric_chart(translated))
            self.assertNotIn('SFH', translated['legend']['data'])
            self.assertEqual(translated['legend']['data'], [s['name'] for s in translated['series']])
            for before, after in zip(original['series'], translated['series']):
                self.assertEqual(before['lineStyle'], after['lineStyle'])
                self.assertEqual(before['itemStyle'], after['itemStyle'])

    def test_language_is_session_local(self):
        code = "from pv_batteries.i18n import language_selector, tr\nimport streamlit as st\nlanguage_selector()\nst.title(tr('Potenza PV totale'))"
        a = AppTest.from_string(code).run()
        b = AppTest.from_string(code).run()
        a.radio(key='ui_language').set_value('en').run()
        self.assertEqual(a.title[0].value, 'Total PV capacity')
        b.run()
        self.assertEqual(b.title[0].value, 'Potenza PV totale')

    def test_home_language_switch(self):
        at = AppTest.from_file(str(ROOT/'app.py'), default_timeout=30).run()
        at.radio(key='ui_language').set_value('en').run()
        self.assertFalse(at.exception)
        self.assertEqual(at.title[0].value, 'Energy scenarios for Ticino through 2050')
        at.radio(key='ui_language').set_value('it').run()
        self.assertEqual(at.title[0].value, 'Scenari energetici per il Ticino al 2050')

    def test_home_supsi_and_sure_links_in_all_languages(self):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        for lang in ("en", "de", "fr", "it"):
            with self.subTest(lang=lang):
                at.radio(key="ui_language").set_value(lang).run()
                self.assertFalse(at.exception)
                self.assertEqual(len(at.expander), 4)
                self.assertEqual(len(at.get("page_link")), 5)
                translate = i18n.catalog(lang).gettext
                for link, (page, title, description) in zip(at.get("page_link")[1:], (
                    ("PV_e_Batterie", "PV e batterie", "Produzione solare, accumulo e autoconsumo."),
                    ("Riscaldamento_e_Risanamento", "Riscaldamento e risanamento",
                     "Effetti dei risanamenti sui consumi e sulle emissioni."),
                    ("Veicoli", "Veicoli", "Quota di auto elettriche ed emissioni di CO₂."),
                    ("Elettricità", "Elettricità", "Produzione locale e importazioni ora per ora."),
                ), strict=True):
                    self.assertEqual(link.proto.page, page)
                    self.assertEqual(link.proto.label, f"**{translate(title)}** {translate(description)}")
                    if lang != "it":
                        self.assertNotEqual(translate(description), description)
                self.assertEqual(at.title[0].value, translate("Scenari energetici per il Ticino al 2050"))
                self.assertIn("2050", at.title[0].value)
                self.assertEqual(at.markdown[0].value, translate(
                    "**Esplora la transizione energetica con SEneCa, il simulatore sviluppato dalla SUPSI.**"
                ))
                self.assertEqual(at.caption[0].value, translate(
                    "Confronta gli effetti delle politiche pubbliche sulla produzione e sui consumi di energia, sulle emissioni e sui costi per le famiglie."
                ))
                self.assertEqual([h.value for h in at.header], [
                    translate("Scegli un ambito"),
                    translate("Contesto e finanziamenti"),
                ])
                self.assertEqual([(h.value, h.proto.icon) for h in at.subheader[:2]], [
                    (translate("SURE, livello nazionale"), ":material/map:"),
                    (translate("Il caso Ticino, WP13"), ":material/location_on:"),
                ])
                self.assertTrue(all(h.proto.icon.startswith(":material/") for h in at.subheader))
                links = [el.proto for el in at.get("link_button")]
                site = ROOT / "documentation" / "_site"
                online = (site / "index.html").is_file() and (site / lang / "index.html").is_file()
                self.assertEqual([el.icon for el in links], [":material/north_east:"] * (3 if online else 2))
                if online:
                    self.assertEqual(links[1].url, f"/docs/{lang}/")
                    self.assertEqual(links[1].label, translate("Consulta la documentazione online"))
                if online or (ROOT / "SEneCa_documentation.pdf").exists():
                    pdf, = at.get("download_button")
                    self.assertEqual(pdf.proto.label, translate("Scarica la documentazione (PDF)"))
                    self.assertEqual(pdf.proto.icon, ":material/download:")
                charts = [el.proto.body for el in at.get("html")
                          if el.proto.body.startswith('<div class="seneca-rotation">')]
                self.assertEqual(len(charts), 1)
                self.assertEqual(charts[0].count('type="range"'), 1)
                for message in (
                    "Produzione fotovoltaica", "Consumi per il riscaldamento",
                    "GWh all’anno", "kWh/m² all’anno", "Anno simulato",
                    "Metti in pausa l’alternanza", "Riprendi l’alternanza",
                    "Mostra la produzione fotovoltaica", "Mostra i consumi per il riscaldamento",
                ):
                    self.assertIn(translate(message), charts[0])
                    if lang != "it":
                        self.assertNotEqual(translate(message), message)
                legends = [el.proto.body for el in at.get("html")
                           if el.proto.body.startswith('<div class="seneca-legend">')]
                self.assertEqual(len(legends), 1)
                for label in ("Incentivi più alti", "Scenario base", "Incentivi più bassi"):
                    self.assertIn(translate(label), legends[0])
                    if lang != "it":
                        self.assertNotEqual(translate(label), label)
                masthead = next(el.proto.body for el in at.get("html")
                                if el.proto.body.startswith('<div class="seneca-masthead">'))
                self.assertEqual(masthead.count('<img src="data:image/png;base64,'), 2)
                self.assertIn('alt="SUPSI"', masthead)
                self.assertIn('alt="SWEET SURE"', masthead)
                self.assertIn('href="https://sweet-sure.ch/"', masthead)
                privacy = [md.value for md in at.markdown if "privacy" in md.value.lower()]
                if lang == "it":
                    self.assertEqual(privacy, ["[Informativa privacy SUPSI ↗](https://www.supsi.ch/informativa-privacy)"])
                else:
                    self.assertEqual(privacy, ["[SUPSI Privacy Policy ↗](https://www.supsi.ch/en/privacy-policy)"])
                path = "sistemi-energetici" if lang == "it" else "en/energy-systems"
                link = f"[**SUPSI**](https://www.isaac.supsi.ch/{path})"
                project = [md.value for md in at.markdown if "SURE" in md.value and "Sustainable" in md.value]
                self.assertEqual(len(project), 2)
                self.assertIn(link, project[0])
                for text in project:
                    self.assertEqual(text.count("[**SURE**](https://sweet-sure.ch/)"), 1)

    def test_home_chart_release(self):
        data = json.loads((ROOT / "content/home-scenarios.json").read_text())
        self.assertEqual(data["release"], json.loads((ROOT / "data-release.json").read_text())["tag"])
        self.assertEqual(data["start_year"], 2025)
        for key, variable, parameter, levels in (
            ("pv", "Total PV electricity production", "PV rebate cantonal", (0, .1, .2)),
            ("heat", "Specific final consumption", "Retrofit incentive input", (25, 50, 75)),
        ):
            chart = data[key]
            self.assertEqual((chart["variable"], chart["input"]), (variable, parameter))
            self.assertEqual(chart["levels"], dict(zip(("low", "base", "high"), levels)))
            self.assertEqual(chart["series"].keys(), chart["levels"].keys())
            for values in chart["series"].values():
                self.assertEqual(len(values), 26)

    @unittest.skipUnless(cfg.CONSOLIDATED_TRAJ.exists() and heat_cfg.CONSOLIDATED_TRAJ.exists(),
                         "Install the pinned data release to verify both Home charts")
    def test_home_charts_change_only_the_indicated_incentive(self):
        data = json.loads((ROOT / "content/home-scenarios.json").read_text())
        for key, config in (("pv", cfg), ("heat", heat_cfg)):
            chart = data[key]
            self.assertEqual(chart["levels"]["base"], config.BASE_SCENARIO[chart["input"]])
            for level, value in chart["levels"].items():
                with self.subTest(chart=key, level=level):
                    params = {**config.BASE_SCENARIO, chart["input"]: value}
                    frame = pd.read_parquet(
                        config.CONSOLIDATED_TRAJ, columns=["Time", chart["variable"]],
                        filters=[(name, "=", v) for name, v in params.items()] +
                                [("Time", ">=", data["start_year"])],
                    ).sort_values("Time")
                    self.assertEqual(frame["Time"].tolist(), list(range(2025, 2051)))
                    self.assertEqual(chart["series"][level], frame[chart["variable"]].tolist())

    def test_browser_language_on_first_visit_and_manual_override(self):
        home_title = "Scenari energetici per il Ticino al 2050"
        for locale, expected in (("it-CH", "it"), ("de-CH", "de"), ("fr-CH", "fr"),
                                 ("en-GB", "en"), ("es-ES", "it"), (None, "it")):
            with self.subTest(locale=locale), patch.object(
                type(i18n.st.context), "locale", new_callable=PropertyMock, return_value=locale
            ):
                at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
                self.assertFalse(at.exception)
                self.assertEqual(at.radio(key="ui_language").value, expected)
                self.assertEqual(at.title[0].value, i18n.catalog(expected).gettext(home_title))
                if expected == "fr":
                    at.radio(key="ui_language").set_value("it").run()
                    at.run()
                    self.assertEqual(at.radio(key="ui_language").value, "it")
                    self.assertEqual(at.title[0].value, home_title)

    @unittest.skipUnless(cfg.CONSOLIDATED_TRAJ.exists(), 'Install the pinned data release for the PV integration test')
    def test_pv_values_options_history_and_all_sections_survive_language_switch(self):
        # AppTest.switch_page executes a child page directly in Streamlit 1.64;
        # reproduce the shared entrypoint selector here. Real navigation is also
        # checked in the browser.
        code = f"import runpy\nfrom pv_batteries.i18n import language_selector\nlanguage_selector()\nrunpy.run_path({str(ROOT/'pages/1_PV_e_Batterie.py')!r})"
        at = AppTest.from_string(code, default_timeout=45).run()
        self.assertFalse(at.exception)
        at.select_slider(key='pv_input_PV rebate cantonal').set_value(.2).run()
        at.checkbox(key='pv_compare_base').check().run()
        at.session_state['pv_input_Energy Community scenario'] = 1.0
        at.run()
        for section in [g['title'] for g in cfg.OUTPUT_GROUPS]:
            at.session_state['pv_section'] = section
            at.run()
            if section == 'Adozione fotovoltaico':
                at.checkbox(key='pv_0_Fotovoltaico_calibration').check().run()
                at.checkbox(key='pv_Adozione fotovoltaico_Potenza PV non residenziale_history').check().run()
                at.session_state['pv_Adozione fotovoltaico_Potenza PV non residenziale_time_view'] = 'annual'
                at.run()
            if section == 'Adozione batterie':
                at.checkbox(key='pv_0_Accumulatori_calibration').check().run()
            self.assertFalse(at.exception)
            values = [m.value for m in at.metric]
            frame = at.dataframe[0].value.copy()
            at.radio(key='ui_language').set_value('en').run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state['pv_section'], section)
            self.assertEqual(at.select_slider(key='pv_input_PV rebate cantonal').value,.2)
            self.assertEqual(at.session_state['pv_input_Energy Community scenario'],1.0)
            self.assertTrue(at.checkbox(key='pv_compare_base').value)
            self.assertEqual([m.value for m in at.metric],values)
            pd.testing.assert_frame_equal(at.dataframe[0].value,frame)
            self.assertEqual(at.title[0].value,'PV & decentralised batteries')
            at.radio(key='ui_language').set_value('it').run()
            self.assertFalse(at.exception)
            self.assertEqual([m.value for m in at.metric],values)
            pd.testing.assert_frame_equal(at.dataframe[0].value,frame)


if __name__ == '__main__':
    unittest.main()
