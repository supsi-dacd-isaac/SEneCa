"""The two downloads carry the same results and parameters."""
import csv
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import load_workbook
import pandas as pd
from streamlit.testing.v1 import AppTest
from streamlit.runtime.media_file_manager import MediaFileManager
from streamlit.runtime.media_file_storage import MediaFileStorageError
from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage

from pv_batteries.scenario_downloads import XLSX_MIME, _session_download
from pv_batteries.scenario_export import Ranking, Scenario, scenario_xlsx, scenario_zip
from sure_julia.catalog import parameters
from sure_julia.common import NATIVE_REVISION


class ScenarioExportTests(unittest.TestCase):
    def test_excel_url_survives_other_sessions_but_expires_with_its_owner(self):
        storage = MemoryMediaFileStorage("/media")
        manager = MediaFileManager(storage)
        ctx = SimpleNamespace(session_id="owner", pages_manager=SimpleNamespace(main_script_hash="test"))
        with (patch("pv_batteries.scenario_downloads.get_script_run_ctx", return_value=ctx),
              patch("pv_batteries.scenario_downloads.runtime") as runtime):
            runtime.get_instance.return_value.media_file_mgr = manager
            get_file = _session_download(lambda: b"test", "data.xlsx", XLSX_MIME)
            key = manager.add_deferred(get_file, XLSX_MIME, "button", "data.xlsx")
            filename = manager.execute_deferred(key).split("/")[-1]
        self.assertTrue(filename.endswith(".xlsx"))
        for _ in range(3):
            manager.clear_session_refs("other")
            manager.remove_orphaned_files()
        self.assertEqual(storage.get_file(filename).content, b"test")
        manager.clear_session_refs(ctx.session_id)
        manager.remove_orphaned_files()
        manager.remove_orphaned_files()
        with self.assertRaises(MediaFileStorageError):
            storage.get_file(filename)

    def test_precomputed_includes_only_selected_controls_and_preserves_missing_values(self):
        frame = pd.DataFrame({"Power": [1., float("nan")]}, index=pd.Index([2011, 2050], name="Time"))
        for name, value, label in [("FiT", .05, 5), ("MuKEn scenario", 2., "MoPEC 2025"),
                                   ("EV charger incentive input", 4000., 4000)]:
            scenario = Scenario.precomputed({name: value}, "test")
            with ZipFile(BytesIO(scenario_zip(frame, scenario, "it"))) as archive:
                self.assertEqual(archive.read("test.csv"), frame.to_csv().encode())
                meta = json.loads(archive.read("parametri.json"))
            self.assertNotIn("simulated_at", meta)
            self.assertEqual(meta["model_revision"], NATIVE_REVISION)
            self.assertEqual(meta["parameters"], {name: value})
            self.assertEqual(len(meta["controls"]), 1)
            self.assertEqual(meta["controls"][0]["value"], label)
            book = load_workbook(BytesIO(scenario_xlsx(frame, scenario, "it")))
            self.assertEqual(list(book.worksheets[0].values)[1], ("Power", 1., None))
            self.assertEqual(list(book.worksheets[1].values)[5][5:], (name, value))
            book.close()

    def test_ranking_retains_text_and_both_raw_and_normalized_weights(self):
        frame = pd.DataFrame({"Rank": [1, 2], "Policy": ["Sì", "No"], "Score": [.9, .5]})
        ranking = Ranking("Pesi assoluti", {"k": "Costo"}, {"k": .3})
        scenario = Scenario.precomputed({"k": 1.}, "ranking", ranking)
        with ZipFile(BytesIO(scenario_zip(frame, scenario, "it"))) as archive:
            self.assertEqual(archive.read("ranking.csv"), frame.to_csv(index=False).encode())
            meta = json.loads(archive.read("parametri.json"))
        book = load_workbook(BytesIO(scenario_xlsx(frame, scenario, "it")))
        self.assertEqual(list(book.worksheets[0].values)[1:], list(frame.itertuples(index=False, name=None)))
        self.assertEqual(book.worksheets[1]["A4"].value, meta["mode"])
        self.assertEqual(list(book.worksheets[1].values)[5], ("k", "Costo", .3, 1.))
        self.assertEqual(meta["controls"][0]["weight"], .3)
        self.assertEqual(meta["parameters"]["k"], 1.)
        book.close()

    def test_home_links_to_public_repository_in_all_languages(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        for lang in ("it", "en", "de", "fr"):
            app.radio(key="ui_language").set_value(lang).run()
            self.assertFalse(app.exception)
            links = [b.proto for b in app.get("link_button") if "GitHub" in b.proto.label]
            self.assertEqual([link.url for link in links], ["https://github.com/supsi-dacd-isaac/SEneCa"])

    def test_all_results_and_model_parameters_round_trip(self):
        frame = pd.DataFrame({
            "Hourly supply[CH,1]": [0.12345678901234566, 1.25e-16],
            "=literal": [-1. / 3, 0.],
        }, index=pd.Index([2011., 2050.], name="Time"))
        params = parameters({"FiT": .023, "Grant share HP": .13, "MuKEn scenario": 2.})
        run = Scenario.capture(params, "v8", "julia")
        params["FiT"] = 0.  # An edit after the run must not change the export.
        for lang, names in (("it", ["Risultati", "Parametri"]), ("en", ["Results", "Parameters"]),
                            ("de", ["Ergebnisse", "Parameter"]), ("fr", ["Résultats", "Paramètres"])):
            with self.subTest(language=lang):
                with ZipFile(BytesIO(scenario_zip(frame, run, lang))) as archive:
                    self.assertCountEqual(archive.namelist(), ["scenario_scelto.csv", "parametri.json"])
                    data = archive.read("scenario_scelto.csv")
                    meta = json.loads(archive.read("parametri.json"))
                self.assertEqual(data, frame.to_csv().encode("utf-8"))
                self.assertEqual(meta["results"]["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(meta["parameters"], run.parameters)
                self.assertEqual(meta["language"], lang)
                self.assertEqual(meta["parameters"]["FiT"], .023)
                self.assertEqual(len(meta["parameters"]), 41)
                self.assertEqual(len(meta["controls"]), 21)
                controls = {c["parameter"]: c for c in meta["controls"]}
                self.assertEqual(controls["FiT"]["value"], 2.3)
                self.assertEqual(controls["Grant share HP"]["value"], 13)
                self.assertEqual(controls["Grant share HP"]["baseline"], 20)
                book = load_workbook(BytesIO(scenario_xlsx(frame, run, lang)))
                self.assertEqual(book.sheetnames, names)
                results, inputs = book.worksheets
                self.assertEqual(results.freeze_panes, "B2")
                self.assertEqual(results["A3"].data_type, "s")
                csv_rows = list(csv.reader(StringIO(data.decode())))
                matrix = list(results.values)
                self.assertEqual(matrix[0][1:], (2011, 2050))
                for col, row in enumerate(matrix[1:], 1):
                    self.assertEqual(row[0], csv_rows[0][col])
                    self.assertEqual(row[1:], tuple(float(r[col]) for r in csv_rows[1:]))
                rows = list(inputs.values)[5:]
                self.assertEqual(len(rows), len(meta["parameters"]))
                self.assertEqual({r[5]: r[6] for r in rows}, meta["parameters"])
                for row in rows:
                    if row[5] in controls:
                        item = controls[row[5]]
                        self.assertEqual(row[:5], tuple(item[k] for k in
                                         ("section", "label", "baseline", "value", "unit")))
                for field in ("simulated_at", "release", "data_release", "model", "backend"):
                    self.assertIn(meta[field], inputs["A2"].value)
                self.assertIn(meta["model_revision"], inputs["A3"].value)
                book.close()


if __name__ == "__main__":
    unittest.main()
