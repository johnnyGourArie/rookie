"""One chart: the score with only the handbook, then with the calls, then with your answers.

Each bar has two parts: everyday calls, and calls that need something the handbook doesn't say.
"""
from __future__ import annotations

from html import escape

WIDTH, LEFT, RIGHT, ROW, BAR = 640, 208, 56, 44, 24
STYLE = """
  .surface { fill: #ffffff; }  .ink { fill: #191919; }  .quiet { fill: #666666; }
  .grid { stroke: #e7e7e7; }   .base { stroke: #c2c2c2; }
  .everyday { fill: #257de0; }  .taught { fill: #f47230; }
  @media (prefers-color-scheme: dark) {
    .surface { fill: #191919; }  .ink { fill: #efefef; }  .quiet { fill: #9c9c9c; }
    .grid { stroke: #303030; }   .base { stroke: #474747; }
    .everyday { fill: #338ced; }  .taught { fill: #e76624; }
  }
  .on-everyday { fill: #ffffff; font-weight: 600; }  .on-taught { fill: #191919; font-weight: 600; }
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; font-size: 13px; }
"""


def _bar(kind: str, x: float, y: float, width: float, end: bool) -> str:
    """Square at the baseline, 4px round at the data end."""
    r = min(4.0, width) if end else 0.0
    return (f'<path class="{kind}" d="M{x:.1f},{y} h{width - r:.1f} q{r},0 {r},{r} v{BAR - 2 * r:.1f} '
            f'q0,{r} {-r},{r} h{-(width - r):.1f} z"/>')


def svg(rows: list, total: int, subtitle: str, stand_in: bool = False, taught: int = 0) -> str:
    """rows: [(label, everyday calls passed, passed of those that need teaching)]. total: calls in
    each run. taught: how many of them need teaching."""
    top = 118 if stand_in else 98
    bottom = top + ROW * len(rows)
    height = bottom + 44
    plot = WIDTH - LEFT - RIGHT
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100) if total / s <= 5)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
           f'width="{WIDTH}" height="{height}" role="img" aria-label="'
           + escape("; ".join(f"{name}: {a + b} of {total}, with {b} of the {taught} that need teaching"
                              for name, a, b in rows)) + '">',
           f"<style>{STYLE}</style>",
           f'<rect class="surface" width="{WIDTH}" height="{height}" rx="8"/>',
           '<text class="ink" x="24" y="32" style="font-size:17px;font-weight:600">'
           "Test calls passed</text>",
           f'<text class="quiet" x="24" y="52">{escape(subtitle)}</text>']
    if stand_in:
        out.append('<path fill="#fbb315" d="M24,75 l7,-12 l7,12 z"/>'
                   '<text class="ink" x="44" y="74" style="font-weight:600">'
                   "Scripted stand-in, not a real model. These numbers measure nothing.</text>")
    x = 24
    for kind, name in (("everyday", f"everyday calls ({total - taught})"),
                       ("taught", f"calls that need something the handbook doesn't say ({taught})")):
        out.append(f'<rect class="{kind}" x="{x}" y="{top - 30}" width="10" height="10" rx="2"/>'
                   f'<text class="ink" x="{x + 16}" y="{top - 21}">{escape(name)}</text>')
        x += 148
    for tick in range(0, total + 1, step):
        x = LEFT + plot * tick / total
        if tick:
            out.append(f'<line class="grid" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}"/>')
        out.append(f'<text class="quiet" x="{x:.1f}" y="{bottom + 18}" text-anchor="middle">{tick}</text>')
    for i, (name, everyday, learned) in enumerate(rows):
        y = top + i * ROW + (ROW - BAR) / 2
        out.append(f'<text class="ink" x="{LEFT - 12}" y="{y + 17}" text-anchor="end">{escape(name)}</text>')
        x = LEFT
        for kind, passed, last in (("everyday", everyday, not learned), ("taught", learned, True)):
            width = plot * passed / total
            if width:
                gap = 2 if x > LEFT else 0          # a sliver of background between the two parts
                out.append(_bar(kind, x + gap, y, width - gap, last))
                out.append(f'<text class="on-{kind}" x="{x + gap + (width - gap) / 2:.1f}" y="{y + 17}" '
                           f'text-anchor="middle">{passed}</text>')
            x += width
        out.append(f'<text class="ink" x="{x + 8:.1f}" y="{y + 17}" '
                   f'style="font-weight:600">{everyday + learned}</text>')
    out.append(f'<line class="base" x1="{LEFT}" y1="{top}" x2="{LEFT}" y2="{bottom}"/>')
    out.append(f'<text class="quiet" x="{LEFT + plot / 2}" y="{bottom + 36}" text-anchor="middle">'
               f"calls passed, out of {total}</text>")
    return "\n".join(out) + "\n</svg>\n"
