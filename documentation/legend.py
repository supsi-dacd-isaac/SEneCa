"""Keep the original diagrams, with accessible label translations in both formats."""
from pathlib import Path
import re

LABELS = Path(__file__).with_name("figure-labels.txt")
TEXT = {
    "en": (1, "English", "Figure", "Figure labels", "Show translated labels"),
    "fr": (2, "Français", "Figure", "Libellés des figures", "Traduction des libellés"),
    "de": (3, "Deutsch", "Abbildung", "Beschriftungen der Abbildungen", "Übersetzung der Beschriftungen"),
}
SUBJECT = {
    "model-architecture": ("Model architecture", "Architecture du modèle", "Modellarchitektur"),
    "cld-overview": ("Feedback loops", "Boucles de rétroaction", "Rückkopplungsschleifen"),
    "heating-decision": ("Choice of heating system", "Choix du système de chauffage", "Wahl des Heizsystems"),
    "electricity-dispatch": ("Electricity balance and dispatch", "Bilan électrique et dispatch", "Strombilanz und Dispatch"),
    "policy-financing": ("Funding for energy policies", "Financement des mesures", "Finanzierung der Massnahmen"),
    "archetype-construction": ("Residential archetypes", "Archétypes résidentiels", "Wohngebäudearchetypen"),
    "electricity-mix": ("Electricity supply", "Offre d’électricité", "Stromangebot"),
    "calib-obs-sim": ("Observed and simulated values", "Valeurs observées et simulées", "Beobachtete und simulierte Werte"),
    "arch-sw": ("Software architecture", "Architecture logicielle", "Softwarearchitektur"),
}


def translations(lang):
    idx = TEXT[lang][0]
    figures = {}
    for line in LABELS.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            group = line[2:]
            figures[group] = []
        elif line.strip():
            fields = line.split("|")
            if len(fields) != 4 or not all(fields):
                raise ValueError(line)
            figures[group].append((fields[0], fields[idx]))
    if figures.keys() != SUBJECT.keys() or not all(figures.values()):
        raise ValueError("Incomplete figure translations")
    return figures


def html_keys(doc, lang):
    if lang == "it":
        return 0
    count = 0
    for key, rows in translations(lang).items():
        fig = doc.find(id="fig-" + key)
        if fig is None:
            continue
        panel = doc.new_tag("details", attrs={"class": "figure-key"})
        summary = doc.new_tag("summary")
        summary.string = TEXT[lang][-1]
        panel.append(summary)
        table = doc.new_tag("table", attrs={"class": "table"})
        for part, content, cell in [("thead", [("Italiano", TEXT[lang][1])], "th"), ("tbody", rows, "td")]:
            section = doc.new_tag(part)
            for row in content:
                tr = doc.new_tag("tr")
                for code, value in zip(("it", lang), row):
                    tag = doc.new_tag(cell, lang=code)
                    if cell == "th":
                        tag["scope"] = "col"
                    tag.string = value
                    tr.append(tag)
                section.append(tr)
            table.append(section)
        panel.append(table)
        fig.insert_after(panel)
        count += 1
    return count


def latex_key(lang):
    idx, name, figure, heading, _ = TEXT[lang]

    def tex(text):
        return re.sub(r"([%#&_{}$])", r"\\\1", text).replace("₂", r"\textsubscript{2}")

    lines = [rf"\addchap{{{heading}}}", r"\begingroup\sffamily"]
    for key, rows in translations(lang).items():
        label = "fig-" + key
        title = tex(SUBJECT[key][idx - 1])
        lines.append(rf"\section*{{\hyperref[{label}]{{{figure}~\ref*{{{label}}} \enspace {title}}}}}")
        lines.extend([
            r"\begin{longtable}{@{}>{\raggedright\arraybackslash}p{.40\linewidth}>{\raggedright\arraybackslash}p{.58\linewidth}@{}}",
            rf"\toprule\textbf{{Italiano}} & \textbf{{{name}}} \\\midrule\endhead",
            r"\bottomrule\endfoot",
        ])
        lines.extend(tex(a) + " & " + tex(b) + r" \\" for a, b in rows)
        lines.append(r"\end{longtable}")
    return "\n".join(lines) + "\n\\endgroup\n"
