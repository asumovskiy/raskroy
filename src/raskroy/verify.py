"""Independent cut replay. No solver imports or trusted placement coordinates."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .model import Cut, Invalid, Job, Piece, Plan, Sheet


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def area(self) -> int:
        return self.w * self.h


@dataclass(frozen=True, slots=True)
class Step:
    cut: Cut
    block: Rect
    groove: Rect
    first: Rect
    second: Rect | None

    @property
    def length(self) -> int:
        return self.block.h if self.cut.axis == "x" else self.block.w


@dataclass(frozen=True, slots=True)
class Layout:
    steps: tuple[Step, ...]
    pieces: tuple[tuple[Piece, Rect], ...]
    unused: tuple[tuple[int, Rect], ...]

    @property
    def sawdust(self) -> int:
        return sum(s.groove.area for s in self.steps)

    @property
    def product(self) -> int:
        return sum(block.area for _, block in self.pieces)

    @property
    def distance(self) -> int:
        return sum(s.length for s in self.steps)

    @property
    def largest(self) -> int:
        return max((block.area for _, block in self.unused), default=0)


def _apply(parent: Rect, cut: Cut, kerf: int, number: int) -> Step:
    x, y, w, h = parent.x, parent.y, parent.w, parent.h
    at = cut.at
    limit = w if cut.axis == "x" else h
    if cut.axis not in ("x", "y") or not 0 < at < limit:
        raise Invalid(f"Рез {number}: линия должна проходить внутри заготовки.")
    # A final edge trim can consume a strip narrower than the blade. Only
    # material within the stock contributes to the balance, never empty space.
    consumed = min(kerf, limit - at)
    tail = limit - at - consumed
    if cut.axis == "x":
        first = Rect(x, y, at, h)
        groove = Rect(x + at, y, consumed, h)
        second = Rect(x + at + consumed, y, tail, h) if tail else None
    else:
        first = Rect(x, y, w, at)
        groove = Rect(x, y + at, w, consumed)
        second = Rect(x, y + at + consumed, w, tail) if tail else None
    return Step(cut, parent, groove, first, second)


def replay(job: Job, sheet: Sheet) -> Layout:
    w, h = job.usable
    live = {0: Rect(job.trim, job.trim, w, h)}
    steps = []
    pieces = []
    if not sheet.pieces or len(sheet.cuts) > 2 * len(sheet.pieces):
        raise Invalid("Пустой лист или больше двух резов на деталь в среднем.")
    for n, cut in enumerate(sheet.cuts, 1):
        parent = live.pop(cut.source, None)
        if parent is None:
            raise Invalid(f"Рез {n}: заготовка №{cut.source} недоступна.")
        step = _apply(parent, cut, job.kerf, n)
        steps.append(step)
        live[2 * n - 1] = step.first
        if step.second is not None:
            live[2 * n] = step.second
    for piece in sheet.pieces:
        rect = live.pop(piece.source, None)
        if rect is None:
            raise Invalid(f"Заготовка №{piece.source} недоступна или уже занята.")
        if not 1 <= piece.part <= len(job.parts):
            raise Invalid("Нет такой строки в списке деталей.")
        part = job.parts[piece.part - 1]
        if piece.turned and not part.rotate:
            raise Invalid(f"«{part.name}»: поворот запрещён.")
        expected = (part.height, part.width) if piece.turned else (part.width, part.height)
        if (rect.w, rect.h) != expected:
            raise Invalid(f"«{part.name}»: размеры после резов не совпадают с заявкой.")
        pieces.append((piece, rect))
    layout = Layout(tuple(steps), tuple(pieces), tuple(live.items()))
    remainder = sum(block.area for block in live.values())
    if layout.product + layout.sawdust + remainder != w * h:
        raise Invalid("Нарушен баланс площадей листа.")
    return layout


def verify(plan: Plan, original: Job | None = None) -> tuple[Layout, ...]:
    if original is not None and original != plan.job:
        raise Invalid("Задание внутри карты отличается от переданного проекта.")
    result = []
    totals: Counter[int] = Counter()
    for index, sheet in enumerate(plan.sheets, 1):
        try:
            layout = replay(plan.job, sheet)
        except Invalid as exc:
            raise Invalid(f"Лист {index}. {exc}") from exc
        totals.update(piece.part for piece, _ in layout.pieces)
        result.append(layout)
    for i, part in enumerate(plan.job.parts, 1):
        if totals[i] != part.qty:
            raise Invalid(f"«{part.name}»: нужно {part.qty} шт., получено {totals[i]}.")
    return tuple(result)
