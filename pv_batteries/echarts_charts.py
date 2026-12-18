"""Helper ECharts per grafici interattivi nelle pagine Streamlit."""
from __future__ import annotations

import importlib
import json
import math
from html import escape
from pathlib import Path
import re
from contextlib import nullcontext
from copy import deepcopy

import pandas as pd
import streamlit as st
from pv_batteries.i18n import tr, chart_text, chart_options, language

import ui_colors
importlib.reload(ui_colors)
from section_ui import chart_title, clean_base, elem_label, match_cols
from ui_colors import (
    BASE_GRAY, CHART_TEXT, data_color, line_color, palette_for,
)

_CHART_ACCESS = Path(__file__).with_name("chart_accessibility.js").read_text(encoding="utf-8")
_ECHARTS_CDN = "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"


def render_chart_header(title: str, unit: str, desc: str | None, suffix: str = "") -> None:
    """Titolo del grafico; la didascalia si stampa solo se aggiunge informazione."""
    st.markdown(f"**{chart_text(title)}** [{chart_text(unit)}]{suffix}")
    if desc:
        st.caption(tr(desc))


def _safe_dom_id(key: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", key)


def _chart_key(meta: dict) -> str:
    if meta.get("kind") in ("line_composite", "bar_grouped"):
        return meta["title"]
    return chart_title(meta)


def _to_float_list(values) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in values]


_BASE_LINE_STYLE = {"type": "dashed", "opacity": 0.75, "width": 2}
_BASE_ITEM_STYLE = {"opacity": 0.75}

def place_line_legend(options: dict) -> None:
    """Legenda sempre sotto, con spazio separato per asse x e zoom."""
    labels = [series["name"] for series in options["series"]]
    zoom = bool(options.get("dataZoom"))
    options["legend"] = {
        "show": len(labels) > 1,
        "top": "auto", "bottom": "9%" if zoom else 0,
        "left": 0, "right": 0,
        "type": "scroll",
        "data": labels,
    }
    # Esplicitare anche top azzera il vecchio layout durante le transizioni.
    options.setdefault("grid", {}).update(top=60, bottom="23%" if zoom else "15%")


def build_line_options(
    years: list[int | str],
    series: dict[str, list[float | None]],
    *,
    unit: str,
    series_order: list[str] | None = None,
    compare: dict[str, list[float | None]] | None = None,
    data_zoom: bool = False,
    area: bool = False,
    y_min: float | None = None,
) -> dict:
    """Opzioni ECharts multi-serie (smooth, legenda, toolbox)."""
    if series_order:
        legend = [label for label in series_order if label in series]
        legend.extend(label for label in series if label not in legend)
    else:
        legend = list(series.keys())

    echarts_series: list[dict] = []
    n = len(legend)
    for index, label in enumerate(legend):
        color = line_color(index, label, n=n)
        item: dict = {
            "name": label,
            "type": "line",
            "smooth": True,
            "lineStyle": {"color": color, "width": 2.5},
            "itemStyle": {"color": color},
            "data": series[label],
        }
        if area:
            item["areaStyle"] = {"opacity": 0.35}
        echarts_series.append(item)
        if compare and label in compare:
            echarts_series.append({
                "name": f"{label} (Base)",
                "type": "line",
                "smooth": True,
                "lineStyle": {**_BASE_LINE_STYLE, "color": color},
                "itemStyle": {**_BASE_ITEM_STYLE, "color": color},
                "data": compare[label],
            })

    options: dict = {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
                "magicType": {"type": ["line", "bar"]},
            }
        },
        "tooltip": {"trigger": "axis"},
        "xAxis": {
            "type": "category",
            "data": [str(y) for y in years],
            "axisLabel": {"margin": 10, "hideOverlap": True},
        },
        # Explicit nulls clear limits retained by ECharts during merged updates.
        "yAxis": {"type": "value", "name": unit, "min": y_min, "max": None},
        "series": echarts_series,
    }
    if data_zoom:
        options["dataZoom"] = [
            {"type": "inside", "xAxisIndex": 0},
            {
                "type": "slider",
                "xAxisIndex": 0,
                "bottom": "2%",
                "height": 22,
            },
        ]
    place_line_legend(options)
    return options


def build_share_options(
    years: list[int | str],
    series: dict[str, list[float | None]],
    *,
    series_order: list[str] | None = None,
    data_zoom: bool = False,
) -> dict:
    """One scenario's already-normalized shares as a 100% stacked area."""
    order = list(series_order or series)
    # BEV observations can be compared directly with the first area's boundary.
    if "BEV" in order:
        order = ["BEV", *(label for label in order if label != "BEV")]
    options = build_line_options(years, series, unit="%", series_order=order, y_min=0, data_zoom=data_zoom)
    options["yAxis"]["max"] = 100
    options["xAxis"]["boundaryGap"] = False
    options["toolbox"]["feature"].pop("magicType", None)
    for item in options["series"]:
        item.update(stack="shares", smooth=False, showSymbol=False,
                    areaStyle={"opacity": 0.9})
        item["lineStyle"]["width"] = 0.5
    return options


def pivot_to_stacked_series(
    pivot: pd.DataFrame,
) -> tuple[list[str], dict[str, list[float | None]]]:
    """Pivot (indice categorie, colonne serie) -> assi ECharts stacked bar."""
    categories = [str(i) for i in pivot.index.tolist()]
    series = {
        str(col): _to_float_list(pivot[col].tolist())
        for col in pivot.columns
    }
    return categories, series


def build_stacked_bar_options(
    categories: list[str],
    series: dict[str, list[float | None]],
    *,
    unit: str,
    series_order: list[str] | None = None,
) -> dict:
    """Barre impilate per supplier (profili mensili/orari)."""
    if series_order:
        legend = [label for label in series_order if label in series]
        legend.extend(label for label in series if label not in legend)
    else:
        legend = list(series.keys())

    echarts_series = [
        {
            "name": label,
            "type": "bar",
            "stack": "total",
            "emphasis": {"focus": "series"},
            "itemStyle": {"color": data_color(index, label, n=len(legend))},
            "data": series[label],
        }
        for index, label in enumerate(legend)
    ]

    legend_opts: dict = {"bottom": "2%", "data": legend}
    if len(legend) > 5:
        legend_opts["type"] = "scroll"

    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": legend_opts,
        "xAxis": {"type": "category", "data": categories},
        "yAxis": {"type": "value", "name": unit, "min": None, "max": None},
        "grid": {"bottom": "22%", "left": "12%", "right": "4%"},
        "series": echarts_series,
    }


def build_pie_options(
    categories: list[str],
    values: list[float | None],
    *,
    unit: str = "",
) -> dict:
    """Grafico a torta per ripartizione per categoria."""
    data = [
        {"name": cat, "value": val}
        for cat, val in zip(categories, values, strict=True)
        if val is not None and not pd.isna(val)
    ]
    colors = palette_for(len(data))
    for i, item in enumerate(data):
        item["itemStyle"] = {"color": colors[i % len(colors)]}
    y_name = unit or "Valore"
    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {"bottom": 0, "type": "scroll" if len(data) > 6 else "plain"},
        "series": [{
            "name": y_name,
            "type": "pie",
            "radius": "65%",
            "center": ["50%", "45%"],
            "data": data,
            "emphasis": {
                "itemStyle": {"shadowBlur": 10, "shadowOffsetX": 0},
            },
        }],
    }


def build_radar_options(
    labels: list[str],
    values: list[float | None],
    base_values: list[float | None],
    *,
    series_label: str = "Scenario selezionato",
    base_label: str = "Scenario Base (100%)",
) -> dict:
    """Radar con assi in % rispetto al Base (Base = poligono regolare a 100)."""
    pcts: list[float | None] = []
    for val, base in zip(values, base_values, strict=True):
        if val is None or base in (None, 0) or pd.isna(val) or pd.isna(base):
            pcts.append(None)
        else:
            pcts.append(round(val / base * 100.0, 1))

    finite = [p for p in pcts if p is not None]
    upper = max(120.0, max(finite) * 1.1) if finite else 120.0
    axis_max = float(int(upper / 10) * 10 + 10)
    axis_min = min(0., math.floor(min(finite, default=0.) / 10.) * 10.)

    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0, "data": [series_label, base_label]},
        "radar": {
            "indicator": [
                {"name": label, "min": axis_min, "max": axis_max} for label in labels
            ],
            "radius": "62%",
            "center": ["50%", "48%"],
            "axisName": {"fontSize": 11},
            "splitArea": {"areaStyle": {"opacity": 0.05}},
        },
        "series": [{
            "type": "radar",
            "data": [
                {
                    "value": pcts,
                    "name": series_label,
                    "lineStyle": {"color": data_color(0), "width": 2.5},
                    "itemStyle": {"color": data_color(0)},
                    "areaStyle": {"opacity": 0.25},
                },
                {
                    "value": [100.0] * len(labels),
                    "name": base_label,
                    "lineStyle": {**_BASE_LINE_STYLE, "color": BASE_GRAY},
                    "itemStyle": {**_BASE_ITEM_STYLE, "color": BASE_GRAY},
                },
            ],
        }],
    }


def build_boxplot_options(
    categories: list[str],
    boxes: list[list[float]],
    *,
    unit: str = "",
    y_min: float | None = 0.0,
    y_max: float | None = 1.0,
    outliers: list[list[float]] | None = None,
) -> dict:
    """Boxplot per categoria: ogni box è [min, Q1, mediana, Q3, max]."""
    series: list[dict] = [{
        "id": "policy-mix-boxplot",
        "name": "Distribuzione",
        "type": "boxplot",
        "itemStyle": {"color": data_color(1), "borderColor": data_color(0)},
        "data": [
            {"name": category, "value": box}
            for category, box in zip(categories, boxes, strict=True)
        ],
    }, {
        "id": "policy-mix-outliers",
        "name": "Outlier",
        "type": "scatter",
        "itemStyle": {"color": data_color(2)},
        "data": [[value, index] for index, value in (outliers or [])],
        "symbolSize": 6,
        "animationDurationUpdate": 0,
    }]
    y_axis: dict = {"type": "value", "name": unit, "scale": False}
    if y_min is not None:
        y_axis["min"] = y_min
    if y_max is not None:
        y_axis["max"] = y_max
    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "item"},
        "legend": {"show": bool(outliers), "bottom": 0},
        "xAxis": {**y_axis, "nameLocation": "middle", "nameGap": 28},
        "yAxis": {
            "type": "category", "data": categories, "inverse": True,
            "axisLabel": {"interval": 0, "width": 150, "overflow": "break"},
        },
        "grid": {"bottom": 65, "left": 8, "right": 20, "top": 45, "containLabel": True},
        "series": series,
    }


def build_multi_radar_options(
    labels: list[str],
    series: dict[str, list[float | None]],
    *,
    axis_max: float = 1.0,
    series_order: list[str] | None = None,
) -> dict:
    """Radar multi-serie con assi su una scala comune (es. KPI 0–1)."""
    if series_order:
        names = [name for name in series_order if name in series]
        names.extend(name for name in series if name not in names)
    else:
        names = list(series.keys())

    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "item"},
        "legend": {
            "bottom": 0,
            "type": "scroll" if len(names) > 5 else "plain",
            "data": names,
        },
        "radar": {
            "indicator": [
                {"name": label, "min": 0, "max": axis_max} for label in labels
            ],
            "radius": "58%",
            "center": ["50%", "46%"],
            "axisName": {"fontSize": 11},
            "splitArea": {"areaStyle": {"opacity": 0.05}},
        },
        "series": [{
            "type": "radar",
            "data": [
                {
                    "value": [
                        None if v is None or pd.isna(v) else round(float(v), 3)
                        for v in series[name]
                    ],
                    "name": name,
                    "lineStyle": {"color": line_color(index, name, n=len(names)), "width": 2},
                    "itemStyle": {"color": line_color(index, name, n=len(names))},
                    "areaStyle": {"opacity": 0.12},
                }
                for index, name in enumerate(names)
            ],
        }],
    }


def _transition_compatible(previous: dict, current: dict) -> bool:
    """Animate values only when both plots describe the same series and axes."""
    old_series = previous.get("series", [])
    new_series = current.get("series", [])
    if len(old_series) != len(new_series):
        return False
    for old, new in zip(old_series, new_series, strict=True):
        if (old.get("id", old.get("name")), old.get("type")) != (
            new.get("id", new.get("name")), new.get("type")
        ):
            return False
        if old.get("stack") != new.get("stack") or ("areaStyle" in old) != ("areaStyle" in new):
            return False
        if old.get("type") == "pie":
            if [item.get("name") for item in old.get("data", [])] != [
                item.get("name") for item in new.get("data", [])
            ]:
                return False
        if old.get("type") == "radar":
            if [item.get("name") for item in old.get("data", [])] != [
                item.get("name") for item in new.get("data", [])
            ]:
                return False

    for axis_name in ("xAxis", "yAxis"):
        old_axes = previous.get(axis_name, [])
        new_axes = current.get(axis_name, [])
        old_axes = old_axes if isinstance(old_axes, list) else [old_axes]
        new_axes = new_axes if isinstance(new_axes, list) else [new_axes]
        if len(old_axes) != len(new_axes):
            return False
        for old, new in zip(old_axes, new_axes, strict=True):
            if any(old.get(field) != new.get(field) for field in ("type", "name", "min", "max")):
                return False
            if old.get("type") == "category" and old.get("data") != new.get("data"):
                return False

    old_radar = previous.get("radar", {})
    new_radar = current.get("radar", {})
    if [item.get("name") for item in old_radar.get("indicator", [])] != [
        item.get("name") for item in new_radar.get("indicator", [])
    ]:
        return False
    return True


def _categorical_count(options: dict) -> int:
    """Numero di categorie colorate: fette della torta, altrimenti serie."""
    series = options.get("series") or []
    if len(series) == 1 and series[0].get("type") == "pie":
        return len(series[0].get("data") or [])
    return len(series)


def render_echarts(
    options: dict, *, chart_key: str, title: str = "", height: int = 400, tooltip_decimals: int = 2,
) -> None:
    """Renderizza ECharts in iframe, animando solo se assi e serie coincidono."""
    x_axis = options.get("xAxis")
    monthly = isinstance(x_axis, dict) and x_axis.get("data") == [f"M{i}" for i in range(1, 13)]
    options = chart_options(options)
    options.setdefault("color", list(palette_for(_categorical_count(options))))
    options.setdefault("backgroundColor", "#FFFFFF")
    options.setdefault("textStyle", {"color": CHART_TEXT})
    options.setdefault("animationDuration", 0)
    options.setdefault("animationDurationUpdate", 450)
    options.setdefault("animationEasingUpdate", "cubicOut")
    state_key = f"_echarts_previous_{chart_key}"
    previous = st.session_state.get(state_key)
    options_json = json.dumps(options)
    previous_options = (
        previous if json.dumps(previous) != options_json
        and _transition_compatible(previous, options)
        else None
    ) if previous is not None else None
    st.session_state[state_key] = options
    label = chart_text(title or chart_key)
    dom_id = "plot_" + _safe_dom_id(chart_key)
    # Labels are data even if a future translation includes a closing script tag.
    options_json = options_json.replace("<", r"\u003c")
    previous_options_json = json.dumps(previous_options).replace("<", r"\u003c")
    html = f"""<!DOCTYPE html>
<html lang="{language()}">
<head>
  <title>{escape(label)}</title>
  <meta charset="utf-8">
  <script src="{_ECHARTS_CDN}" defer></script>
  <style>
    html, body {{ margin: 0; padding: 0; overflow: hidden; background: #FFFFFF; }}
    [hidden] {{ display: none !important; }}
    body {{ color: #1F2937; font: 14px/1.4 system-ui, sans-serif; --action: 36px; }}
    #{dom_id} {{ width: 100%; height: {height}px; }}
    #values {{ overflow: auto; height: calc({height}px - var(--action)); margin-top: var(--action); }}
    button[hidden] ~ #values {{ height: {height}px; margin: 0; }}
    table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
    th, td {{ text-align: right; padding: .4rem .5rem; border-bottom: 1px solid #D9DEE8; }}
    th:first-child {{ text-align: left; padding-right: .25rem; }}
    thead th {{
      position: sticky; top: 0; background: #F4F5F8;
      padding-block: .5rem; text-wrap: balance;
    }}
    button {{
      position: absolute; top: 0; right: 0; z-index: 1;
      display: flex; align-items: center; justify-content: center; gap: 6px;
      min-width: var(--action); height: var(--action); padding: 0 8px;
      color: #536075; border: 0; border-radius: 6px; background: transparent;
      cursor: pointer; font: inherit; font-weight: 500;
    }}
    button svg {{ width: 20px; height: 20px; fill: none; stroke: currentColor;
                  stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }}
    button[aria-expanded=false] .plot-icon, button[aria-expanded=true] .table-icon,
    button span {{ display: none; }}
    button:is(:hover, :focus-visible) {{ background: #EFF4FA; color: #154EB1; }}
    @media (hover: hover) and (pointer: fine) {{
      button:is(:hover, :focus-visible)::after {{
        position: absolute; top: 100%; right: 0; pointer-events: none;
        content: attr(aria-label); white-space: nowrap; padding: 5px 9px;
        border-radius: 4px; background: #263046; color: white; font: 12px/1.4 system-ui, sans-serif;
      }}
      button[aria-expanded=true]::after {{ top: auto; right: 100%; }}
    }}
    /* A narrow iframe can also be a chart in a multi-column desktop layout. */
    @media (pointer: coarse), (hover: none) {{
      body {{ --action: 44px; }}
      button {{ padding: 0 11px; background: #F0F3F7; color: #38475C; }}
      button span {{ display: inline; }}
    }}
    :focus-visible {{ outline: 2px solid #0D4CF6; outline-offset: -2px; }}
  </style>
</head>
<body>
  <button type="button" aria-controls="values" aria-expanded="false" hidden
          aria-label="{escape(tr("Mostra i dati del grafico"))}">
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <g class="table-icon"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10H21M3 15H21M10 10V20"/></g>
      <path class="plot-icon" d="M3 3V21H21M6 15L11 10L15 13L21 6"/>
    </svg>
    <span>{escape(tr("Tabella"))}</span>
  </button>
  <div id="{dom_id}" role="img" aria-label="{escape(label)}"></div>
  <div id="values" role="region" tabindex="0" aria-label="{escape(label)}" hidden>
    <table aria-label="{escape(label)}"></table>
  </div>
  <script>
    const el = document.getElementById({json.dumps(dom_id)});
    if (window.frameElement) window.frameElement.title = document.title;
    const options = {options_json};
    const previousOptions = {previous_options_json};
    const tooltipDecimals = {tooltip_decimals};
    const monthly = {json.dumps(monthly)};
    const tableLabels = {json.dumps([tr("Mostra il grafico"), tr("Grafico"), tr("Valore"), tr("Indicatore"), tr("Estremi"), tr("Mediana"), tr("Anno")])};
    {_CHART_ACCESS}
    // The data and table controls are ready even while the deferred library loads.
    toggle.hidden = false;
    document.addEventListener('DOMContentLoaded', initChart);
  function initChart() {{
    if (!window.echarts) {{
      populate();
      tablePanel.hidden = false;
      el.hidden = true;
      toggle.hidden = true;
      return;
    }}
    // ECharts needs a visible container. Keep an already opened table in place.
    if (el.hidden) {{
      toggle.addEventListener("click", initChart, {{once: true}});
      return;
    }}
    const chart = echarts.init(el);
    options.tooltip = Object.assign({{ trigger: "axis" }}, options.tooltip || {{}}, {{
      valueFormatter: function(value) {{
        if (value == null || value === "" || (typeof value === "number" && isNaN(value))) {{
          return "-";
        }}
        const n = Number(value);
        return Number.isFinite(n) ? n.toFixed(tooltipDecimals) : String(value);
      }},
    }});
    if (previousOptions && !matchMedia("(prefers-reduced-motion: reduce)").matches) {{
      // A Streamlit rerun creates a new iframe. Restore the last visible
      // values first, then animate only the update.
      previousOptions.animation = false;
      chart.setOption(previousOptions);
      requestAnimationFrame(() => requestAnimationFrame(() => {{
        options.animation = true;
        chart.setOption(options);
        fitChart();
      }}));
    }} else {{
      options.animation = false;
      chart.setOption(options);
    }}
    function fitChart() {{
      const width = el.clientWidth;
      if (!width) return;
      const layout = {{ tooltip: {{confine: true}}, toolbox: toolboxLayout(width) }};
      if (options.radar) {{
        const labelWidth = Math.min(135, Math.max(75, width * 0.23));
        const topSpace = width < 500 ? {height} * 0.46 - toggle.offsetHeight - 40 : Infinity;
        const radius = Math.max(45, Math.min({height} * 0.28, width / 2 - labelWidth - 18, topSpace));
        // Radar ignores axisLabel. Wrap long indicator names in the plot only.
        const ruler = document.createElement('canvas').getContext('2d');
        ruler.font = '11px sans-serif';
        const formatter = name => {{
          if (width >= 500) return name;
          const [first, ...words] = name.split(/\\s+/);
          const lines = [first];
          for (const word of words) {{
            const phrase = lines.at(-1) + ' ' + word;
            if (ruler.measureText(phrase).width <= labelWidth) lines[lines.length - 1] = phrase;
            else lines.push(word);
          }}
          return lines.join('\\n');
        }};
        layout.radar = {{radius, axisName: {{formatter, fontSize: 11}}}};
        layout.legend = {{type: options.series[0].data.length === 2 ? 'plain' : 'scroll',
          top: 'auto', left: 0, right: 0, bottom: 0}};
      }} else if (options.series?.[0]?.type === 'pie') {{
        layout.legend = {{type: 'scroll', top: 'auto', left: 0, right: 0, bottom: 0}};
        layout.series = [{{radius: width < 500 ? '48%' : '60%',
          label: {{alignTo: 'edge', edgeDistance: 8, width: Math.min(140, width * 0.24), overflow: 'break'}},
          labelLayout: {{hideOverlap: true}}}}];
      }} else if (options.grid) {{
        layout.grid = {{containLabel: true, left: 8, right: 20}};
        const minimumTop = toggle.offsetHeight + (options.yAxis?.type === 'category' ? 8 : 32);
        layout.grid.top = Math.max(minimumTop, Number(options.grid.top) || 0);
        if (options.yAxis && options.yAxis.type === 'category') {{
          layout.yAxis = {{axisLabel: {{width: Math.min(170, width * 0.34), overflow: 'break', interval: 0}}}};
        }}
        const categories = options.xAxis?.data;
        if (monthly) {{
          // Shorten only the axis. Keep full names in the tooltip and data table.
          const short = new Intl.DateTimeFormat(document.documentElement.lang, {{month: 'short'}});
          layout.xAxis = {{axisLabel: {{interval: 0, fontSize: 11, rotate: width < 450 ? 55 : 0,
            formatter: (label, i) => width >= 900 ? label : short.format(new Date(2000, i, 1))
          }}}};
        }} else if (options.xAxis?.type === 'category' && categories?.length <= 12 &&
            categories.some(value => !/^\\d{{4}}$/.test(String(value)))) {{
          layout.xAxis = {{axisLabel: {{interval: 0, overflow: 'break',
            width: Math.max(40, (width - 100) / categories.length - 6), fontSize: 11}}}};
        }}
        if (options.legend) {{
          const names = options.legend.data || options.series.map(s => s.name);
          const wrap = options.legend.show !== false && names.length >= 2 && names.length <= 4;
          layout.legend = {{type: wrap ? 'plain' : 'scroll', top: 'auto',
            bottom: options.legend.bottom ?? 0, left: 0, right: 0}};
          if (wrap) {{
            const zoom = options.dataZoom ? 40 : 0;
            const minSpace = typeof options.grid.bottom === "number" ? options.grid.bottom : 60 + zoom;
            const ruler = document.createElement('canvas').getContext('2d');
            ruler.font = '12px sans-serif';
            let rows = 1, used = 0;
            for (const name of names) {{
              const item = Math.ceil(ruler.measureText(name).width) + 43;
              if (used && used + item > width - 10) {{ rows++; used = 0; }}
              used += item;
            }}
            layout.grid.bottom = Math.max(minSpace, 22 + zoom + rows * 26);
            layout.legend.textStyle = {{width: Math.max(100, width - 62), overflow: 'break'}};
          }} else {{
            layout.grid.bottom = options.grid.bottom;
          }}
        }}
      }}
      chart.resize();
      chart.setOption(layout);
    }}
    fitChart();
    // Restore resets ECharts to its original options, including toolbox offsets.
    chart.on('restore', () => requestAnimationFrame(fitChart));
    const resize = new ResizeObserver(fitChart);
    resize.observe(el);
    resize.observe(toggle);
  }}
  </script>
</body>
</html>"""
    st.iframe(html, height=height, tab_index=0)


def _series_from_line(df: pd.DataFrame, meta: dict) -> dict[str, list[float | None]]:
    base = meta["base"]
    type_order = meta.get("type_order") or meta.get("district_order")
    scale = meta.get("scale", 1.0)
    cols = match_cols(df, base)
    if not cols:
        return {}
    if type_order:
        rank = {label: i for i, label in enumerate(type_order)}
        cols = sorted(cols, key=lambda c: rank.get(elem_label(c, base), len(type_order)))
    return {
        elem_label(c, base): _to_float_list((df[c] * scale).tolist())
        for c in cols
    }


def _series_from_composite(df: pd.DataFrame, meta: dict) -> dict[str, list[float | None]]:
    series: dict[str, list[float | None]] = {}
    for spec in meta["series"]:
        cols = []
        for base in spec["bases"]:
            cols.extend(match_cols(df, base))
        if cols:
            series[spec["label"]] = _to_float_list(df[cols].sum(axis=1, min_count=len(cols)).tolist())
    return series


def _render_echarts_series(
    df: pd.DataFrame,
    meta: dict,
    series: dict[str, list[float | None]],
    *,
    title: str,
    chart_key: str | None = None,
    df_base: pd.DataFrame | None = None,
    compare_fn=None,
) -> None:
    if not series:
        st.info(tr("Nessun dato per '{title}'.", title=chart_text(title)))
        return
    from chart_views import (add_historical_options, historical_series,
                             temporal_controls, transform_series, composition_controls, composition_series)
    key = chart_key or _chart_key(meta)
    frame = pd.DataFrame(series, index=df.index.astype(int)).sort_index()
    start = meta.get("start_year", int(frame.index.min()))
    frame = frame.loc[frame.index >= start]
    relative = composition_controls(meta, key)
    mode, unit, note = temporal_controls(meta, key, start)
    frame = transform_series(frame, meta.get("time_basis"), mode)
    if relative:
        frame = composition_series(frame, meta)
        unit = "%"
    years = [int(y) for y in frame.index]
    series = {c: _to_float_list(frame[c]) for c in frame}
    series_order = meta.get("type_order")
    if meta.get("kind") == "line_composite":
        series_order = [spec["label"] for spec in meta["series"]]
    if relative and meta.get("relative_components"):
        series_order = meta["relative_components"]
    compare_raw = compare_fn(df_base, meta) if df_base is not None and compare_fn else None
    compare = None
    if compare_raw:
        base_frame = pd.DataFrame(compare_raw, index=df_base.index.astype(int)).sort_index()
        base_frame = base_frame.loc[base_frame.index >= start]
        base_frame = transform_series(base_frame, meta.get("time_basis"), mode).reindex(years)
        if relative:
            base_frame = composition_series(base_frame, meta)
        compare = {c: _to_float_list(base_frame[c]) for c in base_frame if c in series}
    if relative:
        options = build_share_options(years, series, series_order=series_order)
        # Two independent 100% areas avoid adding the baseline to the selected
        # scenario or overlaying opaque areas with ambiguous boundaries.
        base_options = build_share_options(years, compare, series_order=series_order) if compare else None
    else:
        options = build_line_options(
            years, series, unit=unit, series_order=series_order,
            compare=compare, y_min=meta.get("y_min"),
        )
        base_options = None
    # Reserve the chart before its optional history controls so adjacent charts
    # stay aligned, including when the history notes become visible on a rerun.
    chart_slot = st.container() if meta.get("history_position") == "bottom" else nullcontext()
    if source := meta.get("history"):
        history_unavailable = relative and source == "pv_production"
        show_history = st.checkbox(tr("Mostra dati storici di calibrazione"), key=f"{key}_history", disabled=history_unavailable)
        if history_unavailable:
            st.caption(tr("Lo storico della produzione PV è disponibile nella vista assoluta. Mancano le serie osservate separate di autoconsumo e immissione in rete per calcolarne le quote."))
        if show_history and not history_unavailable:
            historical = historical_series(source, relative=relative)
            historical = historical.loc[historical.index >= start]
            if not historical.empty:
                st.caption(tr("Dati disponibili: {start}–{end}.", start=historical.index.min(), end=historical.index.max()))
            historical = transform_series(historical, meta.get("time_basis"), mode).reindex(years)
            net = meta.get("time_basis") == "stock" and mode == "annual"
            add_historical_options(options, historical, net_change=net)
            if base_options is not None:
                add_historical_options(base_options, historical, net_change=net)
            st.caption(tr(meta["history_note"]))
            if net:
                st.caption(tr("Per lo storico, la differenza fra anni misura l’incremento netto "
                           "di potenza; non separa installazioni e dismissioni."))
    suffix = " — cumulato" if mode == "cumulative" else (
        " — " + meta.get("annual_label", "variazione annua").lower()
        if mode == "annual" else "")
    display_title = meta.get("cumulative_title", title + suffix) if mode == "cumulative" else title + suffix
    with chart_slot:
        render_chart_header(display_title, unit, None)
        if note:
            st.caption(tr(note))
        if base_options is not None:
            st.caption(tr("Scenario selezionato"))
        render_echarts(
            options, title=display_title,
            chart_key=chart_key or _chart_key(meta),
            height=meta.get("height", 400),
            tooltip_decimals=meta.get("tooltip_decimals", 2),
        )
        if base_options is not None:
            st.caption(tr("Scenario Base"))
            render_echarts(
                base_options, title=chart_text(display_title) + " — " + tr("Scenario Base"), chart_key=f"{key}_relative_base",
                height=meta.get("height", 400),
                tooltip_decimals=meta.get("tooltip_decimals", 2),
            )
        if desc := meta.get("desc"):
            st.caption(tr(desc))


def render_echarts_line(
    df: pd.DataFrame,
    meta: dict,
    *,
    chart_key: str | None = None,
    df_base: pd.DataFrame | None = None,
) -> None:
    """Line plot ECharts da variabile Vensim (colonne wide)."""
    title = chart_title(meta)
    _render_echarts_series(
        df,
        meta,
        _series_from_line(df, meta),
        title=title,
        chart_key=chart_key,
        df_base=df_base,
        compare_fn=_series_from_line,
    )


def render_echarts_line_composite(
    df: pd.DataFrame,
    meta: dict,
    *,
    chart_key: str | None = None,
    df_base: pd.DataFrame | None = None,
) -> None:
    """Line plot ECharts da piu' serie aggregate (line_composite)."""
    title = meta.get("title", meta.get("desc", "Composite"))
    _render_echarts_series(
        df,
        meta,
        _series_from_composite(df, meta),
        title=title,
        chart_key=chart_key,
        df_base=df_base,
        compare_fn=_series_from_composite,
    )


_SHARE_SC_LABEL = "Autoconsumo / domanda (%)"
_SHARE_PROD_LABEL = "Produzione / domanda (%)"
_DEMAND_LABEL = "Domanda"
_SC_LABEL = "Autoconsumo (SC)"
_PROD_LABEL = "Produzione PV"


def _demand_share_series(
    series: dict[str, list[float | None]],
) -> dict[str, list[float | None]]:
    """Quote percentuali SC/domanda e Produzione/domanda per distretto."""
    demand = series.get(_DEMAND_LABEL)
    if not demand:
        return {}
    shares: dict[str, list[float | None]] = {}
    pairs = (
        (_SHARE_SC_LABEL, _SC_LABEL),
        (_SHARE_PROD_LABEL, _PROD_LABEL),
    )
    for share_label, num_label in pairs:
        numer = series.get(num_label)
        if not numer:
            continue
        shares[share_label] = [
            None if d in (None, 0) or n is None else 100.0 * n / d
            for n, d in zip(numer, demand, strict=True)
        ]
    return shares


def build_district_combo_options(
    districts: list[str],
    bar_series: dict[str, list[float | None]],
    share_series: dict[str, list[float | None]],
    *,
    unit: str,
    bar_order: list[str],
    compare_bar: dict[str, list[float | None]] | None = None,
    compare_share: dict[str, list[float | None]] | None = None,
) -> dict:
    """Combo barre GWh + linee % su asse Y destro."""
    bar_legend = [label for label in bar_order if label in bar_series]
    share_legend = [_SHARE_SC_LABEL, _SHARE_PROD_LABEL]
    share_legend = [label for label in share_legend if label in share_series]

    share_values = [
        v for vals in share_series.values() for v in vals if v is not None
    ]
    if compare_share:
        share_values.extend(
            v for vals in compare_share.values() for v in vals if v is not None
        )
    right_yaxis: dict = {
        "type": "value",
        "name": "%",
        "min": 0,
        "axisLabel": {"formatter": "{value}%"},
    }
    if share_values and max(share_values) <= 100:
        right_yaxis["max"] = 100

    n_combo = len(bar_legend) + len(share_legend)
    echarts_series: list[dict] = []
    for index, label in enumerate(bar_legend):
        echarts_series.append({
            "name": label,
            "type": "bar",
            "yAxisIndex": 0,
            "itemStyle": {"color": data_color(index, label, n=n_combo)},
            "data": bar_series[label],
        })
    for index, label in enumerate(bar_legend):
        if compare_bar and label in compare_bar:
            color = line_color(index, label, n=n_combo)
            echarts_series.append({
                "name": f"{label} (Base)",
                "type": "line",
                "yAxisIndex": 0,
                "smooth": True,
                "lineStyle": {**_BASE_LINE_STYLE, "color": color},
                "itemStyle": {**_BASE_ITEM_STYLE, "color": color},
                "data": compare_bar[label],
            })
    for index, label in enumerate(share_legend):
        color = line_color(index + len(bar_legend), label, n=n_combo)
        echarts_series.append({
            "name": label,
            "type": "line",
            "yAxisIndex": 1,
            "smooth": True,
            "lineStyle": {"color": color, "width": 2.5},
            "itemStyle": {"color": color},
            "data": share_series[label],
        })
    for index, label in enumerate(share_legend):
        if compare_share and label in compare_share:
            color = line_color(index + len(bar_legend), label, n=n_combo)
            echarts_series.append({
                "name": f"{label} (Base)",
                "type": "line",
                "yAxisIndex": 1,
                "smooth": True,
                "lineStyle": {**_BASE_LINE_STYLE, "color": color},
                "itemStyle": {**_BASE_ITEM_STYLE, "color": color},
                "data": compare_share[label],
            })

    legend = [s["name"] for s in echarts_series]
    grid_bottom = "18%" if (compare_bar or compare_share) else "15%"

    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"bottom": 0, "data": legend},
        "xAxis": {"type": "category", "data": districts},
        "yAxis": [
            {"type": "value", "name": unit},
            right_yaxis,
        ],
        "grid": {"bottom": grid_bottom},
        "series": echarts_series,
    }


def build_category_bar_options(
    categories: list[str],
    values: list[float | None],
    *,
    unit: str,
    series_label: str,
    y_min: float | None = 0,
    y_max: float | None = None,
    compare_values: list[float | None] | None = None,
) -> dict:
    """Barre verticali a singola serie per categorie (distretti, tipi, ...)."""
    yaxis: dict = {"type": "value", "name": unit}
    if y_min is not None:
        yaxis["min"] = y_min
    if y_max is not None:
        yaxis["max"] = y_max
    if unit == "%":
        yaxis["axisLabel"] = {"formatter": "{value}%"}

    echarts_series: list[dict] = [
        {"name": series_label, "type": "bar", "itemStyle": {"color": data_color(0)},
         "data": values},
    ]
    if compare_values is not None:
        echarts_series.append({
            "name": "Base", "type": "bar", "itemStyle": {"color": BASE_GRAY},
            "data": compare_values,
        })

    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"bottom": 0, "data": [s["name"] for s in echarts_series]} if compare_values else {"show": False},
        "xAxis": {"type": "category", "data": categories},
        "yAxis": yaxis,
        "grid": {"bottom": "12%" if compare_values else "8%"},
        "series": echarts_series,
    }


def _sort_cols_by_order(
    cols: list[str], base: str, order: list[str] | None
) -> list[str]:
    if not order:
        return cols
    rank = {label: i for i, label in enumerate(order)}
    return sorted(cols, key=lambda c: rank.get(elem_label(c, base), len(order)))


def _category_values_from_bar(
    df: pd.DataFrame, meta: dict
) -> tuple[list[str], list[float | None]]:
    base = meta["base"]
    year = meta.get("year", 2050)
    scale = meta.get("scale", 1.0)
    cols = match_cols(df, base)
    if not cols or year not in df.index:
        return [], []
    order = meta.get("district_order") or meta.get("type_order")
    cols = _sort_cols_by_order(cols, base, order)
    categories = [elem_label(c, base) for c in cols]
    values = [
        None if pd.isna(df.loc[year, c]) else float(df.loc[year, c] * scale)
        for c in cols
    ]
    return categories, values


def render_echarts_bar_category(
    df: pd.DataFrame,
    meta: dict,
    *,
    chart_key: str | None = None,
    df_base: pd.DataFrame | None = None,
) -> None:
    """Barre ECharts per variabile wide a categorie (2050)."""
    title = chart_title(meta)
    year = meta.get("year", 2050)
    categories, values = _category_values_from_bar(df, meta)
    if not categories:
        st.info(tr("Nessun dato {year} per '{title}'.", year=year, title=chart_text(title)))
        return
    compare_values = None
    if df_base is not None:
        _, compare_values = _category_values_from_bar(df_base, meta)
    options = build_category_bar_options(
        categories,
        values,
        unit=meta["unit"],
        series_label=title,
        y_max=meta.get("y_max"),
        compare_values=compare_values,
    )
    render_chart_header(title, meta["unit"], None, " — " + tr("al {year}", year=year))
    render_echarts(
        options, title=title,
        chart_key=chart_key or _chart_key(meta),
        height=meta.get("height", 400),
        tooltip_decimals=meta.get("tooltip_decimals", 2),
    )
    if desc := meta.get("desc"):
        st.caption(tr(desc))


def build_grouped_bar_options(
    districts: list[str],
    series: dict[str, list[float | None]],
    *,
    unit: str,
    series_order: list[str],
) -> dict:
    """Barre raggruppate per distretto (ECharts)."""
    legend = [label for label in series_order if label in series]
    legend.extend(label for label in series if label not in legend)
    echarts_series = [
        {"name": label, "type": "bar", "itemStyle": {"color": data_color(index, label, n=len(legend))},
         "data": series[label]}
        for index, label in enumerate(legend)
    ]
    return {
        "toolbox": {
            "feature": {
                "saveAsImage": {},
                "restore": {},
            }
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"bottom": 0, "data": legend},
        "xAxis": {"type": "category", "data": districts},
        "yAxis": {"type": "value", "name": unit},
        "grid": {"bottom": "12%"},
        "series": echarts_series,
    }


def _values_by_district(
    df: pd.DataFrame,
    base: str,
    year: int,
    district_order: list[str],
    scale: float = 1.0,
) -> dict[str, float | None]:
    cols = match_cols(df, base)
    if not cols or year not in df.index:
        return {}
    by_label = {
        elem_label(c, base): df.loc[year, c] * scale for c in cols
    }
    rank = {d: i for i, d in enumerate(district_order)}
    ordered = sorted(by_label.keys(), key=lambda d: rank.get(d, len(district_order)))
    return {
        d: (None if pd.isna(by_label[d]) else float(by_label[d]))
        for d in ordered
    }


def _series_from_bar_grouped(
    df: pd.DataFrame, meta: dict
) -> tuple[list[str], dict[str, list[float | None]]]:
    year = meta.get("year", 2050)
    district_order = meta.get("district_order", [])
    districts: list[str] = []
    series: dict[str, list[float | None]] = {}
    for spec in meta["series"]:
        values = _values_by_district(
            df,
            spec["base"],
            year,
            district_order,
            spec.get("scale", 1.0),
        )
        if not values:
            continue
        if not districts:
            districts = list(values.keys())
        series[spec["label"]] = list(values.values())
    return districts, series


def render_echarts_bar_grouped(
    df: pd.DataFrame,
    meta: dict,
    *,
    chart_key: str | None = None,
    df_base: pd.DataFrame | None = None,
) -> None:
    """Combo ECharts: barre GWh + linee % domanda per distretto."""
    title = chart_title(meta)
    districts, series = _series_from_bar_grouped(df, meta)
    if not districts or not series:
        st.info(tr("Nessun dato per '{title}'.", title=chart_text(title)))
        return
    bar_order = [spec["label"] for spec in meta["series"]]
    share_series = _demand_share_series(series)
    compare_bar = None
    compare_share = None
    if df_base is not None:
        _, base_series = _series_from_bar_grouped(df_base, meta)
        if base_series:
            compare_bar = base_series
            compare_share = _demand_share_series(base_series)
    options = build_district_combo_options(
        districts,
        series,
        share_series,
        unit=meta["unit"],
        bar_order=bar_order,
        compare_bar=compare_bar,
        compare_share=compare_share,
    )
    render_chart_header(
        title, meta["unit"], None, " — " + tr("al {year}", year=meta.get('year', 2050)))
    render_echarts(
        options, title=title,
        chart_key=chart_key or _chart_key(meta),
        height=meta.get("height", 450),
        tooltip_decimals=meta.get("tooltip_decimals", 2),
    )
    if desc := meta.get("desc"):
        st.caption(tr(desc))
