"""Build a drawing model for both WebAssembly and local CPython."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .drawing import svg
from .model import Invalid, Job, Plan, read
from .solver import Result, solve
from .verify import Layout, Rect, Step, verify


def _block(number: int, rect: Rect) -> dict[str, int]:
    return {"id": number, "x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h}


def _step(index: int, step: Step) -> dict[str, Any]:
    source = step.cut.source
    children = [_block(index * 2 - 1, step.first)]
    if step.second:
        children.append(_block(index * 2, step.second))
    return {
        "source": _block(source, step.block),
        "groove": asdict(step.groove),
        "at": step.cut.at,
        "axis": step.cut.axis,
        "length": step.length,
        "result": children,
    }


def _page(job: Job, layout: Layout, number: int) -> dict[str, Any]:
    pieces = [
        {
            **_block(p.source, rect),
            "part": p.part,
            "name": job.parts[p.part - 1].name,
            "turned": p.turned,
        }
        for p, rect in layout.pieces
    ]
    return {
        "drawing": svg(job, layout, number),
        "pieces": pieces,
        "unused": [_block(i, rect) for i, rect in sorted(layout.unused, key=lambda v: -v[1].area)],
        "steps": [_step(i, s) for i, s in enumerate(layout.steps, 1)],
        "used": layout.product,
        "sawdust": layout.sawdust,
        "distance": layout.distance,
    }


def summary(result: Result) -> dict[str, Any]:
    job = result.plan.job
    sheets = len(result.layouts)
    w, h = job.usable
    area = sheets * job.width * job.height
    trim = area - sheets * w * h
    used = sum(layout.product for layout in result.layouts)
    sawdust = sum(layout.sawdust for layout in result.layouts)
    return {
        "sheets": sheets,
        "pieces": job.count,
        "cuts": sum(len(layout.steps) for layout in result.layouts),
        "distance": sum(layout.distance for layout in result.layouts),
        "area": area,
        "used": used,
        "trim": trim,
        "sawdust": sawdust,
        "spare": area - used - trim - sawdust,
        "lower": job.lower_bound,
        "proof": result.proof,
    }


def process(data: str | bytes) -> Result:
    value = read(data)
    if isinstance(value, Plan):
        layouts = verify(value)
        proof = "area" if len(layouts) == value.job.lower_bound else "imported"
        return Result(value, layouts, proof)
    return solve(value)


def respond(data: str | bytes) -> str:
    try:
        result = process(data)
    except Invalid as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)
    payload: dict[str, object] = {
        "plan": result.plan.document(),
        "summary": summary(result),
        "pages": [_page(result.plan.job, layout, i) for i, layout in enumerate(result.layouts, 1)],
    }
    if result.baseline is not None:
        payload["baseline"] = result.baseline.document()
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
