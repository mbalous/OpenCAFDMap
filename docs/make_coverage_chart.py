r"""Coverage chart for the README (docs/images/coverage-light.svg / -dark.svg). Update GROUPS and rerun:
    python docs\make_coverage_chart.py

Per chassis family: a summary bar (unique CAFD ids across the family), then one bar per main series.
A CAFD id counts as covered when the package has BMW untrimmed names for it."""
import os
from xml.sax.saxutils import escape

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")
DATA = "definitions 2026.11.18.1"
# (family, ids with BMW names, unique CAFD ids, [(main series, chassis codes, ids with names, CAFD ids), ...])
GROUPS = [
    ("G-chassis", 120, 143, [
        ("G029", "G29", 57, 58),
        ("G042", "G42, G87", 53, 54),
        ("J029", "J29", 50, 51),
        ("G015", "G14-G16, F91-F93", 77, 79),
        ("G020", "G20-G23, G26/G28, G80-G83", 89, 93),
        ("G001", "G01/G02, F97/F98", 89, 94),
        ("G011", "G11/G12", 102, 108),
        ("G030", "G30-G32, F90", 93, 99),
        ("G038", "G38", 78, 84),
        ("G008", "G08", 76, 82),
        ("G005", "G05/G06/G18, F95/F96", 88, 98),
        ("G007", "G07/G09", 81, 92),
        ("G060", "G60/G61/G68/G90/G99", 4, 7),
        ("G070", "G70/G73", 3, 7),
        ("U006", "U06/U10-U12", 3, 8),
    ]),
    ("F-chassis", 240, 254, [
        ("F001", "F01-F04, F07, RR04-RR06", 130, 130),
        ("F010", "F06, F10-F13, F18", 127, 127),
        ("F025", "F25/F26", 87, 87),
        ("F030", "F30-F36, F80/F82/F83", 94, 94),
        ("F015", "F15/F16/F85/F86", 86, 87),
        ("F020", "F20-F23, F87", 79, 80),
        ("F045", "F39/F45/F46/F48/F49/F52", 52, 56),
        ("F056", "F54-F57, F60", 57, 64),
        ("F040", "F40/F44", 48, 54),
    ]),
]

THEMES = {
    "light": dict(surface="#fcfcfb", ink="#0b0b0b", ink2="#52514e", muted="#898781", grid="#e1e0d9",
                  axis="#c3c2b7", bar="#2a78d6", sum="#1b4f8f", dyn="#cfe0f5", sumdyn="#bfd2ec",
                  border="#e1e0d9", band="#f3f2ee"),
    "dark": dict(surface="#1a1a19", ink="#f0efec", ink2="#c3c2b7", muted="#898781", grid="#2c2c2a",
                 axis="#383835", bar="#3987e5", sum="#8bbcf5", dyn="#28384d", sumdyn="#334760",
                 border="#2c2c2a", band="#232322"),
}

W, PAD = 760, 24
LABEL_W = 250          # main series + chassis codes
BAR_X = PAD + LABEL_W
BAR_W = 330            # 100 %
ROW_H, BAR_H = 26, 14
SUM_H, SUM_BAR = 34, 18
GAP = 18               # space before each family
TOP = 104
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def bar_path(x, y, w, h, r=4, round_end=True):
    """Bar anchored square at the baseline (left); rounded at the right end unless another segment follows."""
    w = max(w, 2)
    r = min(r, w / 2, h / 2) if round_end else 0
    if not r:
        return f"M{x},{y} H{x + w} V{y + h} H{x} Z"
    return (f"M{x},{y} H{x + w - r} Q{x + w},{y} {x + w},{y + r} V{y + h - r} "
            f"Q{x + w},{y + h} {x + w - r},{y + h} H{x} Z")


def layout():
    """[(kind, y, label, sub, n, tot)] and the bottom y of the plot area."""
    items, y = [], TOP
    for gi, (fam, n, tot, rows) in enumerate(GROUPS):
        if gi:
            y += GAP
        items.append(("sum", y, fam, "all CAFD ids", n, tot))
        y += SUM_H
        for s, chassis, rn, rt in rows:
            items.append(("row", y, s, chassis, rn, rt))
            y += ROW_H
    return items, y


def svg(t):
    c = THEMES[t]
    items, bottom = layout()
    H = bottom + 110
    desc = "; ".join(f"{fam}: {n} of {tot} CAFD ids verified, the rest dynamically calculated ("
                     + ", ".join(f"{s} [{chassis}] {rn} of {rt}" for s, chassis, rn, rt in rows) + ")"
                     for fam, n, tot, rows in GROUPS)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="{FONT}" role="img" aria-labelledby="t d">',
         '<title id="t">Coding names by main series</title>',
         f'<desc id="d">Every CAFD is named in OpenLauncher: share of CAFD ids with verified BMW names, the rest '
         f'dynamically calculated. Main series are not E-Sys connection targets: F82 uses main series F030 and '
         f'E-Sys target F020. Counts do not guarantee coverage of every ECU or function. {escape(desc)}</desc>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["surface"]}" stroke="{c["border"]}"/>',
         f'<text x="{PAD}" y="34" font-size="17" font-weight="600" fill="{c["ink"]}">Coding names by main series</text>',
         f'<text x="{PAD}" y="56" font-size="13" fill="{c["ink2"]}">Every CAFD is named: BMW\'s own verified names '
         f'where they exist, dynamically calculated names for the rest</text>']
    # legend
    lx, ly = PAD, 72
    o.append(f'<rect x="{lx}" y="{ly}" width="12" height="12" rx="2" fill="{c["bar"]}"/>')
    o.append(f'<text x="{lx + 18}" y="{ly + 10.5}" font-size="12" fill="{c["ink2"]}">Verified BMW names</text>')
    lx2 = lx + 160
    o.append(f'<rect x="{lx2}" y="{ly}" width="12" height="12" rx="2" fill="{c["dyn"]}"/>')
    o.append(f'<text x="{lx2 + 18}" y="{ly + 10.5}" font-size="12" fill="{c["ink2"]}">Dynamically calculated by '
             f'OpenLauncher</text>')
    # family bands behind the summary rows
    for kind, y, *_ in items:
        if kind == "sum":
            o.append(f'<rect x="{PAD - 8}" y="{y - 7}" width="{W - 2 * PAD + 16}" height="{SUM_BAR + 14}" rx="6" '
                     f'fill="{c["band"]}"/>')
    y0, y1 = TOP - 10, bottom - 4
    for p in (0, 25, 50, 75, 100):
        x = BAR_X + BAR_W * p / 100
        o.append(f'<line x1="{x}" y1="{y0}" x2="{x}" y2="{y1}" stroke="{c["axis"] if p == 0 else c["grid"]}" '
                 f'stroke-width="1"/>')
        o.append(f'<text x="{x}" y="{y1 + 16}" font-size="11" fill="{c["muted"]}" text-anchor="middle">{p}%</text>')
    for kind, y, label, sub, n, tot in items:
        h = SUM_BAR if kind == "sum" else BAR_H
        cy = y + h / 2 + 4.5
        pct = round(100 * n / tot)
        w = BAR_W * n / tot
        if kind == "sum":
            o.append(f'<text x="{PAD}" y="{cy}" font-size="14.5" font-weight="700" fill="{c["ink"]}">{label}</text>')
            o.append(f'<text x="{PAD + 92}" y="{cy}" font-size="12.5" fill="{c["ink2"]}">{sub}</text>')
            fill, dyn, size, weight = c["sum"], c["sumdyn"], 13.5, "700"
        else:
            o.append(f'<text x="{PAD}" y="{cy}" font-size="13" font-weight="600" fill="{c["ink"]}">{label}</text>')
            o.append(f'<text x="{PAD + 46}" y="{cy}" font-size="11.5" fill="{c["ink2"]}">{escape(sub)}</text>')
            fill, dyn, size, weight = c["bar"], c["dyn"], 12, "400"
        # remainder first (full width, rounded end), verified share on top (square end where the remainder follows)
        o.append(f'<path d="{bar_path(BAR_X + 1, y, BAR_W - 1, h)}" fill="{dyn}"><title>{label} {escape(sub)}: '
                 f'{tot - n} of {tot} CAFD ids dynamically calculated</title></path>')
        if n:
            o.append(f'<path d="{bar_path(BAR_X + 1, y, w - 1, h, round_end=(n == tot))}" fill="{fill}"><title>'
                     f'{label} {escape(sub)}: {n} of {tot} CAFD ids with verified BMW names</title></path>')
        o.append(f'<text x="{BAR_X + BAR_W + 10}" y="{cy}" font-size="{size}" font-weight="{weight}" fill="{c["ink"]}">'
                 f'{pct}%<tspan dx="5" font-weight="400" fill="{c["muted"]}">{n} of {tot}</tspan></text>')
    fy = y1 + 38
    o.append(f'<text x="{PAD}" y="{fy}" font-size="11.5" fill="{c["ink2"]}">Bars count CAFD ids per main series, '
             f'not individual cars or all functions.</text>')
    o.append(f'<text x="{PAD}" y="{fy + 16}" font-size="11.5" fill="{c["ink2"]}">Main series are not E-Sys targets. '
             f'F82: main series F030 here, E-Sys target F020.</text>')
    o.append(f'<text x="{PAD}" y="{fy + 32}" font-size="11.5" fill="{c["ink2"]}">Family totals count each CAFD id once. '
             f'G060, G070 and U006 list only 7-8 CAFD ids; G045 and F070 (2-4 ids) are left out.</text>')
    o.append(f'<text x="{PAD}" y="{fy + 48}" font-size="11.5" fill="{c["muted"]}">Percentages: verified share. '
             f'Data: {DATA}.</text>')
    o.append('</svg>')
    return "\n".join(o) + "\n"


os.makedirs(OUT, exist_ok=True)
for t in THEMES:
    with open(os.path.join(OUT, f"coverage-{t}.svg"), "w", encoding="utf-8", newline="\n") as f:
        f.write(svg(t))
print("ok")
