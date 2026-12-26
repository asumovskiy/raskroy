"""Build a same-origin Pyodide site. Run after `npm ci` and `pip install -e .`."""

import json
import shutil
from pathlib import Path

from raskroy.server import ROOT, preview

PROJECT = Path(__file__).resolve().parents[1]
RUNTIME = PROJECT / "node_modules" / "pyodide"
SITE = PROJECT / "site"
MODULES = ("__init__", "model", "verify", "exact", "solver", "drawing", "presentation")


def build() -> None:
    # Start with just the installed web assets; never copy a checkout or venv.
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT, SITE)
    html = (SITE / "index.html").read_text("utf-8")
    assert html.count('data-engine="native"') == 1
    (SITE / "index.html").write_text(
        html.replace('data-engine="native"', 'data-engine="wasm"'), "utf-8", newline="\n"
    )
    (SITE / "preview.json").write_bytes(preview())
    sources = {name + ".py": (ROOT.parent / (name + ".py")).read_text("utf-8") for name in MODULES}
    (SITE / "source.json").write_text(json.dumps(sources, ensure_ascii=False), "utf-8")
    runtime = SITE / "runtime"
    runtime.mkdir()
    for name in (
        "pyodide.mjs",
        "pyodide.asm.wasm",
        "pyodide.asm.mjs",
        "pyodide-lock.json",
        "python_stdlib.zip",
    ):
        shutil.copyfile(RUNTIME / name, runtime / name)
    license_dir = PROJECT / "tools" / "licenses"
    notices = [
        "Pyodide 314.0.8, MPL-2.0, unmodified. Source: https://github.com/pyodide/pyodide/tree/314.0.8",
        "Python 3.14.2, Python Software Foundation. https://github.com/python/cpython/tree/v3.14.2",
        "Emscripten 5.0.3. https://github.com/emscripten-core/emscripten/tree/5.0.3",
    ]
    for file in sorted(license_dir.glob("*.txt")):
        notices.extend([file.stem, file.read_text("utf-8")])
    (runtime / "NOTICE.txt").write_text("\n\n".join(notices), "utf-8")
    print("Static site bytes:", sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file()))


if __name__ == "__main__":
    build()
