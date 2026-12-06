#!/usr/bin/env python3
"""German interface guard for index.html.

English is the page as written; the German sits right next to it:
  static markup      data-de (text), data-de-html, data-de-title,
                     data-de-placeholder, data-de-aria, data-de-label, data-de-tip
  script-built text  bevTr('English', 'Deutsch')
  FAQ entries        q / answers next to qDe / answersDe

What this pins:
  * the language switch: ?lang=, then localStorage bev-lang, then the
    browser language; switching reloads the page;
  * coverage: every piece of visible English in the markup, and every
    title / placeholder / aria-label / info-tip, carries its German, or is
    marked data-i18n-skip (filled by a script, or English on purpose), or is
    one of the few words that read the same in both languages;
  * every FAQ entry has a German question and the same number of answers;
  * the German speaks to the reader with "du", never with "Sie";
  * the names kept in English on purpose (Time Interval, Modelled).

Run:  python3 scripts/test_german_ui.py
"""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "index.html").read_text(encoding="utf-8")
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)
        if detail:
            print("     " + detail.replace("\n", "\n     "))


# ---- 1. the switch -----------------------------------------------------------
check("lang toggle exists", 'id="langToggle"' in H)
check("resolver reads ?lang=", "new URLSearchParams(location.search).get('lang')" in H)
check("resolver reads localStorage bev-lang", "var KEY = 'bev-lang';" in H and "localStorage.getItem(KEY)" in H)
check("de* from navigator.language maps to de", "navigator.language" in H and "nav.indexOf('de') === 0 ? 'de' : 'en'" in H)
check("switching stores the choice and reloads",
      "localStorage.setItem(KEY, next)" in H and "location.replace(u.href)" in H)
check("bevTr, __bevLang, __bevSetLang and __bevApplyDe are exposed",
      all(s in H for s in ("window.bevTr = bevTr", "window.__bevLang", "window.__bevSetLang", "window.__bevApplyDe")))
apply_de = H[H.find("function applyDe(root)"):H.find("function paintToggle()")]
check("applyDe swaps every data-de* attribute",
      all(f"each('{a}'" in apply_de for a in ("data-de", "data-de-html", "data-de-title", "data-de-placeholder",
                                                "data-de-aria", "data-de-label", "data-de-tip")))
check("German month list has Okt and Mär", "'Okt'" in H and "'Mär'" in H)
check("wmYearFmt uses month-year, not a decimal year",
      "__bevMonthLabel" in H[H.find("function wmYearFmt"):H.find("function wmYearFmt") + 400])
check("German citation date reads 6. Dezember 2026", "'Dezember'" in H and "Number(m[3]) + '. ' + DE_FULL" in H)

# ---- 2. names ----------------------------------------------------------------
check("German nav has Rangliste and Quellen", 'data-de="Rangliste"' in H and 'data-de="Quellen"' in H)
check("Time Interval keeps its name in DE", 'data-de="Time Interval">Time Interval</a>' in H)
check("Modelled keeps its name in DE",
      '<span class="sh-proj" id="sharesModelledBadge" hidden>Modelled <span' in H)
check("Markets label is German", 'data-de="Märkte">Markets</label>' in H)
check("Shares lede names the class in German", "const CLASS_DE = {" in H)

# ---- 3. coverage of the markup ----------------------------------------------
# Words that read the same in German: codes, brand names, units, file types.
SAME_IN_BOTH = {
    "BEV Trajectories", "Auto", "@LeRaffl", "@leraffl.bsky.social", "GitHub", "FAQ", "Feedback",
    "BEV", "ICE", "PHEV", "HEV", "HYBRID", "PETROL", "DIESEL", "OTHERS/UNCATEGORIZED", "ICE↔BEV",
    "Tags", "Modelled", "Play", "▶ Play", "Zoom", "Region",
    "CSV", "CSV (EU)", "PNG", "SVG", "↓ PNG", "↓ CSV",
}
ATTR_PAIRS = (("title", "data-de-title"), ("placeholder", "data-de-placeholder"), ("aria-label", "data-de-aria"),
              ("data-tip", "data-de-tip"), ("label", "data-de-label"))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
WORD = re.compile(r"[A-Za-z]{3,}")


class Coverage(HTMLParser):
    """Visible English in the markup that has no German next to it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.missing = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        parent = self.stack[-1] if self.stack else {"cov": False, "skip": False, "cls": ""}
        cls = a.get("class") or ""
        node = {
            "tag": tag,
            "cov": parent["cov"] or "data-de" in a or "data-de-html" in a,
            # Scripts, drawings and code stay as they are; article titles are
            # the titles of English articles; data-i18n-skip is the opt-out.
            "skip": parent["skip"] or tag in ("script", "style", "svg", "code", "pre") or "data-i18n-skip" in a
                    or (tag == "h3" and "about-article-card" in parent["cls"]),
            "cls": cls,
        }
        if not node["skip"] and not node["cov"]:
            for attr, de in ATTR_PAIRS:
                v = a.get(attr)
                if v and de not in a and WORD.search(v) and v.strip() not in SAME_IN_BOTH:
                    self.missing.append((self.getpos()[0], f'<{tag} {attr}="{v[:70]}">'))
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        text = " ".join(data.split())
        if not text or not self.stack:
            return
        node = self.stack[-1]
        if node["skip"] or node["cov"] or not WORD.search(text) or text in SAME_IN_BOTH:
            return
        self.missing.append((self.getpos()[0], f"<{node['tag']}> {text[:70]}"))


body_at = H.index("<body")
cov = Coverage()
cov.feed(H[body_at:])
offset = H[:body_at].count("\n")
missing = [f"index.html:{line + offset}  {what}" for line, what in cov.missing]
check("every visible English text and tooltip in the markup has its German (data-de*), or data-i18n-skip",
      not missing,
      "Add the German next to it (data-de / data-de-html / data-de-title / -placeholder / -aria / -label / -tip),\n"
      "or data-i18n-skip if a script fills it or it stays English on purpose:\n" + "\n".join(missing[:40]))

# ---- 4. FAQ ------------------------------------------------------------------
faq_src = H[H.index("const FAQ_DATA = ["):H.index("\n];", H.index("const FAQ_DATA = [")) + 3]
n_entries = len(re.findall(r"\n  \{ tag: '", faq_src))
check(f"every FAQ entry has qDe and answersDe ({n_entries} entries)",
      n_entries > 0 and faq_src.count("\n    qDe: ") == n_entries and faq_src.count("\n    answersDe: [") == n_entries)
if shutil.which("node"):
    js = ("const ABBR_GLOSSARY = {X: 'y'};\n" + faq_src.replace("const FAQ_DATA =", "const FAQ_DATA =", 1)
          + "\nconsole.log(JSON.stringify(FAQ_DATA.map(e => [e.q, typeof e.qDe, (e.answers || []).length,"
            " Array.isArray(e.answersDe) ? e.answersDe.length : -1])));")
    res = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    if res.returncode == 0:
        rows = json.loads(res.stdout)
        bad = [q for q, t, n_en, n_de in rows if t != "string" or n_en != n_de]
        check("every FAQ answer has its German answer", not bad, "\n".join(bad))
    else:
        check("FAQ_DATA evaluates", False, res.stderr[-800:])
render = H[H.find("function renderFaq()"):H.find("function renderFaq()") + 1400]
check("renderFaq picks the German in DE", "item.qDe" in render and "item.answersDe" in render)

# ---- 5. tone -----------------------------------------------------------------
# Formal address shows up as a capitalised Sie / Ihr / Ihnen in mid-sentence
# (at the start of a sentence "Sie" / "Ihr" can mean "they" / "their").
formal = sorted(set(m.group(0) for m in re.finditer(r"[a-zäöüß,;]\s+(?:Sie|Ihnen|Ihre?[mnrs]?)\b", H)))
check("German speaks with du, never Sie / Ihr", not formal, "; ".join(formal[:20]))
check("German addresses the reader as du",
      len(re.findall(r"\b(du|dir|dich|dein|deine|deinem|deinen|deiner)\b", H)) >= 40)

if fails:
    print(f"\n{len(fails)} failed:")
    for n in fails:
        print(" -", n)
    sys.exit(1)
print("ok  german ui")
