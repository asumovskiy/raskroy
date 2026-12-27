import json
from dataclasses import replace
from functools import cache
from itertools import combinations
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from raskroy.exact import exact
from raskroy.model import Cut, Invalid, Job, Part, Piece, Plan, Sheet, job_from, read
from raskroy.server import examples
from raskroy.solver import _greedy, _orders, solve
from raskroy.verify import replay, verify


def brute_force_count(job: Job) -> int:
    """Tiny integer grids: try every cut coordinate, including useless ones.

    This test never constructs envelopes or uses the optimizer's area bound.
    Each recursive state describes a physical rectangle and required parts.
    """
    pieces = tuple(p for p in job.parts for _ in range(p.qty))

    @cache
    def fits(w: int, h: int, ids: tuple[int, ...]) -> bool:
        if sum(pieces[i].width * pieces[i].height for i in ids) > w * h:
            return False
        if len(ids) == 1:
            p = pieces[ids[0]]
            return (p.width <= w and p.height <= h) or (p.rotate and p.height <= w and p.width <= h)
        for n in range(1, len(ids)):
            for left in combinations(ids, n):
                right = tuple(i for i in ids if i not in left)
                for x in range(1, w - job.kerf):
                    if fits(x, h, left) and fits(w - x - job.kerf, h, right):
                        return True
                for y in range(1, h - job.kerf):
                    if fits(w, y, left) and fits(w, h - y - job.kerf, right):
                        return True
        return False

    @cache
    def count(ids: tuple[int, ...]) -> int:
        if not ids:
            return 0
        best = len(ids)
        for n in range(len(ids), 0, -1):
            for batch in combinations(ids, n):
                if batch[0] == ids[0] and fits(*job.usable, batch):
                    best = min(best, 1 + count(tuple(i for i in ids if i not in batch)))
                    if best == 1:
                        return best
        return best

    return count(tuple(range(len(pieces))))


@given(
    st.lists(
        st.tuples(st.integers(1, 6), st.integers(1, 5), st.booleans()), min_size=1, max_size=5
    ),
    st.integers(0, 2),
)
@settings(max_examples=130, deadline=None)
def test_subset_dp_agrees_with_grid_search(dims, k):
    j = Job(
        "Тест",
        8,
        7,
        k,
        1,
        tuple(Part(str(i), w, h, 1, turn) for i, (w, h, turn) in enumerate(dims)),
    )
    reference = brute_force_count(j)
    assert len(exact(j, tuple(range(1, len(dims) + 1)))) == reference
    assert len(solve(j).layouts) == reference
    assert j.lower_bound <= reference


@given(
    st.lists(
        st.tuples(st.integers(1, 250), st.integers(1, 131), st.integers(1, 4), st.booleans()),
        min_size=1,
        max_size=8,
    ),
    st.integers(0, 12),
)
@settings(max_examples=95, deadline=None)
def test_placements_have_clearance_and_survive_roundtrip(parts, k):
    job = Job(
        "Случайный", 270, 151, k, 10, tuple(Part(str(i), *part) for i, part in enumerate(parts))
    )
    result = solve(job)
    decoded = read(json.dumps(result.plan.document()))
    assert isinstance(decoded, Plan)
    assert decoded == result.plan and verify(decoded, job) == result.layouts
    assert len(result.layouts) >= job.lower_bound
    for layout in result.layouts:
        for _, rect in layout.pieces:
            assert rect.x >= 10 and rect.y >= 10
            assert rect.x + rect.w <= 260 and rect.y + rect.h <= 141
        for (_, a), (_, b) in combinations(layout.pieces, 2):
            assert (
                a.x + a.w + k <= b.x
                or b.x + b.w + k <= a.x
                or a.y + a.h + k <= b.y
                or b.y + b.h + k <= a.y
            )
        assert layout.sawdust + layout.product + sum(r.area for _, r in layout.unused) == 250 * 131
        for i, step in enumerate(layout.steps, 1):
            assert step.cut.source <= (i - 1) * 2


@pytest.mark.parametrize(
    ("index", "count", "proof"), [(0, 1, "area"), (1, 3, "area"), (2, 2, "exact"), (3, 1, "exact")]
)
def test_examples(index, count, proof):
    job = job_from(examples()[index])
    result = solve(job)
    assert solve(job) == result
    assert len(result.plan.sheets) == count and result.proof == proof
    assert sum(len(s.pieces) for s in result.layouts) == job.count


@pytest.mark.parametrize(("variant", "sheets", "length"), [("quick", 2, 7206), ("exact", 1, 6529)])
def test_published_maps_replay_against_the_same_order(variant, sheets, length):
    path = Path(__file__).resolve().parents[1] / "docs" / f"showcase-{variant}.json"
    plan = read(path.read_bytes())
    assert isinstance(plan, Plan)
    layouts = verify(plan, job_from(examples()[3]))
    assert len(layouts) == sheets
    assert sum(len(layout.steps) for layout in layouts) == 12
    assert sum(layout.distance for layout in layouts) == length


def test_exact_search_recovers_layout_all_greedy_candidates_missed():
    sizes = [
        (29, 40, True),
        (29, 43, False),
        (21, 41, False),
        (23, 23, True),
        (60, 39, False),
        (43, 34, False),
    ]
    j = Job(
        "Контроль",
        100,
        100,
        2,
        0,
        tuple(Part(str(i), w, h, 1, r) for i, (w, h, r) in enumerate(sizes)),
    )
    assert min(len(_greedy(j, order, s).sheets) for order in _orders(j) for s in range(6)) == 2
    result = solve(j)
    assert len(result.layouts) == 1 and result.proof == "exact"
    assert len(verify(result.plan)[0].pieces) == 6
    assert len(verify(result.baseline, j)) == 2


def test_width_of_saw_and_overhanging_final_trim():
    j = Job("Пропил", 100, 60, 0, 0, (Part("А", 50, 60, 2, False),))
    assert solve(j).score[:3] == (1, 1, 60)
    assert len(solve(replace(j, kerf=1)).layouts) == 2
    edge = replace(j, kerf=4, parts=(Part("Б", 99, 60, 1, False),))
    layout = solve(edge).layouts[0]
    assert layout.sawdust == 60 and not layout.unused
    assert layout.steps[0].second is None


def test_full_sheet_without_cuts_and_locked_grain():
    j = Job("А", 100, 60, 3, 0, (Part("А", 60, 100, 1, True),))
    assert solve(j).plan.sheets == (Sheet((), (Piece(0, 1, True),)),)
    landscape = replace(j, parts=(Part("А", 100, 60, 1, False),))
    with pytest.raises(Invalid, match="поворот запрещён"):
        replay(landscape, Sheet((), (Piece(0, 1, True),)))


def test_heuristic_never_claims_an_unproven_optimum():
    j = Job("Пример", 100, 100, 3, 0, (Part("А", 51, 51, 10, False),))
    result = solve(j)
    assert result.proof == "heuristic" and result.score[0] == 10 and j.lower_bound == 3


def test_input_limit_single_piece_sheets_and_maximum_plan_size():
    j = Job("Пример", 100, 100, 3, 0, (Part("Панель", 85, 95, 120, False),))
    result = solve(j)
    assert len(result.layouts) == 120
    assert read(json.dumps(result.plan.document(), indent=2)) == result.plan


@pytest.mark.parametrize(
    ("sheet", "message"),
    [
        (Sheet((), ()), "Пустой"),
        (Sheet((Cut(0, "x", 100),), (Piece(1, 1, False),)), "внутри"),
        (Sheet((Cut(0, "y", 5), Cut(0, "x", 50)), (Piece(1, 1, False),)), "недоступна"),
        (Sheet((Cut(0, "x", 50),), (Piece(1, 1, False), Piece(1, 1, False))), "уже занята"),
        (Sheet((Cut(0, "x", 50),), (Piece(1, 2, False),)), "Нет такой"),
        (Sheet((Cut(0, "x", 48),), (Piece(1, 1, False),)), "размеры"),
        (Sheet((Cut(0, "x", 50),), (Piece(1, 1, False),)), "нужно 2"),
    ],
)
def test_independent_replay_rejects_bad_plans(sheet, message):
    j = Job("Пример", 100, 100, 0, 0, (Part("А", 50, 100, 2, False),))
    with pytest.raises(Invalid, match=message):
        verify(Plan(j, (sheet,)))


def test_wrong_original_job():
    j = job_from(examples()[0])
    plan = solve(j).plan
    with pytest.raises(Invalid, match="отличается"):
        verify(plan, replace(j, kerf=4))


def test_direct_search_size_limit():
    with pytest.raises(ValueError, match="Exact solver"):
        exact(job_from(examples()[0]), tuple(range(10)))
