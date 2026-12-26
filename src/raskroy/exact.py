"""Minimum sheet count for small jobs by subset DP over slicing trees."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from .model import Axis, Job

EXACT_LIMIT = 9


@dataclass(frozen=True, slots=True)
class Pattern:
    w: int
    h: int
    part: int = 0
    turned: bool = False
    axis: Axis = "x"
    children: tuple[Pattern, Pattern] | None = None


def _partitions(mask: int) -> Iterator[tuple[int, int]]:
    # The two sides may be exchanged. Always put the lowest set bit on the left.
    first = mask & -mask
    rest = mask ^ first
    right = rest
    while right:
        yield mask ^ right, right
        right = (right - 1) & rest


def _frontier(choices: dict[int, Pattern]) -> list[Pattern]:
    # For each width the dictionary already stores the shortest envelope.
    # Discard any envelope dominated by a narrower one of equal or lesser height.
    result: list[Pattern] = []
    for width in sorted(choices):
        node = choices[width]
        if not result or node.h < result[-1].h:
            result.append(node)
    return result


def exact(job: Job, rows: tuple[int, ...]) -> tuple[Pattern, ...]:
    """Realize a minimum-sheet forest. Secondary measures are not optimized."""
    if not 1 <= len(rows) <= EXACT_LIMIT:
        raise ValueError(f"Exact solver needs 1..{EXACT_LIMIT} pieces")
    width, height = job.usable
    k = job.kerf
    full = (1 << len(rows)) - 1
    shapes: dict[int, list[Pattern]] = {}
    best: dict[int, tuple[Pattern, ...]] = {}
    for mask in range(1, full + 1):
        if mask.bit_count() == 1:
            row = rows[mask.bit_length() - 1]
            shapes[mask] = [
                Pattern(w, h, row, turned)
                for w, h, turned in job.parts[row - 1].orientations()
                if w <= width and h <= height
            ]
            best[mask] = (shapes[mask][0],)
            continue

        choices: dict[int, Pattern] = {}
        split: tuple[Pattern, ...] = ()
        for a, b in _partitions(mask):
            if not split or len(best[a]) + len(best[b]) < len(split):
                split = best[a] + best[b]
            for left in shapes[a]:
                for right in shapes[b]:
                    x, y = left.w + right.w + k, max(left.h, right.h)
                    if x <= width and (x not in choices or y < choices[x].h):
                        choices[x] = Pattern(x, y, axis="x", children=(left, right))
                    x, y = max(left.w, right.w), left.h + right.h + k
                    if y <= height and (x not in choices or y < choices[x].h):
                        choices[x] = Pattern(x, y, axis="y", children=(left, right))
        shapes[mask] = _frontier(choices)
        if shapes[mask]:
            root = min(shapes[mask], key=lambda p: (p.w * p.h, p.w + p.h))
            best[mask] = (root,)
        else:
            best[mask] = split
    return best[full]
