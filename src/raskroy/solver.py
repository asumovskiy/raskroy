"""Construct only guillotine layouts; replay each candidate before scoring it."""

from __future__ import annotations

from dataclasses import dataclass, field

from .exact import EXACT_LIMIT, Pattern, exact
from .model import Axis, Cut, Job, Piece, Plan, Sheet
from .verify import Layout, verify


@dataclass(frozen=True, slots=True)
class Block:
    number: int
    w: int
    h: int


@dataclass(slots=True)
class Board:
    kerf: int
    free: list[Block]
    cuts: list[Cut] = field(default_factory=list)
    pieces: list[Piece] = field(default_factory=list)

    def split(self, block: Block, axis: Axis, size: int) -> tuple[Block, Block | None]:
        span = block.w if axis == "x" else block.h
        if span == size:
            return block, None
        self.cuts.append(Cut(block.number, axis, size))
        index = 2 * len(self.cuts)
        remainder = span - size - self.kerf
        if axis == "x":
            a, b = Block(index - 1, size, block.h), Block(index, remainder, block.h)
        else:
            a, b = Block(index - 1, block.w, size), Block(index, block.w, remainder)
        return a, b if remainder > 0 else None

    def place(self, block: Block, row: int, w: int, h: int, turned: bool, x_first: bool) -> None:
        cuts: tuple[tuple[Axis, int], tuple[Axis, int]] = (("x", w), ("y", h))
        for axis, size in cuts if x_first else reversed(cuts):
            block, spare = self.split(block, axis, size)
            if spare is not None:
                self.free.append(spare)
        self.pieces.append(Piece(block.number, row, turned))

    def unfold(self, block: Block, pattern: Pattern) -> None:
        if pattern.children is None:
            # Shorter path if both edge trims are needed.
            x_first = block.h + pattern.w <= block.w + pattern.h
            self.place(block, pattern.part, pattern.w, pattern.h, pattern.turned, x_first)
            return
        left, right = pattern.children
        size = left.w if pattern.axis == "x" else left.h
        a, b = self.split(block, pattern.axis, size)
        if b is None:
            raise RuntimeError("Lost a subtree while unfolding a pattern")
        self.unfold(a, left)
        self.unfold(b, right)

    def finish(self) -> Sheet:
        return Sheet(tuple(self.cuts), tuple(self.pieces))


@dataclass(frozen=True, slots=True)
class Result:
    plan: Plan
    layouts: tuple[Layout, ...]
    proof: str
    # Preserve a verified first solution for side-by-side inspection when
    # the exact pass saves material. Never embed it in the portable plan.
    baseline: Plan | None = None

    @property
    def score(self) -> tuple[int, int, int, int]:
        return (
            len(self.layouts),
            sum(len(layout.steps) for layout in self.layouts),
            sum(layout.distance for layout in self.layouts),
            -sum(layout.largest for layout in self.layouts),
        )


def _greedy(job: Job, order: tuple[int, ...], strategy: int) -> Plan:
    boards: list[Board] = []
    root = Block(0, *job.usable)
    k = job.kerf
    for row in order:
        # Keep a virtual new sheet after the existing ones. Open it only when
        # no free block in any existing sheet accommodates either orientation.
        virtual = Board(k, [root])
        best: tuple[int, ...] | None = None
        choice: tuple[Board, Block, int, int, bool, bool] | None = None
        orientations = job.parts[row - 1].orientations()
        for board in [*boards, virtual]:
            if board is virtual and choice is not None:
                break
            for block in board.free:
                for w, h, turned in orientations:
                    dx, dy = block.w - w, block.h - h
                    if dx < 0 or dy < 0:
                        continue
                    waste = block.w * block.h - w * h
                    short = min(dx, dy)
                    spare_x, spare_y = max(0, dx - k) * block.h, max(0, dy - k) * block.w
                    exact_edges = int(dx == 0) + int(dy == 0)
                    score: tuple[int, ...]
                    if strategy == 0:
                        score = (waste, short, int(turned))
                        x_first = spare_x >= spare_y
                    elif strategy == 1:
                        score = (-exact_edges, short, waste, int(turned))
                        x_first = dx < dy
                    elif strategy == 2:
                        score = (max(dx, dy), short, waste, int(turned))
                        x_first = dx > dy
                    elif strategy == 3:
                        score = (-exact_edges, waste, short, int(turned))
                        x_first = block.h + w <= block.w + h
                    else:
                        # Preserve the requested grain when it fits. A tempting
                        # rotation on a fresh board can spoil the rest of a row.
                        score = (int(turned), waste, short)
                        x_first = spare_x >= spare_y if strategy == 4 else dx < dy
                    if best is None or score < best:
                        best = score
                        choice = board, block, w, h, turned, x_first
        if choice is None:
            raise RuntimeError("A validated part could not fit an empty sheet")
        selected, block, w, h, turned, x_first = choice
        if selected is virtual:
            boards.append(selected)
        selected.free.remove(block)
        selected.place(block, row, w, h, turned, x_first)
    return Plan(job, tuple(board.finish() for board in boards))


def _orders(job: Job) -> list[tuple[int, ...]]:
    rows = tuple(i for i, part in enumerate(job.parts, 1) for _ in range(part.qty))
    keys = (
        lambda p: (p.width * p.height, max(p.width, p.height)),
        lambda p: (max(p.width, p.height), min(p.width, p.height)),
        lambda p: (p.height, p.width),
        lambda p: (p.width, p.height),
        lambda p: (not p.rotate, min(p.width, p.height), max(p.width, p.height)),
    )
    orders: list[tuple[int, ...]] = []
    for key in keys:
        order = tuple(sorted(rows, key=lambda i: key(job.parts[i - 1]), reverse=True))
        if order not in orders:
            orders.append(order)
    return orders


def solve(job: Job) -> Result:
    orders = _orders(job)
    best: Result | None = None
    for order in orders:
        for strategy in range(6):
            candidate = _greedy(job, order, strategy)
            if best is not None and len(candidate.sheets) > len(best.layouts):
                continue
            result = Result(candidate, verify(candidate), "heuristic")
            if best is None or result.score < best.score:
                best = result
    if best is None:
        raise RuntimeError("No candidate plans")
    if len(best.layouts) == job.lower_bound:
        return Result(best.plan, best.layouts, "area")
    if job.count > EXACT_LIMIT:
        return best
    sheets: list[Sheet] = []
    for pattern in exact(job, orders[0]):
        board = Board(job.kerf, [])
        board.unfold(Block(0, *job.usable), pattern)
        sheets.append(board.finish())
    plan = Plan(job, tuple(sheets))
    optimal = Result(plan, verify(plan), "exact")
    if best.score < optimal.score:
        return Result(best.plan, best.layouts, "exact")
    if len(best.layouts) > len(optimal.layouts):
        return Result(plan, optimal.layouts, "exact", baseline=best.plan)
    return optimal
