"""Build a portable distribution and test the extracted ZIP in a separate folder."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree.ElementTree import fromstring

from raskroy import __version__

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"


def run(exe: Path, folder: Path, *args: str) -> bytes:
    return subprocess.check_output([str(exe), *args], cwd=folder, timeout=40)


def check(folder: Path) -> None:
    exe = folder / "Raskroy" / "Raskroy.exe"
    assert run(exe, folder, "--version").decode().strip() == __version__
    run(exe, folder, "example", "-o", "задание.json")
    run(exe, folder, "plan", "задание.json", "-o", "карта.json")
    proof = json.loads(run(exe, folder, "check", "карта.json", "--job", "задание.json"))
    assert (proof["valid"], proof["sheets"], proof["pieces"], proof["cuts"]) == (True, 1, 10, 15)
    run(exe, folder, "plan", "карта.json", "-o", "схема.svg")
    svg = fromstring((folder / "схема.svg").read_bytes())
    assert len(svg.findall(".//*[@data-part]")) == 10
    assert len(list((exe.parent / "_internal" / "raskroy" / "web" / "fonts").glob("*.woff2"))) == 4
    print("Verified JSON round trip and SVG with the extracted executable.")
    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        subprocess.Popen(
            [str(exe), "web", "--no-open"], cwd=folder, stderr=subprocess.PIPE
        ) as proc,
    ):
        try:
            assert proc.stderr is not None
            line = pool.submit(proc.stderr.readline).result(timeout=30)
            origin = re.search(rb"http://127\.0\.0\.1:[0-9]+", line)
            assert origin, line
            base = origin.group().decode("ascii")
            with urlopen(base + "/", timeout=10) as response:
                assert b'data-engine="native"' in response.read()
            req = Request(
                base + "/plan",
                data=(folder / "задание.json").read_bytes(),
                headers={"Origin": base, "Content-Type": "application/json"},
            )
            with urlopen(req, timeout=15) as response:
                assert json.load(response)["plan"] == json.loads(
                    (folder / "карта.json").read_bytes()
                )
            print("Frozen HTTP server and CLI produced the same plan.")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


def build() -> None:
    if (
        os.name != "nt"
        or platform.machine().lower() not in {"amd64", "x86_64"}
        or sys.maxsize < 2**32
    ):
        raise SystemExit("Use 64-bit Python on Windows x64")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--noupx",
            "--name",
            "Raskroy",
            "--log-level",
            "WARN",
            "--icon",
            str(ROOT / "tools" / "raskroy.ico"),
            "--specpath",
            "build",
            "--paths",
            str(ROOT / "src"),
            "--add-data",
            f"{ROOT / 'src' / 'raskroy' / 'web'}:raskroy/web",
            "tools/frozen.py",
        ],
        cwd=ROOT,
        check=True,
    )
    bundle = OUT / "Raskroy"
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", bundle / "Python-LICENSE.txt")
    shutil.copyfile(ROOT / "tools" / "windows.txt", bundle / "Прочитайте.txt")
    archive = OUT / f"Raskroy-{__version__}-windows-x64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                output.write(path, path.relative_to(OUT))
    with tempfile.TemporaryDirectory(prefix="раскрой-") as temp:
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(temp)
        check(Path(temp))
    print(archive.name, archive.stat().st_size, hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
