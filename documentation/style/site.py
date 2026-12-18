"""Keep numeric citations consistent across the chapters of a Quarto HTML book."""
from copy import copy
import json
from pathlib import Path
from bs4 import BeautifulSoup

book = Path(__file__).resolve().parents[1] / "_book"


def read(page):
    return BeautifulSoup((book / page).read_text(encoding="utf-8"), "html.parser")


def write(page, doc):
    (book / page).write_text(str(doc), encoding="utf-8")


def renumber():
    # Citeproc numbers each HTML chapter independently. The PDF uses the order
    # of first citation throughout the book. Visit the same chapters in order.
    home = read("index.html")
    version = home.select_one(".app-version")
    if not version or not version.select_one("strong"):
        raise ValueError("Specificare app-version in _quarto.yml")
    pages = [a["href"].removeprefix("./") for a in home.select(".doc-contents a[href]")]
    chapters = {page: read(page) for page in pages}
    refs = chapters["bibliografia.html"].select_one("#refs")
    entries = {item["id"]: item for item in refs.select(".csl-entry")}
    order = {}
    for doc in chapters.values():
        for citation in doc.select("span.citation[data-cites]"):
            ids = ["ref-" + key for key in citation["data-cites"].split()]
            for key in ids:
                order.setdefault(key, len(order) + 1)
            citation.clear()
            citation.append("[")
            for i, key in enumerate(sorted(ids, key=order.get)):
                if i:
                    citation.append(", ")
                link = doc.new_tag("a", href="bibliografia.html#" + key, role="doc-biblioref")
                link.string = str(order[key])
                citation.append(link)
            citation.append("]")
    if entries.keys() != order.keys():
        raise ValueError(f"Riferimenti non corrispondenti: {entries.keys() ^ order.keys()}")
    for key, n in order.items():
        item = entries[key]
        item.select_one(".csl-left-margin").string = f"[{n}] "
        refs.append(item.extract())
    for name, doc in chapters.items():
        # Readers may arrive at any chapter from a search result.
        if not doc.select_one(".app-version"):
            doc.select_one("#title-block-header .quarto-title").append(copy(version))
        # Current browsers support ES6 natively. Pandoc may still insert this CDN script.
        for script in doc.select('script[src^="https://cdnjs.cloudflare.com/polyfill/"]'):
            script.decompose()
        for entry in doc.select(".csl-entry"):
            entry.select_one(".csl-left-margin").string = f"[{order[entry['id']]}] "
        for table in doc.select("main table"):
            if "table-wrap" not in table.parent.get("class", []):
                table.wrap(doc.new_tag("div", attrs={"class": "table-wrap"}))
        write(name, doc)

    # Quarto has already built search snippets using chapter-local numbers.
    search_file = book / "search.json"
    index = json.loads(search_file.read_text(encoding="utf-8"))
    for result in index:
        name, _, anchor = result["href"].partition("#")
        if name not in chapters:
            continue
        doc = chapters[name]
        if name == "bibliografia.html":
            section = refs
        elif doc.select_one("span.citation"):
            section = doc.find(id=anchor) if anchor else doc.select_one("section.level2")
        else:
            continue
        if section:
            result["text"] = " ".join(section.get_text().split())
    search_file.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__" and (book / "index.html").exists():
    renumber()
