"""Draws the profile README artwork (contribution lettering and repository logos) as plain SVG."""
from __future__ import annotations

import base64
import datetime
import re
from html import escape

THEMES = {
    "dark": {"fg": "#e6edf3", "mute": "#8d96a0", "line": "#30363d", "accent": "#f2b84b", "cell": "#1c2129"},
    "light": {"fg": "#1f2328", "mute": "#59636e", "line": "#d1d9e0", "accent": "#e09f1f", "cell": "#e6e9ee"},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
WIDTH = 846
GLYPHS = {
    "J": "00001 00001 00001 00001 10001 10001 01110", "E": "11111 10000 10000 11110 10000 10000 11111",
    "T": "11111 00100 00100 00100 00100 00100 00100", "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001", "O": "01110 10001 10001 10001 10001 10001 01110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
}
# Column order and vertical offsets scatter a star-sorted row so it does not read as a ranking.
FIRST_ROW = ((2, 0, 1, 3), (18, 2, 13, 28))
OTHER_ROWS = ((3, 0, 4, 1, 2), (13, 0, 18, 4, 13))
ROW_WIDTHS = (165, 145)  # Logo image width in the first and later rows, on the 846px README column.
LEGEND_WIDTH = 94
INSET_LOGOS = {"lodash"}  # Square wordmarks that a circle would crop.


def svg(width: float, height: float, title: str, body: str, style: str = "") -> str:
    title = escape(title)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" role="img" aria-label="{title}">'
            f'<title>{title}</title><style>text{{font-family:{FONT}}}{style}</style>{body}</svg>\n')


def parse_contributions(html: str) -> tuple[str, list[tuple[datetime.date, int]]]:
    total = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    days = []
    for tag in re.findall(r"<td\b[^>]*>", html):
        date, level = re.search(r'data-date="([\d-]+)"', tag), re.search(r'data-level="(\d)"', tag)
        if date and level:
            days.append((datetime.date.fromisoformat(date[1]), int(level[1])))
    if not total or len(days) < 300:
        raise RuntimeError("Unexpected contribution calendar; preserving artwork.")
    return total[1], sorted(days)


def contribution_lettering(total: str, days: list[tuple[datetime.date, int]], word: str, name: str, role: str, theme: str) -> str:
    c = THEMES[theme]
    row = lambda day: (day.weekday() + 1) % 7
    start = days[0][0] - datetime.timedelta(row(days[0][0]))
    weeks = (days[-1][0] - start).days // 7 + 1
    step, top = WIDTH / weeks, 52
    left = (weeks - (len(word) * 6 - 1)) // 2
    lit = {(left + i * 6 + x, y) for i, ch in enumerate(word)
           for y, bits in enumerate(GLYPHS[ch].split()) for x, bit in enumerate(bits) if bit == "1"}
    height = round(top + 7 * step + 38)
    body = [f'<text x="0" y="28" class="n" fill="{c["fg"]}">{escape(name)}</text>',
            f'<text x="{WIDTH}" y="28" class="s" text-anchor="end" fill="{c["mute"]}">{escape(role)}</text>']
    for day, level in days:
        week, y = (day - start).days // 7, row(day)
        if (week, y) in lit:
            fill, opacity = c["accent"], (.86, .9, .94, .97, 1)[level]
        else:
            fill, opacity = (c["mute"], (0, .14, .2, .27, .34)[level]) if level else (c["cell"], 1)
        body.append(f'<rect x="{week * step + 1.5:.1f}" y="{top + y * step:.1f}" width="{step - 3:.1f}" height="{step - 3:.1f}" '
                    f'rx="2.5" fill="{fill}" opacity="{opacity}"/>')
    body.append(f'<text x="0" y="{height - 8}" class="s" fill="{c["mute"]}">{total} contributions in the last year</text>')
    # The media query follows the rendered image width, so phones get larger labels.
    return svg(WIDTH, height, f"{word}. {name}, {role}. 최근 1년 GitHub 기여 {total}회", "".join(body),
               ".n{font-size:19px;font-weight:600}.s{font-size:14px}@media(max-width:520px){.n{font-size:30px}.s{font-size:26px}}")


def format_stars(count: int) -> str:
    return f"{count / 1000:.1f}k" if count >= 1000 else str(count)


def logo_rows(repos: list[dict]) -> list[list[tuple[dict, int]]]:
    """Split star-sorted repositories into rows of (repository, vertical offset)."""
    ranked = sorted(repos, key=lambda r: (-r["stars"], r["name"]))
    chunks = [ranked[:4]] + [ranked[i:i + 5] for i in range(4, len(ranked), 5)]
    rows = []
    for index, chunk in enumerate(chunks):
        order, offsets = OTHER_ROWS if index else FIRST_ROW
        rows.append([(chunk[i], offset) for i, offset in zip(order, offsets) if i < len(chunk)])
    return rows


def _radius(stars: int) -> float:
    return 5.8 * max(stars, 60) ** .22


def row_height(row: list[tuple[dict, int]]) -> int:
    return round(max(offset + 2 * _radius(repo["stars"]) for repo, offset in row) + 63)


def display_name(full_name: str) -> str:
    owner, name = full_name.split("/")
    return owner if name == "primitives" else name  # Generic on its own; the owner is what people recognise.


def repository_logo(repo: dict, offset: int, width: int, height: int, avatar: bytes, theme: str) -> str:
    c, r, cx = THEMES[theme], _radius(repo["stars"]), width / 2
    cy, stars, name = offset + r + 2, format_stars(repo["stars"]), display_name(repo["name"])
    q, y = r * (.62 if repo["name"].split("/")[0] in INSET_LOGOS else 1), cy + r
    mime = "png" if avatar[:4] == b"\x89PNG" else "jpeg"
    body = [f'<clipPath id="c"><circle cx="{cx:g}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath>',
            f'<circle cx="{cx:g}" cy="{cy:.1f}" r="{r:.1f}" fill="#fff"/>',
            f'<image href="data:image/{mime};base64,{base64.b64encode(avatar).decode()}" x="{cx - q:.1f}" y="{cy - q:.1f}" '
            f'width="{2 * q:.1f}" height="{2 * q:.1f}" clip-path="url(#c)"/>',
            f'<circle cx="{cx:g}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="{c["line"]}"/>',
            f'<text x="{cx:g}" y="{y + 22:.1f}" class="n" text-anchor="middle" fill="{c["fg"]}">{escape(name)}</text>',
            f'<text x="{cx:g}" y="{y + 41:.1f}" class="s" text-anchor="middle" fill="{c["mute"]}">★ {stars}</text>']
    count = len(repo["categories"])
    body += [f'<circle cx="{cx + (i - (count - 1) / 2) * 11:.1f}" cy="{y + 55:.1f}" r="3.2" fill="{c["accent"]}"/>' for i in range(count)]
    # Largest font size that keeps the whole name inside the image; narrow letters count half.
    fit = width / (.66 * sum(.5 if ch in "fijlrt.-" else 1 for ch in name))
    return svg(width, height, f'{repo["name"]}, 스타 {stars}, 병합된 PR {len(repo["categories"])}개', "".join(body),
               f".n{{font-size:{min(14, fit):.0f}px;font-weight:500}}.s{{font-size:12px}}@media(max-width:130px){{.n{{font-size:{min(24, fit):.0f}px}}.s{{font-size:19px}}}}")


def dot_legend(theme: str) -> str:
    """Explains the dots the way GitHub's own contribution graph explains its shades."""
    c = THEMES[theme]
    body = f'<circle cx="9" cy="12" r="3.2" fill="{c["accent"]}"/><text x="18" y="16" fill="{c["mute"]}">1 merged PR</text>'
    return svg(LEGEND_WIDTH, 24, "점 하나는 병합된 PR 하나", body, "text{font-size:12px}")
