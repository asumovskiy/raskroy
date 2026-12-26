"""Input and portable plan format. All lengths are whole millimetres."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Literal

Axis = Literal["x", "y"]
MAX_BYTES = 256 * 1024
MAX_ROWS = 30
MAX_PIECES = 120
VERSION = "raskroy/1"


class Invalid(ValueError):
    """A user-correctable error in a job or cutting plan."""


@dataclass(frozen=True, slots=True)
class Part:
    name: str
    width: int
    height: int
    qty: int
    rotate: bool

    def orientations(self) -> tuple[tuple[int, int, bool], ...]:
        original = (self.width, self.height, False)
        if self.rotate and self.width != self.height:
            return original, (self.height, self.width, True)
        return (original,)


@dataclass(frozen=True, slots=True)
class Job:
    title: str
    width: int
    height: int
    kerf: int
    trim: int
    parts: tuple[Part, ...]

    @property
    def usable(self) -> tuple[int, int]:
        return self.width - 2 * self.trim, self.height - 2 * self.trim

    @property
    def count(self) -> int:
        return sum(part.qty for part in self.parts)

    @property
    def lower_bound(self) -> int:
        # Extend each part and the usable sheet by one kerf on the right and
        # bottom. A full-width separator keeps sibling envelopes disjoint.
        w, h = self.usable
        k = self.kerf
        total = sum((p.width + k) * (p.height + k) * p.qty for p in self.parts)
        capacity = (w + k) * (h + k)
        return (total + capacity - 1) // capacity


@dataclass(frozen=True, slots=True)
class Cut:
    source: int
    axis: Axis
    at: int


@dataclass(frozen=True, slots=True)
class Piece:
    source: int
    part: int  # One-based row number. Names need not be unique.
    turned: bool


@dataclass(frozen=True, slots=True)
class Sheet:
    cuts: tuple[Cut, ...]
    pieces: tuple[Piece, ...]


@dataclass(frozen=True, slots=True)
class Plan:
    job: Job
    sheets: tuple[Sheet, ...]

    def document(self) -> dict[str, object]:
        return {"format": VERSION, **asdict(self)}


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("В JSON есть повторяющиеся ключи.")
        result[key] = value
    return result


def _record(value: object, fields: str, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise Invalid(f"{label}: нужны только поля {fields.replace(' ', ', ')}.")
    return value


def _items(value: object, low: int, high: int, label: str) -> list[object]:
    if not isinstance(value, list | tuple) or not low <= len(value) <= high:
        raise Invalid(f"{label}: допустимо от {low} до {high} записей.")
    return list(value)


def _text(value: object, maximum: int, label: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        raise Invalid(f"{label}: введите название от 1 до {maximum} символов.")
    if not value.isprintable():
        raise Invalid(f"{label}: уберите невидимые символы и переносы строк.")
    return value.strip()


def _int(value: object, lo: int, hi: int, label: str) -> int:
    if type(value) is not int or not lo <= value <= hi:
        raise Invalid(f"{label}: укажите целое число от {lo} до {hi}.")
    return value


def _flag(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        raise Invalid(f"{label}: ожидается true или false.")
    return value


def job_from(value: object) -> Job:
    obj = _record(value, "title width height kerf trim parts", "Проект")
    title = _text(obj["title"], 60, "Проект")
    width = _int(obj["width"], 1, 12000, "Длина листа")
    height = _int(obj["height"], 1, 12000, "Ширина листа")
    kerf = _int(obj["kerf"], 0, 20, "Пропил")
    trim = _int(obj["trim"], 0, 250, "Отступ от края")
    usable_w, usable_h = width - trim * 2, height - trim * 2
    if min(usable_w, usable_h) <= 0:
        raise Invalid("После обрезки краёв не осталось материала. Уменьшите отступ.")
    parts: list[Part] = []
    for index, entry in enumerate(_items(obj["parts"], 1, MAX_ROWS, "Детали"), 1):
        label = f"Строка {index}"
        row = _record(entry, "name width height qty rotate", label)
        part = Part(
            _text(row["name"], 36, label),
            _int(row["width"], 1, 12000, label + ", длина"),
            _int(row["height"], 1, 12000, label + ", ширина"),
            _int(row["qty"], 1, MAX_PIECES, label + ", количество"),
            _flag(row["rotate"], label + ", поворот"),
        )
        if not any(w <= usable_w and h <= usable_h for w, h, _ in part.orientations()):
            hint = "Увеличьте лист или уменьшите деталь."
            if not part.rotate and part.height <= usable_w and part.width <= usable_h:
                hint = "Разрешите поворот на 90° в этой строке."
            raise Invalid(f"«{part.name}» не помещается в поле {usable_w} × {usable_h} мм. {hint}")
        parts.append(part)
    job = Job(title, width, height, kerf, trim, tuple(parts))
    if job.count > MAX_PIECES:
        raise Invalid(f"В одном проекте допускается до {MAX_PIECES} деталей с учётом количества.")
    return job


def _sheet(value: object, index: int) -> Sheet:
    label = f"Лист {index}"
    obj = _record(value, "cuts pieces", label)
    cuts = []
    pieces = []
    for entry in _items(obj["cuts"], 0, MAX_PIECES * 2, label + ", резы"):
        cut = _record(entry, "source axis at", label + ", рез")
        axis = cut["axis"]
        if axis != "x" and axis != "y":
            raise Invalid("Укажите ось реза x или y.")
        cuts.append(
            Cut(
                _int(cut["source"], 0, MAX_PIECES * 4, label),
                "x" if axis == "x" else "y",
                _int(cut["at"], 1, 12000, label),
            )
        )
    for entry in _items(obj["pieces"], 1, MAX_PIECES, label + ", детали"):
        piece = _record(entry, "source part turned", label + ", деталь")
        pieces.append(
            Piece(
                _int(piece["source"], 0, MAX_PIECES * 4, label),
                _int(piece["part"], 1, MAX_ROWS, label),
                _flag(piece["turned"], "Поворот"),
            )
        )
    return Sheet(tuple(cuts), tuple(pieces))


def read(data: bytes | str) -> Job | Plan:
    try:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        if len(raw) > MAX_BYTES:
            raise Invalid("Размер файла превышает 256 КиБ.")
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except Invalid:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise Invalid("Нужен JSON в кодировке UTF-8. Проверьте формат файла.") from exc
    if not isinstance(value, dict) or "format" not in value:
        return job_from(value)
    obj = _record(value, "format job sheets", "Карта раскроя")
    if obj["format"] != VERSION:
        raise Invalid("Неподдерживаемая версия карты раскроя.")
    job = job_from(obj["job"])
    sheets = _items(obj["sheets"], 1, job.count, "Листы")
    return Plan(job, tuple(_sheet(item, i) for i, item in enumerate(sheets, 1)))
