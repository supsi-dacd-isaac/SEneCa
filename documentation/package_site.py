"""Package the reviewed Quarto site for a GitHub release, without committing HTML."""
import hashlib
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import yaml

from build import LANGUAGES, ROOT, SITE, link_languages


def package():
    version = yaml.safe_load((ROOT / "_quarto.yml").read_text(encoding="utf-8"))["app-version"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?", version):
        raise ValueError("Set app-version to the exact release tag first")
    link_languages()
    files = [SITE / "index.html"]
    for lang in LANGUAGES:
        directory = SITE / lang
        for page in directory.glob("*.html"):
            if f"<strong>{version}</strong>" not in page.read_text(encoding="utf-8"):
                raise ValueError(f"Rebuild {lang} for {version} before packaging")
        files.extend(sorted(p for p in directory.rglob("*") if p.is_file()))
    target = ROOT.parent / "dist" / f"SEneCa-docs-{version}.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w") as archive:
        for path in files:
            name = path.relative_to(SITE)
            if path.is_symlink() or any(part.startswith(".") for part in name.parts):
                raise ValueError(f"Unexpected site file {name}")
            entry = ZipInfo(name.as_posix())
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (ROOT / "site.sha256").write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    shutil.copyfile(SITE / "it/SEneCa_documentation_IT.pdf", ROOT.parent / "SEneCa_documentation.pdf")
    print(target)


if __name__ == "__main__":
    package()
