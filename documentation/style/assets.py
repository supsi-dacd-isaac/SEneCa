"""Install the two static web dependencies, including their licences, at build time."""
import certifi
import ssl
import hashlib
import io
from pathlib import Path
import tarfile
from urllib.request import urlopen

target = Path(__file__).resolve().parent / "vendor"


def install(package, version, digest, member):
    name = package.split("/")[-1]
    dest = target / Path(member).name
    licence = target / f"{name}-LICENSE.txt"
    if dest.exists() and licence.exists():
        return
    url = f"https://registry.npmjs.org/{package}/-/{name}-{version}.tgz"
    with urlopen(url, timeout=60, context=ssl.create_default_context(cafile=certifi.where())) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Checksum non valido per {name} {version}")
    target.mkdir(exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for src, path in [(member, dest), ("LICENSE", licence)]:
            path.write_bytes(archive.extractfile(f"package/{src}").read())


if __name__ == "__main__":
    install("mathjax", "3.2.2",
            "1b9c0a1c44df864e915690558e72adb9cc5203360daefd385084ced3b6c64c09",
            "es5/tex-svg-full.js")
    install("@fontsource-variable/source-sans-3", "5.2.8",
            "a2e49a6ca5e2d57108b75e99e0b2606afe2e0169656e461cf94958996d41608f",
            "files/source-sans-3-latin-wght-normal.woff2")
