"""One chart: the score with only the handbook, then with the calls, then with your answers.

Each bar has two parts: everyday calls, and calls that need something the handbook doesn't say.
It has a dark background of its own, so it looks the same on a light page and on a dark one.
"""
from __future__ import annotations

from html import escape

WIDTH, LEFT, PLOT, ROW, BAR = 880, 266, 440, 58, 36
STYLE = """
  text { font-family: Rubik, system-ui, -apple-system, "Segoe UI", sans-serif; font-size: 17px; fill: #ffffff; }
  .back { fill: #0e1b4d; }  .track { fill: #25336b; }
  .everyday { fill: #5b84ff; }  .taught { fill: #ffd93b; }
  .title { font-size: 25px; font-weight: 700; }  .quiet { font-size: 15px; fill: #b9c5f0; }
  .part { font-weight: 600; fill: #0e1b4d; }  .total { font-size: 27px; font-weight: 700; }
"""


def svg(rows: list, total: int, subtitle: str, stand_in: bool = False, taught: int = 0) -> str:
    """rows: [(label, everyday calls passed, passed of those that need teaching)]. total: calls in
    each run. taught: how many of them need teaching."""
    top = 146 if stand_in else 112
    legend = top + ROW * len(rows) + 26
    height = legend + 30
    summary = "; ".join(f"{name}: {everyday + learned} of {total}, with {learned} of the {taught} that need teaching"
                        for name, everyday, learned in rows)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
           f'role="img" aria-label="{escape(summary)}">',
           f"<style>{STYLE}</style>",
           f'<rect class="back" width="{WIDTH}" height="{height}" rx="20"/>',
           '<text class="title" x="36" y="52">Test calls it got right</text>',
           f'<text class="quiet" x="36" y="80">{escape(subtitle)}</text>']
    if stand_in:
        out.append('<text x="36" y="118" class="taught">'
                   "A scripted stand-in took these calls, not a real model. The numbers measure nothing.</text>")
    for i, (name, everyday, learned) in enumerate(rows):
        y, x = top + i * ROW, LEFT
        middle = y + BAR / 2 + 6
        out.append(f'<text x="36" y="{middle:g}">{escape(name)}</text>')
        out.append(f'<clipPath id="row{i}"><rect x="{LEFT}" y="{y}" width="{PLOT}" height="{BAR}" rx="9"/></clipPath>')
        out.append(f'<g clip-path="url(#row{i})">'
                   f'<rect class="track" x="{LEFT}" y="{y}" width="{PLOT}" height="{BAR}"/>')
        for kind, passed in (("everyday", everyday), ("taught", learned)):
            width = PLOT * passed / total
            if passed:
                out.append(f'<rect class="{kind}" x="{x:.1f}" y="{y}" width="{width - 2:.1f}" height="{BAR}"/>')
                out.append(f'<text class="part" x="{x + width / 2 - 1:.1f}" y="{middle:g}" text-anchor="middle">'
                           f'{passed}</text>')
            x += width
        out.append("</g>")
        out.append(f'<text x="{LEFT + PLOT + 24}" y="{middle + 3:g}"><tspan class="total">{everyday + learned}</tspan>'
                   f'<tspan class="quiet"> of {total}</tspan></text>')
    x = 36
    for kind, name in (("everyday", f"everyday calls ({total - taught})"),
                       ("taught", f"calls that need something the handbook doesn't say ({taught})")):
        out.append(f'<rect class="{kind}" x="{x}" y="{legend - 12}" width="13" height="13" rx="4"/>'
                   f'<text class="quiet" x="{x + 21}" y="{legend}">{escape(name)}</text>')
        x += 190
    return "\n".join(out) + "\n</svg>\n"
