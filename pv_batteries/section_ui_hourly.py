"""Rendering stacked bar orari per la sezione Elettricità."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from pv_batteries.responsive import wrapping_columns
from pv_batteries.i18n import tr, display_frame
from chart_views import composition_controls, relative_series

from echarts_charts import (
    _to_float_list,
    build_line_options,
    build_share_options,
    build_stacked_bar_options,
    pivot_to_stacked_series,
    render_echarts,
)
from section_store_hourly import (
    aggregate_annual_supplier,
    aggregate_monthly_supplier,
    hourly_snapshot,
)
from section_ui import (
    fmt_metric_value,
    metric_delta_vs_base,
    render_kpi_radar,
    render_section_nav,
    render_section_picker,
)
from ui_colors import data_color, line_color

ELEC_SECTION_KEY = "elec_section"


def _label_supplier_frame(df: pd.DataFrame, cfg) -> pd.DataFrame:
    """Rinomina le colonne-supplier con le etichette italiane della config."""
    labels = getattr(cfg, "SUPPLIER_LABELS", None)
    if df.empty or not labels:
        return df
    return df.rename(columns=lambda c: labels.get(str(c), str(c)))

VIEW_ANNUAL = "Totale annuo"
VIEW_MONTHLY = "Profilo mensile"
VIEW_HOURLY = "Profilo orario"


def hourly_metric_value(
    spec: dict, df: pd.DataFrame | None, *, year: int,
) -> float | None:
    """Totale annuo della variabile oraria (opzionalmente per un supplier)."""
    if df is None or df.empty:
        return None
    annual = aggregate_annual_supplier(
        df, spec["variable"], spec.get("exclude_suppliers"),
    )
    if annual.empty or year not in annual.index:
        return None
    row = annual.loc[year]
    supplier = spec.get("supplier")
    if supplier is not None:
        if supplier not in annual.columns:
            return None
        value = row[supplier]
    else:
        value = row.sum()
    return None if pd.isna(value) else float(value)


def render_hourly_summary_metrics(
    metrics: list[dict],
    df: pd.DataFrame,
    *,
    year: int,
    df_base: pd.DataFrame | None = None,
    radar: bool = True,
) -> None:
    """KPI annuali della sezione oraria, con delta e radar vs scenario Base."""
    entries: list[tuple[str, float | None, float | None]] = []
    cols = wrapping_columns(len(metrics), key="hourly", metrics=True)
    for col, spec in zip(cols, metrics, strict=True):
        value = hourly_metric_value(spec, df, year=year)
        value_base = hourly_metric_value(spec, df_base, year=year)
        if spec.get("radar", True):
            entries.append((spec["label"], value, value_base))
        delta, delta_color = metric_delta_vs_base(
            value, value_base, spec.get("delta_color", "normal"),
        )
        with col:
            with st.container(border=True):
                st.metric(
                    tr(spec["label"]),
                    fmt_metric_value(
                        value, spec.get("unit"), decimals=spec.get("decimals", 0),
                    ),
                    delta=delta,
                    delta_color=delta_color,
                )

    if radar:
        render_kpi_radar(entries, chart_key="kpi_radar_elettricita")


def _chart_label_prefix(meta: dict) -> str:
    title = meta.get("title")
    if title:
        return title.split("|", 1)[0].strip()
    return meta.get("base", "Grafico")


def _compare_from_pivot(
    base_pivot: pd.DataFrame, labels: list[str],
) -> dict[str, list[float | None]] | None:
    if base_pivot.empty:
        return None
    compare = {
        str(col): _to_float_list(base_pivot[col].tolist())
        for col in base_pivot.columns
        if str(col) in labels
    }
    return compare or None


def render_area_line(
    pivot: pd.DataFrame,
    title: str,
    unit: str,
    *,
    chart_key: str,
    series_label: str = "Domanda",
) -> None:
    if pivot.empty:
        st.info(tr('Nessun dato per {v0}', v0=title))
        return

    st.markdown(tr('**{v0}** ({v1})', v0=title, v1=unit))
    categories, series = pivot_to_stacked_series(pivot)
    if len(series) == 1:
        series = {series_label: next(iter(series.values()))}
    options = build_line_options(categories, series, unit=unit, area=True)
    render_echarts(options, title=title, chart_key=chart_key, height=380)


def render_stacked_bar(
    pivot: pd.DataFrame,
    title: str,
    unit: str,
    *,
    chart_key: str,
    use_echarts: bool = False,
) -> None:
    if pivot.empty:
        st.info(tr('Nessun dato per {v0}', v0=title))
        return

    st.markdown(tr('**{v0}** ({v1})', v0=title, v1=unit))

    if use_echarts:
        categories, series = pivot_to_stacked_series(pivot)
        options = build_stacked_bar_options(categories, series, unit=unit)
        render_echarts(options, title=title, chart_key=chart_key, height=380)
        return

    n = len(pivot.columns)
    st.bar_chart(
        display_frame(pivot),
        color=[data_color(i, str(col), n=n) for i, col in enumerate(pivot.columns)],
        sort=False,
    )


def render_supplier_shares(
    pivot: pd.DataFrame, *, chart_key: str, title: str,
    baseline: pd.DataFrame | None = None, bars: bool = False,
    data_zoom: bool = False, height: int = 380,
) -> None:
    """Normalize after aggregation; baseline is an independent composition."""
    frames = [("Scenario selezionato", pivot, chart_key)]
    if baseline is not None:
        frames.append(("Scenario Base", baseline.reindex(index=pivot.index, columns=pivot.columns), f"{chart_key}_relative_base"))
    for caption, frame, key in frames:
        if baseline is not None:
            st.caption(tr(caption))
        categories, series = pivot_to_stacked_series(relative_series(frame))
        if bars:
            options = build_stacked_bar_options(categories, series, unit="%")
            options["yAxis"].update(min=0, max=100)
        else:
            options = build_share_options(categories, series, data_zoom=data_zoom)
        render_echarts(options, title=title + (" — " + tr(caption) if baseline is not None else ""), chart_key=key, height=height)


def render_annual_supplier_line(
    df: pd.DataFrame, meta: dict, cfg,
    *, df_base: pd.DataFrame | None = None, relative: bool = False,
) -> None:
    annual = _label_supplier_frame(
        aggregate_annual_supplier(
            df, meta["base"], meta.get("exclude_suppliers"),
        ),
        cfg,
    )
    title = meta.get("title", f"{meta['base']} | totale annuo per fonte")
    if annual.empty:
        st.info(tr('Nessun dato annuale per {v0}', v0=meta['desc']))
        return

    from chart_views import temporal_controls, transform_series
    start = int(annual.index.min())
    mode, unit, note = temporal_controls({"time_basis": "flow", "unit": meta["unit"]},
                                       f"{meta['base']}_annual_supplier", start)
    annual = transform_series(annual, "flow", mode)
    annual_base = None
    if df_base is not None:
        annual_base = _label_supplier_frame(
            aggregate_annual_supplier(df_base, meta["base"], meta.get("exclude_suppliers")), cfg,
        )
        annual_base = transform_series(annual_base, "flow", mode).reindex(annual.index)
    if relative:
        unit = "%"
    if mode == "cumulative":
        title = title.replace("totale annuo", f"cumulato dal {start}")
    st.markdown(
        tr('**{v0}** ({v1}) — {v2}-{v3}', v0=title, v1=unit, v2=int(cfg.YEARS.start), v3=cfg.FINAL_YEAR)
    )
    st.caption(tr(note or "Somma di tutte le ore e mesi dell'anno."))

    if relative:
        render_supplier_shares(annual, title=title, baseline=annual_base,
                               chart_key=f"{meta['base']}_annual_supplier",
                               data_zoom=meta.get("annual_data_zoom", False), height=460)
        return

    if meta.get("annual_echarts"):
        years = [int(y) for y in annual.index.tolist()]
        series = {
            str(col): [float(v) for v in annual[col].tolist()]
            for col in annual.columns
        }
        compare = None
        if annual_base is not None:
            compare = _compare_from_pivot(annual_base, list(series.keys()))
        options = build_line_options(
            years,
            series,
            unit=unit,
            data_zoom=meta.get("annual_data_zoom", False),
            compare=compare,
        )
        render_echarts(
            options, title=title,
            chart_key=f"{meta['base']}_annual_supplier",
            height=460,
        )
        return

    n = len(annual.columns)
    st.line_chart(
        display_frame(annual),
        color=[line_color(i, str(col), n=n) for i, col in enumerate(annual.columns)],
    )


def render_monthly_supplier_bars(
    df: pd.DataFrame, meta: dict, cfg,
    *, df_base: pd.DataFrame | None = None, relative: bool = False,
) -> None:
    st.markdown(tr("**Profilo mensile per supplier**"))
    prefix = _chart_label_prefix(meta)
    use_echarts = meta.get("stacked_echarts", False)
    cols = wrapping_columns(len(cfg.DISPLAY_YEARS), key=f"monthly_{meta['base']}")

    for col, year in zip(cols, cfg.DISPLAY_YEARS, strict=True):
        with col:
            monthly = _label_supplier_frame(
                aggregate_monthly_supplier(
                    df, meta["base"], year, meta.get("exclude_suppliers"),
                    months=cfg.ALL_MONTHS,
                ),
                cfg,
            )
            title = f"{prefix} | {year}"
            if relative:
                baseline = None if df_base is None else _label_supplier_frame(
                    aggregate_monthly_supplier(df_base, meta["base"], year, meta.get("exclude_suppliers"), months=cfg.ALL_MONTHS), cfg,
                )
                st.markdown(tr('**{v0}** ({v1})', v0=title, v1="%"))
                render_supplier_shares(monthly, title=title, baseline=baseline, bars=True,
                                       chart_key=f"{meta['base']}_monthly_{year}")
                continue
            render_stacked_bar(
                monthly,
                title,
                meta["unit"],
                chart_key=f"{meta['base']}_monthly_{year}",
                use_echarts=use_echarts,
            )


def render_hourly_section(
    df: pd.DataFrame, meta: dict, cfg,
    *, df_base: pd.DataFrame | None = None, relative: bool = False,
) -> None:
    st.markdown(tr("**Profilo orario**"))
    prefix = _chart_label_prefix(meta)
    use_stacked = meta.get("stacked_echarts", False)
    use_area = meta.get("hourly_area_echarts", False)

    for month in cfg.DISPLAY_MONTHS:
        cols = wrapping_columns(len(cfg.DISPLAY_YEARS), key=f"hourly_{meta['base']}_{month}")
        for col, year in zip(cols, cfg.DISPLAY_YEARS, strict=True):
            with col:
                snap = _label_supplier_frame(
                    hourly_snapshot(
                        df, meta["base"], month, year, meta["has_supplier"],
                        meta.get("exclude_suppliers"),
                    ),
                    cfg,
                )
                title = f"{prefix} | {month} | {year}"
                chart_key = f"{meta['base']}_hourly_{month}_{year}"
                if relative:
                    baseline = None if df_base is None else _label_supplier_frame(
                        hourly_snapshot(df_base, meta["base"], month, year, meta["has_supplier"], meta.get("exclude_suppliers")), cfg,
                    )
                    st.markdown(tr('**{v0}** ({v1})', v0=title, v1="%"))
                    render_supplier_shares(snap, title=title, baseline=baseline, chart_key=chart_key)
                    continue
                if use_area:
                    render_area_line(
                        snap, title, meta["unit"], chart_key=chart_key,
                    )
                else:
                    render_stacked_bar(
                        snap,
                        title,
                        meta["unit"],
                        chart_key=chart_key,
                        use_echarts=use_stacked,
                    )


def _available_views(meta: dict) -> list[str]:
    """PHS e' salvato senza supplier: ha senso solo il profilo orario."""
    if meta.get("extended_layout"):
        return [VIEW_ANNUAL, VIEW_MONTHLY, VIEW_HOURLY]
    return [VIEW_HOURLY]


def _render_output(
    df: pd.DataFrame, meta: dict, cfg, *, df_base: pd.DataFrame | None,
) -> None:
    views = _available_views(meta)
    view = views[0]
    if len(views) > 1:
        view = st.selectbox(tr("Grafico"), views, format_func={value: tr(value) for value in views}.get, key=f"elec_view_{meta['base']}")

    relative = composition_controls(meta, f"elec_{meta['base']}")

    if view == VIEW_ANNUAL:
        render_annual_supplier_line(df, meta, cfg, df_base=df_base, relative=relative)
    elif view == VIEW_MONTHLY:
        render_monthly_supplier_bars(df, meta, cfg, df_base=df_base, relative=relative)
    else:
        render_hourly_section(df, meta, cfg, df_base=df_base, relative=relative)
    period = {
        VIEW_ANNUAL: "Totali annui; cumulati se selezionato.",
        VIEW_MONTHLY: "Totali mensili stimati da un giorno tipo per mese (365/12 giorni).",
        VIEW_HOURLY: "Energia in ciascuna ora di un giorno tipo, non potenza istantanea.",
    }[view]
    st.caption(tr(meta["caption"]) + " " + tr(period))


def render_electricity_section(
    df: pd.DataFrame, cfg, values, *, df_base: pd.DataFrame | None = None,
    section_selector: bool = False,
) -> None:
    """Per output supplier: annuale / mensile / orario; PHS solo orario.

    Con `section_selector` si mostra una variabile alla volta, scelta da un
    selettore con i tasti avanti/indietro.
    """
    del values  # df gia' filtrato per combo

    outputs = cfg.OUTPUTS
    labels = active = None
    if section_selector:
        labels = [o["desc"] for o in cfg.OUTPUTS]
        active = render_section_picker(labels, key=ELEC_SECTION_KEY)
        outputs = [cfg.OUTPUTS[labels.index(active)]]

    for meta in outputs:
        st.subheader(tr(meta["desc"]))
        _render_output(df, meta, cfg, df_base=df_base)

    if labels:
        st.divider()
        render_section_nav(labels, active, key=ELEC_SECTION_KEY)
