"""Reproduce the small-order comparison in docs/algorithm.md, without timings."""

import json
from collections import Counter
from random import Random

from raskroy.model import Job, Part
from raskroy.solver import solve
from raskroy.verify import verify


def study() -> dict[str, object]:
    rng = Random(9011)
    orders = 300
    sizes: Counter[tuple[int, int]] = Counter()
    proofs: Counter[str] = Counter()
    improved = 0
    for sample in range(orders):
        parts = tuple(
            Part(
                str(i + 1),
                rng.randrange(26, 87) * 10,
                rng.randrange(17, 59) * 10,
                1,
                rng.choice([True, False]),
            )
            for i in range(6)
        )
        job = Job(str(sample + 1), 1525, 1000, 3, 10, parts)
        result = solve(job)
        proofs[result.proof] += 1
        # solve() retains its greedy input only when the exact pass reduces
        # the number of sheets. Equal counts include secondary improvements.
        after = len(verify(result.plan, job))
        before = after if result.baseline is None else len(verify(result.baseline, job))
        if before > after:
            improved += 1
        sizes[before, after] += 1
        if not job.lower_bound <= after <= before or result.proof not in {"area", "exact"}:
            raise AssertionError(f"Unexpected result on job {sample + 1}")
    return {
        "orders": orders,
        "proof": dict(proofs),
        "greedy_to_optimal": {f"{a}->{b}": n for (a, b), n in sorted(sizes.items())},
        "improved": improved,
    }


if __name__ == "__main__":
    print(json.dumps(study(), indent=2))
