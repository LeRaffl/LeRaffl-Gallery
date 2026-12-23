"""The comparison card: net oil exporters against net oil importers (#548).

A 1080 x 1350 social card, sources/flyer/oil_trade_social.html. Observed
trailing-12-month BEV shares only, no fitted curve. Every figure follows the
rule of the region cards (region_card.weighted_share). Both groups are also
shown without their largest market (USA, China), because one country decides
each of them.

A net exporter produces at least as much oil as it consumes. The groups live
in snapshot_builder.GROUPS_STATIC; the source is in docs/architecture/42.
"""
from __future__ import annotations

import flyer
import model_card as mc
import region_card as rc
import social_card
from model_card import esc

SLUG = "oil_trade"
MONTHS = 60          # longest drawn line
LINE_WEIGHT = 0.98   # see line_months
LINES = (            # (group, left out, label, colour, dashed)
    ("oil_importers", None, "Oil importers", "#2c7a50", False),
    ("oil_importers", "China", "Importers without China", "#2c7a50", True),
    ("oil_exporters", "USA", "Exporters without USA", "#8a3b12", True),
    ("oil_exporters", None, "Oil exporters", "#8a3b12", False),
)


def line_months(groups: list[dict], t: str) -> int:
    """How far back the lines go: at most MONTHS, less if the members with
    data for all of it would be under LINE_WEIGHT of a group's weight. A
    member that joins later would bend the line."""
    for months in range(MONTHS, 12, -1):
        if all(sum(m["weight"] for m in _full(g["contrib"], t, months))
               >= LINE_WEIGHT * sum(m["weight"] for m in g["contrib"]) for g in groups):
            return months
    return 12


def _full(contrib: list[dict], t: str, months: int) -> list[dict]:
    return [m for m in contrib
            if all(rc.window_ending(m["rows"], mc._shift(t, -k)) for k in range(months))]


def load() -> list[dict]:
    main = {}
    for group in {g for g, *_ in LINES}:
        members, _, _ = rc.load_members(group)
        main[group] = (members, *rc.pick_common_end(members)[:2])
    # One month for all lines, or they are not comparable.
    t = min((m[1] for m in main.values() if m[1]), key=mc.month_index, default=None)
    if t is None:
        raise RuntimeError("no common 12-month window")
    out = []
    for group, without, label, colour, dashed in LINES:
        members, _, contrib = main[group]
        contrib = [m for m in contrib if m["country"] != without and rc.window_ending(m["rows"], t)]
        share = rc.weighted_share(contrib, t)
        if share is None:
            raise RuntimeError(f"no share for {label}")
        before = rc.weighted_share(contrib, mc._shift(t, -12))
        out.append({"label": label, "colour": colour, "dashed": dashed, "members": members,
                    "contrib": contrib, "t": t, "share": share,
                    "delta": None if before is None else share - before})
    months = line_months(out, t)
    for g in out:
        full = _full(g["contrib"], t, months)
        ends = [mc._shift(t, -k) for k in range(months - 1, -1, -1)]
        g["line"] = [(mc.month_index(p) / 12, rc.weighted_share(full, p)) for p in ends]
    return out


def chart(groups: list[dict], width: int = 960, height: int = 490) -> str:
    left, right, top, bottom = 58, 74, 14, 30
    xs = [x for g in groups for x, _ in g["line"]]
    x0, x1 = min(xs), max(xs)
    peak = max(y for g in groups for _, y in g["line"])
    ymax = next(m for m in (10, 20, 30, 35, 40, 60, 80, 100) if m >= peak * 1.05 or m == 100)
    px = lambda x: left + (width - left - right) * (x - x0) / (x1 - x0)  # noqa: E731
    py = lambda y: top + (height - top - bottom) * (1 - y / ymax)  # noqa: E731
    p = [f'<svg class="curve" viewBox="0 0 {width} {height}" role="img" '
         'aria-label="Battery-electric share of new cars, trailing 12 months">']
    step = 5 if ymax <= 35 else 10 if ymax <= 60 else 20
    for v in range(0, ymax + 1, step):
        p.append(f'<line class="cv-grid" x1="{left}" x2="{width - right}" y1="{py(v):.1f}" y2="{py(v):.1f}"/>'
                 f'<text x="{left - 8}" y="{py(v) + 5:.1f}" text-anchor="end">{v}%</text>')
    for year in range(int(x0) + 1, int(x1) + 1):
        p.append(f'<text x="{px(year):.1f}" y="{height - 6}" text-anchor="middle">{year}</text>')
    placed: list[float] = []
    for g in sorted(groups, key=lambda g: -g["share"]):
        pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in g["line"])
        dash = ' stroke-dasharray="9 7"' if g["dashed"] else ""
        p.append(f'<polyline points="{pts}" fill="none" stroke="{g["colour"]}" '
                 f'stroke-width="{3 if g["dashed"] else 5}" stroke-linejoin="round"{dash}/>')
        y = py(g["line"][-1][1]) + 6
        if placed and y - placed[-1] < 24:
            y = placed[-1] + 24
        placed.append(y)
        p.append(f'<text x="{width - right + 8}" y="{y:.1f}" style="fill:{g["colour"]};font-size:20px;'
                 f'font-weight:700">{mc.share(g["share"])}</text>')
    return "".join(p) + "</svg>"


def build(theme_href: str) -> str:
    groups = load()
    by = {g["label"]: g for g in groups}
    imp, exp = by["Oil importers"], by["Oil exporters"]
    t = exp["t"]
    month = mc.period_label(t, long=True)

    def head(g: dict) -> str:
        big = mc.share(g["share"]).removesuffix("%")
        delta = "" if g["delta"] is None else (
            f'<div class="oc-d">{esc(mc.points(g["delta"]))} pts in 12 months</div>')
        return (f'<div class="oc-h" style="color:{g["colour"]}"><div class="oc-k">{esc(g["label"])}</div>'
                f'<div class="sc-big" style="color:inherit">{esc(big)}<span>%</span></div>{delta}</div>')

    def key(g: dict) -> str:
        dash = ' stroke-dasharray="7 5"' if g["dashed"] else ""
        return (f'<span class="cv-leg-i"><svg class="cv-g" width="34" height="8"><line x1="0" x2="34" y1="4" y2="4" '
                f'stroke="{g["colour"]}" stroke-width="{3 if g["dashed"] else 5}"{dash}/></svg>{esc(g["label"])}</span>')

    rows = []
    for m in sorted(exp["contrib"], key=lambda m: -rc.window_ending(m["rows"], t)["share"]):
        s = rc.window_ending(m["rows"], t)["share"]
        flag = mc.flag_img(country=m["country"], cls="wc-flag")
        rows.append(f'<div class="oc-r"><span class="oc-n">{flag}{esc(m["country"])}</span>'
                    f'<span class="oc-t"><i style="width:{max(s, .4):.1f}%"></i></span>'
                    f'<b>{esc(mc.share(s))}</b></div>')
    # Every missing exporter, and importers big enough to matter (India).
    weight = sum(m["weight"] for m in imp["members"])
    missing = ([m["country"] for m in exp["members"] if m not in exp["contrib"]]
               + [m["country"] for m in imp["members"]
                  if m not in imp["contrib"] and m["weight"] > 0.05 * weight])
    note = (f'{len(imp["contrib"])} of {len(imp["members"])} importers and {len(exp["contrib"])} of '
            f'{len(exp["members"])} exporters in the Gallery have 12 full months to {month}'
            + (f' (among those missing: {", ".join(missing)})' if missing else "")
            + ". Weighted by registrations. Lines: countries with data for the whole period.")
    url = mc.SITE.replace("https://", "")
    qr = flyer.build_qr(f"{mc.SITE}/sources/flyer/{SLUG}_social.html", size=118)
    assets = theme_href.rsplit("/", 1)[0]
    return f"""<!doctype html>
<html lang="en" data-theme="light"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Oil exporters and oil importers social card</title>
<link rel="stylesheet" href="{esc(theme_href)}">
<style>{social_card.CSS}{CSS}</style></head>
<body data-slug="{SLUG}"><div class="sc-fit"><div class="sc-zoom"><div class="sc">
  <header class="sc-top"><div class="sc-name"><h1 class="oc-t1">Who sells oil, who buys EVs?</h1>
    <div class="sc-thr">Battery-electric share of new cars, 12 months to {esc(month)}</div></div><div class="sc-qr">{qr}</div></header>
  <div class="oc-heads">{head(imp)}{head(exp)}</div>
  <div class="sc-curve">{chart(groups)}<div class="cv-leg">{"".join(key(g) for g in groups)}</div></div>
  <div class="oc-list"><div class="sc-mshead">The oil exporters</div>{"".join(rows)}</div>
  <footer class="sc-foot"><div class="sc-foot-row"><div>Oil: production at or above consumption, Our World in Data 2024</div>
    <div><b>{esc(url)}</b> · @LeRaffl</div></div><div class="sc-cov">{esc(note)}</div>
    <div class="sc-gen">{esc(mc.generated_line(t))}</div></footer>
</div></div></div>
{social_card.BAR.format(brief="")}
<script>{social_card.FIT_JS}</script>
<script src="{esc(assets)}/flyer-png.js" defer></script>
</body></html>"""


CSS = """
.sc-top h1.oc-t1{font-size:54px}
.oc-heads{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:18px;flex-shrink:0}
.oc-k{font-size:25px;font-weight:600;margin-bottom:10px}
.oc-d{font-size:19px;margin-top:10px;color:#55534c}
.oc-list{margin-top:18px;flex-shrink:0}
.oc-r{display:grid;grid-template-columns:200px 1fr 80px;gap:14px;align-items:center;height:31px;font-size:20px}
.oc-n{display:flex;align-items:center;gap:10px}
.oc-t{height:14px;background:#f1efe9;border-radius:3px;overflow:hidden}
.oc-t i{display:block;height:100%;background:#8a3b12}
.oc-r b{text-align:right;font-variant-numeric:tabular-nums}
"""
