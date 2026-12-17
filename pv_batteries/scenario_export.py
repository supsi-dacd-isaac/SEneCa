"""One snapshot for both Excel and CSV/JSON exports, independent of Streamlit state."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import math
import os
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
import xlsxwriter

import pysd_explore_config as cfg
from pv_batteries.i18n import catalog
from sure_julia.common import DEFAULT_MODEL, MODEL_REVISION, ROOT, model_directory, read


@dataclass(frozen=True)
class Ranking:
    mode: str
    labels: dict[str, str]
    raw_weights: dict[str, float]


@dataclass(frozen=True)
class Scenario:
    simulated_at: str | None
    release: str
    data_release: str
    model: str
    backend: str
    parameters: dict[str, float]
    model_revision: str
    basename: str
    ranking: Ranking | None = None

    @classmethod
    def capture(cls, params: dict[str, float], variant: str, backend: str) -> Scenario:
        revision = read(model_directory() / "build.json")["model_revision"] if backend == "julia" else MODEL_REVISION
        return cls(
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            os.getenv("SENECA_VERSION", "dev"),
            os.getenv("SENECA_DATA_RELEASE") or read(ROOT / "data-release.json")["tag"],
            f"SURE {variant}", backend, params.copy(), revision, "scenario_scelto",
        )

    @classmethod
    def precomputed(cls, params: dict[str, float], basename: str, ranking: Ranking | None = None) -> Scenario:
        # The release dataset is built with the bundled native model, independently
        # of the selected live backend. Its original run time is not available.
        return cls(
            None, os.getenv("SENECA_VERSION", "dev"),
            os.getenv("SENECA_DATA_RELEASE") or read(ROOT / "data-release.json")["tag"],
            "SURE v8", "julia", params.copy(), read(DEFAULT_MODEL / "build.json")["model_revision"],
            basename, ranking,
        )


def _display_value(spec, value, translate):
    if spec.choice_labels:
        return translate(spec.choice_labels[value])
    if spec.binary:
        return translate("Sì" if value else "No")
    return float(f"{value * spec.scale:g}")


def _controls(scenario, translate):
    """Use the same units and choice labels as the sidebar, retaining stable model keys."""
    if scenario.ranking:
        ranking = scenario.ranking
        for key, value in scenario.parameters.items():
            yield {"parameter": key, "label": translate(ranking.labels[key]),
                   "weight": ranking.raw_weights[key], "normalized": value}
        return
    for section, inputs in cfg.SECTIONS:
        for spec in inputs:
            if spec.name not in scenario.parameters:
                continue
            yield {
                "section": translate(section),
                "label": translate(spec.control_label or spec.label),
                "unit": translate(spec.unit) if spec.unit != "-" else None,
                "baseline": _display_value(spec, spec.default, translate),
                "value": _display_value(spec, scenario.parameters[spec.name], translate),
                "parameter": spec.name,
            }


def _manifest(scenario: Scenario, lang: str) -> dict:
    translate = catalog(lang).gettext
    metadata = {
        "schema": 1, "release": scenario.release, "data_release": scenario.data_release,
        "model": scenario.model, "model_revision": scenario.model_revision, "backend": scenario.backend,
        "parameters": scenario.parameters, "language": lang, "controls": list(_controls(scenario, translate)),
    }
    if scenario.simulated_at:
        metadata["simulated_at"] = scenario.simulated_at
    if scenario.ranking:
        metadata["mode"] = translate(scenario.ranking.mode)
    return metadata


def scenario_zip(frame: pd.DataFrame, scenario: Scenario, lang: str) -> bytes:
    csv = frame.to_csv(index=scenario.ranking is None).encode("utf-8")
    metadata = _manifest(scenario, lang)
    metadata["results"] = {
        "filename": scenario.basename + ".csv", "sha256": hashlib.sha256(csv).hexdigest(),
        "rows": len(frame), "variables": len(frame.columns),
    }
    if not scenario.ranking:
        metadata["results"]["years"] = [int(frame.index[0]), int(frame.index[-1])]
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(metadata["results"]["filename"], csv)
        archive.writestr("parametri.json", json.dumps(metadata, ensure_ascii=False, allow_nan=False, indent=2))
    return buf.getvalue()


class _ExcelFloat(float):
    """Keep the CSV's round-trip precision in numeric cells (XlsxWriter defaults to 16 digits)."""

    def __format__(self, spec):
        return repr(float(self))


def _cell(value):
    if isinstance(value, str):
        return value
    if math.isfinite(value):
        return _ExcelFloat(value)
    return None if math.isnan(value) else str(value)


def scenario_xlsx(frame: pd.DataFrame, scenario: Scenario, lang: str) -> bytes:
    """Write one variable per row. The live run exceeds Excel's 16,384-column limit."""
    translate = catalog(lang).gettext
    metadata = _manifest(scenario, lang)
    buf = BytesIO()
    options = {"constant_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
    with xlsxwriter.Workbook(buf, options) as book:
        results = book.add_worksheet(translate("Risultati"))
        inputs = book.add_worksheet(translate("Parametri"))
        header = book.add_format({"bold": True, "font_color": "white", "bg_color": "#183950",
                                  "valign": "vcenter", "align": "center"})
        label = book.add_format({"font_color": "#183950", "bg_color": "#EDF3F7",
                                 "text_wrap": True, "valign": "vcenter"})
        results.freeze_panes(1, 1)
        results.set_row(0, 26)
        if scenario.ranking:
            results.set_column(0, len(frame.columns) - 1, 24)
            results.set_column(0, 0, 10, label)
            results.autofilter(0, 0, len(frame), len(frame.columns) - 1)
            results.write_row(0, 0, frame.columns, header)
            for row, values in enumerate(frame.itertuples(index=False, name=None), 1):
                results.write_row(row, 0, map(_cell, values))
        else:
            results.set_column(0, 0, 64, label)
            results.set_column(1, len(frame), 19)
            results.write_row(0, 0, [translate("Variabile"), *map(int, frame.index)], header)
            results.autofilter(0, 0, len(frame.columns), len(frame))
            for row, (name, values) in enumerate(zip(frame.columns, frame.to_numpy().T), 1):
                if len(name) > 55:
                    results.set_row(row, 36)
                results.write_string(row, 0, name)
                results.write_row(row, 1, map(_cell, values.tolist()))

        inputs.hide_gridlines(2)
        inputs.freeze_panes(5, 0)
        for col, width in enumerate((38, 60, 19, 19, 20, 42, 25)):
            inputs.set_column(col, col, width)
        title = book.add_format({"bold": True, "font_size": 14, "font_color": "#183950"})
        inputs.set_row(0, 26)
        inputs.write(0, 0, translate("Pesi dei KPI" if scenario.ranking else "Parametri dello scenario"), title)
        source = f"SEneCa {metadata['release']} · {metadata['model']} ({metadata['backend']}) · {metadata['data_release']}"
        inputs.write(1, 0, source + (f" · {scenario.simulated_at}" if scenario.simulated_at else ""))
        inputs.write(2, 0, f"{metadata['model_revision']} · {metadata['language']}")
        inputs.set_row(4, 26)
        if scenario.ranking:
            inputs.write(3, 0, metadata["mode"])
            columns = ("Parametro", "Indicatore", "Peso scelto", "Peso normalizzato")
            inputs.write_row(4, 0, list(map(translate, columns)), header)
            for row, item in enumerate(metadata["controls"], 5):
                inputs.write_row(row, 0, [item["parameter"], item["label"], _cell(item["weight"]),
                                          _cell(item["normalized"])])
        else:
            _write_scenario_inputs(book, inputs, metadata, translate, label, header)
    return buf.getvalue()


def _write_scenario_inputs(book, inputs, metadata, translate, label, header):
    inputs.write(3, 0, translate("I valori evidenziati differiscono dallo scenario base."))
    columns = ("Sezione", "Parametro", "Base", "Scenario", "Unità", "Nome nel modello", "Valore nel modello")
    inputs.write_row(4, 0, list(map(translate, columns)), header)
    highlight = book.add_format({"bg_color": "#FFF0D9", "font_color": "#853F0D", "bold": True})
    controls = metadata["controls"]
    params = metadata["parameters"]
    for row, control in enumerate(controls, 5):
        key = control["parameter"]
        base, chosen = control["baseline"], control["value"]
        inputs.set_row(row, 19)
        inputs.write_row(row, 0, [control["section"], control["label"], base, chosen,
                                  control["unit"], key, _ExcelFloat(params[key])])
    inputs.conditional_format(5, 1, 4 + len(controls), 3, {
        "type": "formula", "criteria": "=$C6<>$D6", "format": highlight,
    })
    visible = {item["parameter"] for item in controls}
    technical = [key for key in params if key not in visible]
    for row, key in enumerate(technical, 5 + len(controls)):
        inputs.set_row(row, 19)
        inputs.write(row, 0, translate("Parametri tecnici"), label)
        inputs.write_string(row, 5, key)
        inputs.write_number(row, 6, _ExcelFloat(params[key]))
