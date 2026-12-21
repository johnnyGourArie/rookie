"""One chart: the score with only the handbook, then with the calls, then with your answers."""
from __future__ import annotations

from html import escape

WIDTH, LEFT, RIGHT, ROW, BAR = 640, 208, 56, 44, 24
STYLE = """
  .surface { fill: #ffffff; }  .ink { fill: #191919; }  .quiet { fill: #666666; }
  .grid { stroke: #e7e7e7; }   .base { stroke: #c2c2c2; }  .bar { fill: #257de0; }
  @media (prefers-color-scheme: dark) {
    .surface { fill: #191919; }  .ink { fill: #efefef; }  .quiet { fill: #9c9c9c; }
    .grid { stroke: #303030; }   .base { stroke: #474747; }  .bar { fill: #338ced; }
  }
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; font-size: 13px; }
"""


def _bar(x: float, y: float, width: float) -> str:
    """Square at the baseline, 4px round at the data end."""
    r = min(4.0, width)
    return (f'<path class="bar" d="M{x},{y} h{width - r:.1f} q{r},0 {r},{r} v{BAR - 2 * r:.1f} '
            f'q0,{r} {-r},{r} h{-(width - r):.1f} z"/>')


def svg(rows: list, total: int, subtitle: str, stand_in: bool = False) -> str:
    """rows: [(label, calls passed)]. total: calls in each run."""
    top = 92 if stand_in else 72
    bottom = top + ROW * len(rows)
    height = bottom + 44
    plot = WIDTH - LEFT - RIGHT
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100) if total / s <= 5)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
           f'width="{WIDTH}" height="{height}" role="img" aria-label="'
           + escape("; ".join(f"{name}: {n} of {total}" for name, n in rows)) + '">',
           f"<style>{STYLE}</style>",
           f'<rect class="surface" width="{WIDTH}" height="{height}" rx="8"/>',
           '<text class="ink" x="24" y="32" style="font-size:17px;font-weight:600">'
           "Test calls passed</text>",
           f'<text class="quiet" x="24" y="52">{escape(subtitle)}</text>']
    if stand_in:
        out.append('<path fill="#fbb315" d="M24,75 l7,-12 l7,12 z"/>'
                   '<text class="ink" x="44" y="74" style="font-weight:600">'
                   "Scripted stand-in, not a real model. These numbers measure nothing.</text>")
    for tick in range(0, total + 1, step):
        x = LEFT + plot * tick / total
        if tick:
            out.append(f'<line class="grid" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}"/>')
        out.append(f'<text class="quiet" x="{x:.1f}" y="{bottom + 18}" text-anchor="middle">{tick}</text>')
    for i, (name, passed) in enumerate(rows):
        y = top + i * ROW + (ROW - BAR) / 2
        width = plot * passed / total
        out.append(f'<text class="ink" x="{LEFT - 12}" y="{y + 17}" text-anchor="end">{escape(name)}</text>')
        if width:
            out.append(_bar(LEFT, y, width))
        out.append(f'<text class="ink" x="{LEFT + width + 8:.1f}" y="{y + 17}" '
                   f'style="font-weight:600">{passed}</text>')
    out.append(f'<line class="base" x1="{LEFT}" y1="{top}" x2="{LEFT}" y2="{bottom}"/>')
    out.append(f'<text class="quiet" x="{LEFT + plot / 2}" y="{bottom + 36}" text-anchor="middle">'
               f"calls passed, out of {total}</text>")
    return "\n".join(out) + "\n</svg>\n"
