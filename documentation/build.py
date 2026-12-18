"""Build each language in isolation, then link the matching chapters."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from bs4 import BeautifulSoup
import yaml

from legend import SUBJECT, html_keys, latex_key
from verify import check, check_languages

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "_build"
SITE = ROOT / "_site"
LANGUAGES = ("it", "en", "fr", "de")
LANG_NAMES = ("Italiano", "English", "Français", "Deutsch")
PDF = "SEneCa_documentation.pdf"
TEXT = {
    "Download": ["Scarica il PDF", "Download PDF", "Télécharger le PDF", "PDF herunterladen"],
    "Page": ["In questa pagina", "On this page", "Sur cette page", "Auf dieser Seite"],
    "Figure": ["Figura", "Figure", "Figure", "Abbildung"],
    "Table": ["Tabella", "Table", "Tableau", "Tabelle"],
    "Doc": ["Documentazione tecnica", "Technical documentation", "Documentation technique", "Technische Dokumentation"],
    "Canton": ["Canton Ticino", "Canton of Ticino", "Canton du Tessin", "Kanton Tessin"],
    "Language": ["Lingua", "Language", "Langue", "Sprache"],
    "Accessed": ["Consultato il ", "Accessed on ", "Consulté le ", "Abgerufen am "],
    "Locale": ["it-IT", "en-GB", "fr-CH", "de-CH"],
    "Number": ["n. ", "no. ", "nº ", "Nr. "],
    "Pages": ["pp. ", "pp. ", "p. ", "S. "],
}


def word(key, lang):
    return TEXT[key][LANGUAGES.index(lang)]


def init(lang):
    src = ROOT if lang == "it" else ROOT / lang
    dest = WORK / lang
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for directory in ["style", "figures"]:
        shutil.copytree(ROOT / directory, dest / directory, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    config = yaml.safe_load((ROOT / "_quarto.yml").read_text(encoding="utf-8"))
    book = config["book"]
    for chapter in book["chapters"]:
        shutil.copy2(src / chapter, dest / chapter)
    shutil.copy2(ROOT / "references.bib", dest)
    index = (dest / "index.qmd").read_text(encoding="utf-8")

    def field(cls):
        return re.search(r"::: \{\." + cls + r"[^}]*\}\s*\n(.+)", index)[1].strip()

    config["lang"] = lang
    book["title"] = field("doc-heading")
    book["subtitle"] = field("doc-subtitle")
    book["sidebar"]["tools"][0]["text"] = re.search(r'\[([^\]]+)\]\(https://[^)]+\)\{\.app-link', index)[1]
    book["sidebar"]["footer"] = book["sidebar"]["footer"].replace(word("Download", "it"), word("Download", lang))
    config["crossref"].update({"fig-title": word("Figure", lang), "tbl-title": word("Table", lang)})
    config["format"]["html"]["toc-title"] = word("Page", lang)
    if lang != "it":
        appendix = "style/figure-key.tex"
        (dest / appendix).write_text(latex_key(lang), encoding="utf-8")
        # Keep raw longtables outside Quarto's chapter table numbering pass.
        config["format"]["pdf"]["include-after-body"] = {"text": r"\input{style/figure-key.tex}"}
    (dest / "_quarto.yml").write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")

    def translate_file(name, replacements):
        file = dest / "style" / name
        text = file.read_text(encoding="utf-8")
        for orig, new in replacements.items():
            if orig not in text:
                raise ValueError(f"{file}: {orig}")
            text = text.replace(orig, new)
        file.write_text(text, encoding="utf-8")

    translate_file("header.tex", {word(k, "it"): word(k, lang) for k in ["Doc", "Canton"]})
    translate_file("before-body.tex", {
        "Caso studio Canton Ticino": field("doc-kicker").split("·")[-1].strip(),
        "Versione dell'app": field("app-version").split("**")[0].strip().replace("’", "'"),
    })
    translate_file("numerico.csl", {word(k, "it"): word(k, lang) for k in ["Locale", "Accessed"]} | {
        'prefix="n. "': f'prefix="{word("Number", lang)}"',
        'prefix="pp. "': f'prefix="{word("Pages", lang)}"',
    })
    return dest


def render(lang):
    dest = init(lang)
    env = dict(os.environ, QUARTO_PYTHON=sys.executable)
    subprocess.run(["quarto", "render", "--to", "all"], cwd=dest, env=env, check=True)
    check(dest)


def link_languages():
    check_languages(ROOT, WORK, LANGUAGES)
    for lang in LANGUAGES:
        check(WORK / lang)
    for lang in LANGUAGES:
        target = SITE / lang
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(WORK / lang / "_book", target)
        name = f"SEneCa_documentation_{lang.upper()}.pdf"
        (target / PDF).rename(target / name)
        keys = 0
        for page in target.glob("*.html"):
            doc = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
            keys += html_keys(doc, lang)
            menu = doc.new_tag("nav", attrs={"class": "doc-languages", "aria-label": word("Language", lang)})
            for code, label in zip(LANGUAGES, LANG_NAMES):
                link = doc.new_tag("a", href=f"../{code}/{page.name}", lang=code, hreflang=code, title=label)
                link["aria-label"] = label
                if code == lang:
                    link["aria-current"] = "page"
                link.string = code.upper()
                menu.append(link)
                doc.head.append(doc.new_tag("link", rel="alternate", hreflang=code, href=link["href"]))
            doc.main.insert(0, menu)
            for link in doc.select(f'a[href$="{PDF}"]'):
                link["href"] = name
                link["download"] = name
                if link.select_one("i"):
                    link["title"] = link["aria-label"] = word("Download", lang)
            for link in doc.select('a.app-link, a.quarto-navigation-tool[href="https://seneca2050.isaac.supsi.ch/"]'):
                link["href"] = "../../"
            page.write_text(str(doc), encoding="utf-8")
        if lang != "it" and keys != len(SUBJECT):
            raise ValueError(f"{lang}: {keys} figure keys")
    (SITE / "index.html").write_text(
        '<!doctype html><html lang="it"><meta charset="utf-8">'
        '<title>SEneCa</title><meta http-equiv="refresh" content="0; url=it/">'
        '<a href="it/">Documentazione tecnica del modello SEneCa</a></html>\n',
        encoding="utf-8",
    )
    for lang in LANGUAGES:
        for page in (SITE / lang).glob("*.html"):
            doc = BeautifulSoup(page.read_bytes(), "html.parser")
            for link in doc.select(".doc-languages a, a[download]"):
                if not (page.parent / link["href"]).is_file():
                    raise ValueError(f"{page} → {link['href']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", choices=LANGUAGES, help="Build just one language, without publishing it.")
    parser.add_argument("--assemble", action="store_true", help="Combine already rendered languages.")
    args = parser.parse_args()
    if args.language:
        render(args.language)
    else:
        if not args.assemble:
            for code in LANGUAGES:
                render(code)
        link_languages()
