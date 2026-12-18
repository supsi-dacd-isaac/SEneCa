from pathlib import Path
import sys, unittest, string, gettext
from unittest.mock import patch
from babel.messages.pofile import read_po
from streamlit.testing.v1 import AppTest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'pv_batteries')]
from pv_batteries import i18n

class FourLanguageTests(unittest.TestCase):
    def test_catalogs_cover_the_same_messages_and_preserve_placeholders(self):
        catalogs={}
        for lang in ('en','fr','de'):
            with (ROOT/f'locales/{lang}/LC_MESSAGES/seneca.po').open('rb') as f:catalogs[lang]=read_po(f)
        expected={m.id for m in catalogs['en'] if m.id}
        for lang,c in catalogs.items():
            self.assertEqual(expected,{m.id for m in c if m.id})
            for m in c:
                if not m.id:continue
                self.assertTrue(m.string,(lang,m.id))
                self.assertNotIn('fuzzy',m.flags)
                fields=lambda v:{name for _,name,_,_ in string.Formatter().parse(v) if name is not None}
                self.assertEqual(fields(m.id),fields(m.string),(lang,m.id))
                self.assertFalse(any(ord(x)<32 and x!='\n' for x in m.string),(lang,m.id))
            translator=gettext.translation('seneca',ROOT/'locales',languages=[lang])
            self.assertNotEqual(translator.gettext('Veicoli'),'Veicoli')

    def test_every_page_renders_in_french_and_german(self):
        for file in sorted((ROOT/'pages').glob('*.py')):
            for lang in ('fr','de'):
                with self.subTest(page=file.name,language=lang),patch('sure_live.get_engine') as engine:
                    # Home's internal page links require the real st.navigation registry.
                    entry = ROOT / "app.py" if file.name == "home.py" else file
                    app = AppTest.from_file(str(entry), default_timeout=90)
                    app.session_state["ui_language"] = lang
                    app.run()
                    self.assertFalse(app.exception,[x.message for x in app.exception])
                    self.assertFalse(app.error,[x.value for x in app.error])
                    if file.name == "home.py":
                        self.assertEqual(app.title[0].value, i18n.catalog(lang).gettext("Scenari energetici per il Ticino al 2050"))
                    engine.assert_not_called()

    def test_methodology_headings_and_navigation(self):
        for lang in ("it", "en", "fr", "de"):
            with self.subTest(language=lang):
                app = AppTest.from_file(str(ROOT / "pages/0_Approccio_System_Dynamics.py"), default_timeout=60)
                app.session_state["ui_language"] = lang
                app.run()
                translate = i18n.catalog(lang).gettext
                self.assertFalse(app.exception)
                self.assertNotIn("step", app.query_params)
                self.assertEqual([h.value for h in app.header], [
                    translate("Il percorso partecipativo"),
                    translate("Approccio System Dynamics"),
                    translate("### Lo sviluppo del modello in quattro passi").removeprefix("### "),
                ])
                self.assertEqual(app.expander[0].label, translate("Come sono state definite le priorità di analisi?"))
                self.assertIn("2024", app.caption[0].value)
                self.assertFalse(any("2025" in c.value for c in app.caption))
                self.assertEqual(len(app.latex), 1)
                self.assertEqual([(h.value, h.proto.icon) for h in app.subheader[:2]], [
                    (translate("La struttura"), ":material/account_tree:"),
                    (translate("I feedback loop"), ":material/loop:"),
                ])
                self.assertTrue(app.button[0].disabled)
                app.button[-1].click().run()
                self.assertFalse(app.exception)
                self.assertEqual(len(app.latex), 1)
                self.assertEqual(app.query_params["step"], ["2"])
                progress = translate("Passo {current} di {total}").format(current=2, total=4)
                self.assertIn(progress, [m.value for m in app.markdown])
                self.assertIn(translate("Come si legge una freccia"), [h.value for h in app.subheader])
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.query_params["step"], ["1"])
                self.assertTrue(app.button[0].disabled)

    def test_methodology_direct_links_and_restart(self):
        for step, expected in (("3", 3), ("4", 4), ("0", 1), ("unknown", 1)):
            with self.subTest(step=step):
                app = AppTest.from_file(str(ROOT / "pages/0_Approccio_System_Dynamics.py"), default_timeout=60)
                app.query_params["step"] = step
                app.run()
                self.assertFalse(app.exception)
                self.assertTrue(app.session_state["sd_step"].startswith(f"{expected} ·"))
                if expected == 4:
                    self.assertEqual(len(app.metric), 4)
                    app.button[-1].click().run()
                    self.assertEqual(app.query_params["step"], ["1"])
                    self.assertTrue(app.button[0].disabled)

    def test_live_switch_preserves_inputs_without_running_engine(self):
        script=f"import runpy\nfrom pv_batteries.i18n import language_selector\nlanguage_selector()\nrunpy.run_path({str(ROOT/'pages/9_Esplora_SURE_PySD.py')!r})"
        with patch('sure_live.get_engine') as engine:
            app=AppTest.from_string(script,default_timeout=60).run()
            app.select_slider(key='exp_PV rebate cantonal').set_value(.2).run()
            for lang in ('fr','de','it','en'):
                app.radio(key='ui_language').set_value(lang).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.select_slider(key='exp_PV rebate cantonal').value,.2)
                engine.assert_not_called()
