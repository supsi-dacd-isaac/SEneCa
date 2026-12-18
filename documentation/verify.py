"""Verify local assets, cross-references and numbering after 'quarto render --to all'."""
from collections import Counter
from pathlib import Path
import json
import re
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup


def check(folder):
    site = folder / "_book"
    name = "SEneCa_documentation"
    pages = {p.name: BeautifulSoup(p.read_bytes(), "html.parser") for p in site.glob("*.html")}
    ids = {p: {tag["id"] for tag in doc.select("[id]")} for p, doc in pages.items()}
    errors = []
    stats = Counter()
    tex = (folder / f"{name}.tex").read_text(encoding="utf-8")
    version = re.search(r"\\newcommand\{\\senecaAppVersion\}\{(v[0-9][A-Za-z0-9.+-]*)\}", tex)
    if not version or tex.count(r"\senecaAppVersion") < 3:
        errors.append("Versione dell’app mancante nel frontespizio o nel piè di pagina")
    bib = re.findall(r"\\bibitem.*?\{(ref-.*?)\}", tex)
    html_bib = [item["id"] for item in pages["bibliografia.html"].select("#refs .csl-entry")]
    if not bib or bib != html_bib:
        errors.append("La numerazione delle fonti differisce tra HTML e PDF")
    for page, doc in pages.items():
        stats["pagine"] += 1
        labels = [tag.get_text(strip=True) for tag in doc.select(".app-version strong")]
        if not version or labels != [version.group(1)]:
            errors.append(f"Versione dell’app incoerente in {page}")
        for link in doc.select("a[href], link[href], script[src], img[src]"):
            href = link.get("href", link.get("src"))
            url = urlsplit(href)
            if url.scheme or url.netloc:
                if link.name != "a":
                    errors.append(f"{page} richiede una risorsa esterna {href}")
                continue
            dest = unquote(url.path).removeprefix("./") or ("index.html" if url.path else page)
            if not (site / dest).is_file() or (url.fragment and unquote(url.fragment) not in ids.get(dest, set())):
                errors.append(f"{page} → {href}")
        if not doc.select_one(f'a[href$="{name}.pdf"]'):
            errors.append(f"Collegamento al PDF mancante in {page}")
        for citation in doc.select("span.citation a"):
            key = citation["href"].split("#")[-1]
            if key not in bib or citation.text != str(bib.index(key) + 1):
                errors.append(f"Citazione non valida in {page} per {key}")
        for label, selector in [
            ("equazioni", "span[id^=eq-]"), ("figure", "figure.quarto-float-fig"),
            ("tabelle", "figure.quarto-float-tbl"), ("rimandi", "a.quarto-xref"),
            ("citazioni", "span.citation a"),
        ]:
            stats[label] += len(doc.select(selector))
        if re.search(r"\[-?@|\?\?|XXPLACE|ZZREF", doc.main.get_text()):
            errors.append(f"Segnaposto non risolto in {page}")
    for label, kind in [("equazioni", "eq"), ("figure", "fig"), ("tabelle", "tbl")]:
        source = sum(p.read_text(encoding="utf-8").count("{#" + kind + "-") for p in folder.glob("*.qmd"))
        if source != stats[label]:
            errors.append(f"Conteggio {label} diverso tra sorgenti e HTML")
    stats["fonti"] = len(bib)
    stats["voci nomenclatura"] = len(pages["nomenclatura.html"].select("tbody tr"))
    if not json.loads((site / "search.json").read_text(encoding="utf-8")):
        errors.append("Indice di ricerca vuoto")
    if not (site / f"{name}.pdf").read_bytes().startswith(b"%PDF-"):
        errors.append("PDF non valido")
    print(dict(stats))
    if errors:
        raise SystemExit("\n".join(dict.fromkeys(errors)))



def check_languages(root, work, languages):
    """Check invariant technical content and prevent publishing a stale chapter."""
    import yaml

    def structure(raw):
        # Translatable words are allowed inside \text in equations.
        eq = re.findall(r"(?ms)^\$\$\n(.*?)^\$\$", raw)
        maths = [re.sub(r"\\text\{[^{}]*\}", r"\\text{}", s) for s in eq]
        code = re.findall(r"`([^`\n]+)`", raw)
        return {
            "identifiers": re.findall(r"\{#([\w-]+)", raw),
            "references": Counter(re.findall(r"@([\w-]+)", raw)),
            "typeset formulae": maths,
            "code": Counter(code),
            "graphics": re.findall(r"\]\(((?:figures|style)/[^)]*)\)", raw),
            "table columns": [s.count("|") for s in raw.splitlines() if s.startswith("|")],
            "headings": [len(i) for i in re.findall(r"^(#+) ", raw, re.M)],
        }

    config = yaml.safe_load((root / "_quarto.yml").read_text(encoding="utf-8"))
    for lang in languages:
        source = root if lang == "it" else root / lang
        built = work / lang
        rendered = yaml.safe_load((built / "_quarto.yml").read_text(encoding="utf-8"))
        if rendered["lang"] != lang or rendered["app-version"] != config["app-version"]:
            raise ValueError(f"{lang}: wrong language or application version")
        for name in config["book"]["chapters"]:
            if (source / name).read_bytes() != (built / name).read_bytes():
                raise ValueError(f"{lang}/{name}: changed since render")
            base = structure((root / name).read_text(encoding="utf-8"))
            comparison = structure((source / name).read_text(encoding="utf-8"))
            for key in base:
                if base[key] != comparison[key]:
                    raise ValueError(f"{lang}/{name}: differences in {key}")
        for asset in [root / "references.bib", *(root / "figures").glob("*.png")]:
            if asset.read_bytes() != (built / asset.relative_to(root)).read_bytes():
                raise ValueError(f"{lang}: changed asset {asset.name}")



if __name__ == "__main__":
    check(Path(__file__).resolve().parent)
