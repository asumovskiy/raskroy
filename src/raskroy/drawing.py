"""A self-contained SVG for the CLI, printed cards and the interactive viewer."""

from __future__ import annotations

from html import escape

from .model import Job
from .verify import Layout, Rect

INK = "#252c2c"
BOARD = "#303c3b"
PAPER = "#f2ecdd"


def _rect(rect: Rect, scale: float) -> str:
    return (
        f'x="{rect.x * scale:.4f}" y="{rect.y * scale:.4f}" '
        f'width="{rect.w * scale:.4f}" height="{rect.h * scale:.4f}"'
    )


def _dimension(span: float, size: int, vertical: bool = False) -> str:
    transform = f'transform="translate(0 {span}) rotate(-90)"' if vertical else ""
    length = len(str(size)) * 6.3 + 10
    rule = ""
    if span > 2 * length + 12:
        rule = (
            f'<path d="M0 -26H{span / 2 - length} M{span / 2 + length} -26H{span}" '
            'fill="none" stroke="currentColor" stroke-width="1"/>'
        )
    return (
        f'<g {transform} color="#e2e7e3">{rule}'
        f'<path d="M0 -7V-35 M{span} -7V-35 M-5 -21l10 -10 M{span - 5} -21l10 -10" '
        'stroke="currentColor" fill="none" stroke-width="1.1"/>'
        f'<text x="{span / 2}" y="-20" font-size="18" fill="currentColor">{size}</text></g>'
    )


def _label(name: str, row: int, rect: Rect, scale: float, turned: bool) -> str:
    w, h = rect.w * scale, rect.h * scale
    if min(w, h) < 14:
        return ""
    vertical = h > 1.4 * w
    long, short = (h, w) if vertical else (w, h)
    half = min(1.0, long / 147, short / 108)
    transform = (
        f"translate({(rect.x + rect.w / 2) * scale:.3f} {(rect.y + rect.h / 2) * scale:.3f}) "
        f"rotate({-90 if vertical else 0})"
    )
    if half < 0.56:
        return f'<text transform="{transform}" y="5" font-size="14" fill="{INK}">{row}</text>'
    max_name = max(5, int(long / (12.8 * half)))
    display = name if len(name) <= max_name else name[: max_name - 1] + "…"
    # Keep a predictable area for dimensions even in long or upright pieces.
    dimensions = f"{rect.w} × {rect.h}"
    fs = min(20, (long / half - 6) / (len(dimensions) * 0.63))
    arrow = '<text x="27" y="-24" font-size="20">↻</text>' if turned else ""
    return (
        f'<g transform="{transform} scale({half:.4f})" fill="{INK}" pointer-events="none">'
        f'<circle cy="-30" r="14" fill="none" stroke="{INK}" stroke-width="1.4"/>'
        f'<text y="-24.5" font-size="16">{row}</text>{arrow}'
        f'<text y="8" font-family="Golos,Arial,sans-serif" font-size="19" '
        f'font-weight="500">{escape(display)}</text>'
        f'<text y="37" font-size="{fs:.2f}">{dimensions}</text></g>'
    )


def svg(job: Job, page: Layout, number: int) -> str:
    scale = 1000 / max(job.width, job.height)
    w, h = job.width * scale, job.height * scale
    key = f"sheet{number}"
    label = escape(f"{job.title}. Лист {number}, {job.width} × {job.height} мм")
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" class="cutmap" role="img" '
        f'aria-label="{label}" viewBox="-51 -49 {w + 69} {h + 71}" '
        'text-anchor="middle" font-family="PTMono,Consolas,monospace">',
        f"<title>{label}</title><defs>",
        f'<pattern id="{key}spare" width="8" height="8" patternUnits="userSpaceOnUse">',
        '<rect width="8" height="8" fill="#475351"/><path d="M-1 1L1 -1M0 8L8 0M7 9L9 7" '
        'stroke="#98a7a2" stroke-width="1.2"/></pattern>',
        "</defs>",
        f'<rect class="back" x="-51" y="-49" width="{w + 69}" height="{h + 71}" fill="{BOARD}"/>',
        _dimension(w, job.width),
        _dimension(h, job.height, True),
        f'<rect width="{w}" height="{h}" fill="#7e8e89" stroke="#bcc9c5" stroke-width=".9"/>',
        f'<rect {_rect(Rect(job.trim, job.trim, *job.usable), scale)} fill="{BOARD}"/>',
    ]
    for source, rect in page.unused:
        out.append(
            f'<g data-offcut="{source}"><title>Остаток №{source}: {rect.w} × {rect.h} мм</title>'
        )
        out.append(f'<rect {_rect(rect, scale)} fill="url(#{key}spare)"/>')
        if min(rect.w, rect.h) * scale > 65 and max(rect.w, rect.h) * scale > 160:
            x, y = (rect.x + rect.w / 2) * scale, (rect.y + rect.h / 2) * scale
            angle = -90 if rect.h > rect.w else 0
            out.append(
                f'<g transform="translate({x} {y}) rotate({angle})"><rect x="-70" y="-14" '
                'width="140" height="28" rx="2" fill="#34403e"/><text y="5" font-size="16" '
                f'fill="#fff">{rect.w} × {rect.h}</text></g>'
            )
        out.append("</g>")
    for part, rect in page.pieces:
        name = job.parts[part.part - 1].name
        out.extend(
            [
                f'<g class="panel" data-part="{part.part}" data-source="{part.source}">',
                f"<title>{part.part}. {escape(name)} · {rect.w} × {rect.h} мм · №{part.source}</title>",
                f'<rect {_rect(rect, scale)} class="face" fill="{PAPER}" '
                f'stroke="{BOARD}" stroke-width="1.25"/>',
                _label(name, part.part, rect, scale, part.turned),
                "</g>",
            ]
        )
    for i, step in enumerate(page.steps, 1):
        g = step.groove
        if step.cut.axis == "x":
            x = (g.x + g.w / 2) * scale
            line = f"M{x} {g.y * scale} v{g.h * scale}"
        else:
            y = (g.y + g.h / 2) * scale
            line = f"M{g.x * scale} {y} h{g.w * scale}"
        out.extend(
            [
                f'<g data-step="{i}" display="none" pointer-events="none">',
                f'<rect {_rect(step.block, scale)} stroke="#fffff8" fill="none" stroke-width="3"/>',
                f'<rect {_rect(step.first, scale)} fill="#efb873" opacity=".25"/>',
                f'<path d="{line}" stroke="#fff" stroke-width="8"/>',
                f'<path d="{line}" stroke="#b0351b" stroke-width="5" stroke-dasharray="15 5"/>',
                "</g>",
            ]
        )
    return "".join(out) + "</svg>"
