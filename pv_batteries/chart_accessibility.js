// Read the same localized values as the plot. Create table cells only on demand.
const tablePanel = document.getElementById("values");
const toggle = document.querySelector("button[aria-controls=values]");
const showData = toggle.textContent;
const [showChart, valueLabel, categoryLabel, outlierLabel, medianLabel, yearLabel] = tableLabels;
const numbers = new Intl.NumberFormat(document.documentElement.lang, {maximumSignificantDigits: 8});
const format = n => typeof n === "number" ? numbers.format(n) : (n ?? "—");
const series = options.series;
const first = series[0];
const xAxis = options.xAxis;
const yAxes = [options.yAxis].flat();
const horizontal = yAxes[0]?.type === "category";
const axis = horizontal ? yAxes[0] : xAxis;
const categories = axis?.data ?? [];
const unit = s => (horizontal ? xAxis : yAxes[s.yAxisIndex ?? 0])?.name || "";
const heading = s => [s.name || valueLabel, unit(s)].filter(Boolean).join(" · ");
const valueOf = point => point?.value ?? point;

function makeTable() {
  if (first.type === "pie") {
    return [[categoryLabel, first.name || valueLabel], first.data.map(d => [d.name, format(d.value)])];
  }
  if (first.type === "radar") {
    return [[categoryLabel, ...first.data.map(d => d.name)],
      options.radar.indicator.map((d, i) => [d.name, ...first.data.map(s => format(s.value[i]))])];
  }
  if (first.type === "boxplot") {
    const outliers = series.find(s => s.type === "scatter")?.data ?? [];
    return [[unit(first) || categoryLabel, "Min", "Q1", medianLabel, "Q3", "Max", outlierLabel],
      first.data.map((d, i) => [d.name, ...d.value.map(format),
        outliers.filter(p => p[1] === i).map(p => format(p[0])).join(", ") || "—"])];
  }
  const periods = categories.every(c => /^\d{4}$/.test(String(c)));
  return [[axis?.name || (periods ? yearLabel : categoryLabel), ...series.map(heading)],
    categories.map((label, i) => [label, ...series.map(s => format(valueOf(s.data[i])))])];
}

if (first.type === "line" && categories.length > 1) {
  const endpoints = series.map(s => {
    const start = s.data.findIndex(v => valueOf(v) != null);
    const end = s.data.findLastIndex(v => valueOf(v) != null);
    if (start < 0 || end <= start) return "";
    const point = i => categories[i] + " · " + format(valueOf(s.data[i]));
    return heading(s) + " (" + point(start) + " → " + point(end) + ")";
  }).filter(Boolean);
  const description = endpoints.join(". ");
  document.getElementById("trend").textContent = description;
  el.setAttribute("aria-label", [document.title, description].filter(Boolean).join(". "));
}

function populate() {
  const table = tablePanel.querySelector("table");
  if (table.tHead) return;
  const [headers, rows] = makeTable();
  function insert(parent, values, header) {
    const row = parent.insertRow();
    values.forEach((text, index) => {
      const cell = document.createElement(header || !index ? "th" : "td");
      if (header || !index) cell.scope = header ? "col" : "row";
      cell.textContent = text;
      row.appendChild(cell);
    });
  }
  insert(table.createTHead(), headers, true);
  const body = table.createTBody();
  rows.forEach(row => insert(body, row, false));
}

toggle.addEventListener("click", () => {
  const open = tablePanel.hidden;
  if (open) populate();
  tablePanel.hidden = !open;
  el.hidden = open;
  toggle.textContent = open ? showChart : showData;
  toggle.setAttribute("aria-expanded", String(open));
  if (open) tablePanel.focus({preventScroll: true});
});
tablePanel.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    toggle.click();
    toggle.focus({preventScroll: true});
  }
});
