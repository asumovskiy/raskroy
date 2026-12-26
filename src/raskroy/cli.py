"""Terminal entry point. Files are created exclusively, never overwritten."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from . import __version__
from .drawing import svg
from .model import MAX_BYTES, Invalid, Job, Plan, read
from .presentation import process, summary
from .server import examples, serve
from .solver import Result
from .verify import verify


def _load(path: Path) -> bytes:
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _table(result: Result) -> str:
    stream = io.StringIO(newline="")
    table = csv.writer(stream)
    table.writerow(
        [
            "sheet",
            "step",
            "source",
            "width_mm",
            "height_mm",
            "axis",
            "at_mm",
            "length_mm",
            "first_id",
            "second_id",
        ]
    )
    for i, page in enumerate(result.layouts, 1):
        for n, step in enumerate(page.steps, 1):
            table.writerow(
                [
                    i,
                    n,
                    step.cut.source,
                    step.block.w,
                    step.block.h,
                    step.cut.axis,
                    step.cut.at,
                    step.length,
                    n * 2 - 1,
                    n * 2 if step.second else "",
                ]
            )
    return stream.getvalue()


def _write(text: str, path: Path | None) -> None:
    if path is None:
        # A redirected Windows console can default to a legacy code page.
        # JSON written to a pipe must be readable by the very same CLI.
        if not sys.stdout.isatty() and hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(text.encode("utf-8"))
        else:
            sys.stdout.write(text)
        return
    with path.open("x", encoding="utf-8", newline="") as destination:
        destination.write(text)


def _check(path: Path, original: Path | None) -> str:
    plan = read(_load(path))
    if not isinstance(plan, Plan):
        raise Invalid("Для проверки нужна карта раскроя со списком резов.")
    job: Job | None = None
    if original is not None:
        source = read(_load(original))
        if not isinstance(source, Job):
            raise Invalid("Параметр --job требует исходное задание без карты.")
        job = source
    pages = verify(plan, job)
    proof = "area" if len(pages) == plan.job.lower_bound else "imported"
    return _json({"valid": True, **summary(Result(plan, pages, proof))})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="raskroy", description="Раскрой листов. Без аргументов открывает редактор."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    web = commands.add_parser("web", help="запустить локальный редактор")
    web.add_argument("--no-open", action="store_true", help="не открывать браузер")
    web.add_argument("--port", type=int, default=0, help="порт; 0 — автоматически")
    demo = commands.add_parser("example", help="выгрузить пример задания")
    demo.add_argument("--number", type=int, choices=range(1, len(examples()) + 1), default=1)
    demo.add_argument("-o", "--output", type=Path)
    plan = commands.add_parser("plan", help="посчитать карту или преобразовать сохранённый план")
    plan.add_argument("file", type=Path)
    plan.add_argument("-o", "--output", type=Path, help="новый файл .json, .csv или .svg")
    plan.add_argument("--sheet", type=int, default=1, help="номер листа для SVG (от 1)")
    plan.add_argument("--stats", action="store_true", help="вывести сводку расчёта в stderr")
    check = commands.add_parser("check", help="независимо воспроизвести резы из карты")
    check.add_argument("file", type=Path)
    check.add_argument("--job", type=Path, help="сверить со сторонним исходным заданием")
    args = parser.parse_args(argv)
    try:
        if args.command is None:
            serve(0, True)
        elif args.command == "web":
            if not 0 <= args.port <= 65535:
                parser.error("Порт должен находиться в диапазоне 0–65535.")
            serve(args.port, not args.no_open)
        elif args.command == "example":
            _write(_json(examples()[args.number - 1]), args.output)
        elif args.command == "check":
            _write(_check(args.file, args.job), None)
        else:
            result = process(_load(args.file))
            suffix = args.output.suffix.lower() if args.output else ".json"
            if suffix == ".svg":
                if not 1 <= args.sheet <= len(result.layouts):
                    raise Invalid(f"Укажите номер листа от 1 до {len(result.layouts)}.")
                text = svg(result.plan.job, result.layouts[args.sheet - 1], args.sheet)
            elif suffix == ".csv":
                text = _table(result)
            elif suffix == ".json":
                text = _json(result.plan.document())
            else:
                raise Invalid("Поддерживаются только .json, .svg и .csv.")
            _write(text, args.output)
            if args.stats:
                stats = summary(result)
                if result.baseline is not None:
                    stats["greedy_sheets"] = len(result.baseline.sheets)
                sys.stderr.write(_json(stats))
    except (OSError, Invalid, UnicodeError) as exc:
        print(f"Раскрой: {exc}", file=sys.stderr)
        return 1
    return 0
