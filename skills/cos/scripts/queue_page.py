#!/usr/bin/env python3
"""Build the chief of staff queue page and the record's CURRENT STATE.

Every fact comes from items files, so a second run with the same files
writes the same page and record. The page carries the current report and
the earlier reports of the last few days (`--days`), each as a snapshot
picked from a strip of bars (one per report) or a row of date tabs (one
per report date, newest first and selected); the record carries the
current report only. Earlier reports are the other
`YYYY-MM-DD-*-items.json` files in the current items file's folder.

Each ask shows as one line (area, title, minutes) that opens to the full
ask, the recommendation and its links, with the reason behind "why". Each
area shows as one line, with the full text in a fold. An item's optional
`title` and an area's optional `short` give that line; without them the
line is the item, or the area text with links as plain labels, cut to fit.

The run stops, writing nothing, when the current report's stamp (Bangkok
time) is more than 2 minutes ahead of the clock, or when the current
report holds a string listed in the banned-strings file. An earlier
report that holds one is left off the page, with a warning. The
banned-strings file lives in the chief of staff's local folder, never in
this repo: it is a list of private names.

Items file (JSON): date, report, stamp, shown, counts[], notes[], log,
state_before[], state_after[] (a line that starts with two spaces is kept
as written, for sub-bullets), machine{name, budget, note},
areas[{name, state, text, short}],
items[{area, item, title, why, rec, mins, asks, record, links[{text, url}]}].
Text fields take `code`, **bold** and [text](url).
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

HEAD = '''<title>Chief of Staff Queue</title>
<meta name="claude:search" content="A private status page that lists what waits on the owner, in order, one short line each with the minutes it takes; tapping a line shows the recommendation, links and reason. A strip of bars shows how many asks were open at each report of the last two weeks, and a row of date tabs keeps one tab per report date; tapping a bar or a tab opens that report as a snapshot. Areas show as one line each; notes, areas in full and the machine budget fold away. Also called the owner queue, the to-do docket or the chief of staff report.">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* VOICE work: a docket read on a phone between meetings.
   IDEA a dispatcher's day sheet: today's sheet on top, earlier sheets kept on the same clipboard.
   PICTURE the strip of open asks per report over the last two weeks; each bar opens that report, each date tab that day's last one.
   COLOUR white ground, near-black ink, one teal for the report in view, amber for asks that age past a day.
   TYPE Instrument Sans for text, JetBrains Mono for numbers and stamps.
   LAYOUT one 720px column: title and stamp, the strip, date tabs, the docket of one-line asks, areas one line each, then folds. */
:root {
  --bg: #ffffff;
  --surface: #f5f8f9;
  --fg: #13212a;
  --muted: #5a6b75;
  --line: #dbe3e7;
  --accent: #0b6877;
  --accent-soft: #e0eff1;
  --bar: #c9d6dc;
  --age: #a35f00;
  --hold: #8a5300;
  --hold-soft: #f6e9d2;
  --stop: #a3261f;
  --font-text: "Instrument Sans", "Helvetica Neue", Arial, sans-serif;
  --font-data: "JetBrains Mono", ui-monospace, Menlo, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0e1518; --surface: #151f24; --fg: #e2ebee; --muted: #93a5ae; --line: #26353c;
    --accent: #62c4d2; --accent-soft: #173238; --bar: #34454d; --age: #e2a64f;
    --hold: #e2a64f; --hold-soft: #33280f; --stop: #f08a80;
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0e1518; --surface: #151f24; --fg: #e2ebee; --muted: #93a5ae; --line: #26353c;
  --accent: #62c4d2; --accent-soft: #173238; --bar: #34454d; --age: #e2a64f;
  --hold: #e2a64f; --hold-soft: #33280f; --stop: #f08a80;
  color-scheme: dark;
}
body {
  background: var(--bg); color: var(--fg);
  font-family: var(--font-text); font-size: 16px; line-height: 1.45;
  padding-block: 24px 56px;
  padding-left: max(5vw, 16px, env(safe-area-inset-left, 0px));
  padding-right: max(5vw, 16px, env(safe-area-inset-right, 0px));
}
.page { max-width: 720px; margin: 0 auto; display: flex; flex-direction: column; gap: 22px; }
.page > *, .strip > *, .rep > * { min-width: 0; }
header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px 16px; }
h1 { font-size: 32px; line-height: 1.05; letter-spacing: -0.02em; font-weight: 700; margin: 0; }
.stamp, .mono { font-family: var(--font-data); font-size: 13px; color: var(--muted); }
a { color: var(--accent); text-underline-offset: 3px; }
a:focus-visible, button:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 3px; }

.strip { display: flex; flex-direction: column; gap: 6px; }
.bars { position: relative; display: flex; align-items: flex-end; gap: 4px; height: 120px; overflow-x: auto; scrollbar-width: none; }
.bars button { flex: 1 0 30px; min-width: 30px; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: stretch; gap: 3px; padding: 0; border: 0; background: none; cursor: pointer; color: var(--muted); font: 500 13px var(--font-data); }
.bars .v { text-align: center; font-variant-numeric: tabular-nums; }
.bars .b { background: var(--bar); border-radius: 3px 3px 0 0; min-height: 3px; }
.bars .t { text-align: center; font: 12px/1.25 var(--font-data); color: var(--muted); white-space: nowrap; border-top: 1px solid var(--line); padding-top: 4px; }
.bars button.old .v { color: var(--age); }
.bars button[aria-pressed="true"] { color: var(--fg); }
.bars button[aria-pressed="true"] .b { background: var(--accent); }
.strip p { margin: 0; font-size: 13px; color: var(--muted); }

.days { position: relative; display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; padding: 2px 0; margin-bottom: -10px; }
.days button { flex: 0 0 auto; min-width: 64px; display: flex; flex-direction: column; align-items: center; padding: 5px 10px 4px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--muted); font: 500 12px var(--font-data); cursor: pointer; }
.days .c { font: 600 18px/1.2 var(--font-data); color: var(--fg); font-variant-numeric: tabular-nums; }
.days button.old .c { color: var(--age); }
.days button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: var(--bg); }
.days button[aria-pressed="true"] .c { color: var(--bg); }

.rep { display: flex; flex-direction: column; gap: 10px; }
.rep[hidden] { display: none; }
.rep-h { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
.rep-h h2 { font-size: 19px; line-height: 1.2; margin: 0; letter-spacing: -0.01em; }
.snap { font-size: 12px; padding: 1px 7px; border-radius: 3px; background: var(--hold-soft); color: var(--hold); }
.sum { display: flex; flex-wrap: wrap; gap: 2px 14px; font-size: 14px; color: var(--muted); }
.sum b { font-family: var(--font-data); font-weight: 600; color: var(--fg); font-variant-numeric: tabular-nums; }

ol.docket { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--line); }
ol.docket > li { border-bottom: 1px solid var(--line); }
ol.docket > li > details > summary { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; gap: 8px; align-items: baseline; padding: 10px 0; cursor: pointer; list-style: none; }
ol.docket > li > details > summary::-webkit-details-marker { display: none; }
.n { font: 500 13px var(--font-data); color: var(--muted); }
.what { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
details[open] > summary .what { white-space: normal; }
.what .item { font-weight: 600; }
.area { font: 500 11.5px var(--font-data); color: var(--accent); margin-right: 6px; white-space: nowrap; }
.mins { font: 500 12.5px var(--font-data); color: var(--muted); white-space: nowrap; }
.more { margin: -4px 0 0 26px; padding: 0 0 12px; display: flex; flex-direction: column; gap: 4px; font-size: 14.5px; }
.more p { margin: 0; }
.rec a { margin-left: 4px; }
.rec code, .fold code, .more code { font-family: var(--font-data); font-size: 12.5px; background: var(--surface); color: var(--fg); padding: 0 5px; border-radius: 3px; overflow-wrap: anywhere; }
li.next { background: var(--accent-soft); margin: 0 -10px; padding: 0 10px; border-radius: 6px; border-bottom-color: transparent; }
details.why summary { font-size: 13px; color: var(--muted); cursor: pointer; width: fit-content; list-style: none; }
details.why summary::-webkit-details-marker { display: none; }
details.why summary::before { content: "+ "; }
details.why[open] summary::before { content: "− "; }
details.why p { margin: 4px 0 0; font-size: 13.5px; color: var(--muted); max-width: 64ch; }

ul.areas { margin: 0; padding: 0; list-style: none; border-top: 1px solid var(--line); }
ul.areas > li { padding: 6px 0; font-size: 14px; border-bottom: 1px solid var(--line); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.areas .nm { font: 500 12.5px var(--font-data); margin-right: 8px; }
.areas .state { margin-right: 8px; }

details.fold { border-bottom: 1px solid var(--line); }
details.fold > summary { padding: 10px 0; cursor: pointer; font-weight: 600; font-size: 15px; list-style: none; }
details.fold > summary::-webkit-details-marker { display: none; }
details.fold > summary::before { content: "+ "; color: var(--muted); font-weight: 400; }
details.fold[open] > summary::before { content: "− "; }
details.fold > summary span { font: 13px var(--font-data); color: var(--muted); font-weight: 400; margin-left: 6px; }
.fold-body { display: flex; flex-direction: column; gap: 10px; padding: 0 0 14px; font-size: 15px; }
.fold-body p { margin: 0; max-width: 66ch; }
.fold ol.docket { border-top: 0; }
.state { font-size: 12px; padding: 0 6px; border-radius: 3px; border: 1px solid var(--line); color: var(--muted); }
.state.hold { background: var(--hold-soft); color: var(--hold); border-color: transparent; }
.budget { font: 13px var(--font-data); overflow-x: auto; white-space: nowrap; color: var(--muted); }
@media (max-width: 560px) {
  h1 { font-size: 27px; }
}
</style>
'''

SCRIPT = '''<script>
(() => {
  const reps = [...document.querySelectorAll("article.rep")];
  const bars = [...document.querySelectorAll(".bars button")];
  const tabs = [...document.querySelectorAll(".days button")];
  function show(id, push) {
    if (!reps.some(r => r.id === id)) id = reps[0].id;
    reps.forEach(r => { r.hidden = r.id !== id; });
    bars.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.r === id)));
    tabs.forEach(t => t.setAttribute("aria-pressed", String(t.dataset.d === id.slice(2, 12))));
    if (push) history.replaceState(null, "", "#" + id);
  }
  bars.forEach(b => b.addEventListener("click", () => show(b.dataset.r, true)));
  // Reports run newest first, so the first one on a tab's date is that day's last report.
  tabs.forEach(t => t.addEventListener("click", () => show(reps.find(r => r.id.slice(2, 12) === t.dataset.d).id, true)));
  addEventListener("hashchange", () => show(location.hash.slice(1), false));
  show(location.hash.slice(1), false);
  scrollTo(0, 0);
  const box = document.querySelector(".bars");
  const pressed = document.querySelector('.bars button[aria-pressed="true"]');
  if (box && pressed) box.scrollLeft = pressed.offsetLeft + pressed.offsetWidth - box.clientWidth;
  const row = document.querySelector(".days");
  const tab = document.querySelector('.days button[aria-pressed="true"]');
  if (row && tab) row.scrollLeft = tab.offsetLeft;
})();
</script>
'''

STAMP = re.compile(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})")
BANGKOK = ZoneInfo("Asia/Bangkok")
AHEAD = datetime.timedelta(minutes=2)  # how far a stamp may run ahead of the clock
OLDEST = re.compile(r"oldest \*\*(\d+) h\*\*")
AGING_H = 24
SAFE_URL = re.compile(r"(?:https?|t3-thread)://")


def die(msg):
    sys.exit(f"refuse: {msg}")


def read(path, *, newline=None):
    with open(path, encoding="utf-8", newline=newline) as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def inline(text):
    """Escape plain text, then turn `code`, **bold** and [text](url) into markup."""
    out = html.escape(text)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return re.sub(r"\[([^\]]+)\]\(((?:https?|t3-thread)://[^)\s]+)\)", r'<a href="\2">\1</a>', out)


def load_banned(path):
    if not os.path.isfile(path):
        die(f"no banned-strings file at {path}")
    lines = read(path).splitlines()
    banned = [l for l in lines if l.strip() and not l.startswith("# ")]
    if not banned:
        die(f"the banned-strings file at {path} is empty")
    return banned


def when(d):
    """The report's local time as (date, HH:MM), from its stamp; None when the stamp has no date and time."""
    m = STAMP.search(d.get("stamp", ""))
    if not m:
        return None
    datetime.datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M")  # raises ValueError on a bad date
    return m.group(1), m.group(2)


def strings(x):
    """Every string in a parsed items file."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def banned_hits(banned, d, rendered):
    """Banned strings in the items file's raw text, in that text with markup removed, or in its rendered HTML."""
    raw = "\n".join(strings(d))
    texts = [raw, rendered]
    for label in (r"\1", r"\1 \2"):
        texts.append(re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", label, raw).replace("**", "").replace("`", ""))
    return [b for b in banned if any(b in t for t in texts)]


def page_hits(banned, page):
    """Banned strings in rendered HTML or in the text a reader sees there (tags removed, entities unescaped)."""
    text = html.unescape(re.sub(r"<[^>]*>", "", page))
    return [b for b in banned if b in page or b in text]


def rep_id(d):
    date, hm = when(d)
    return f"r-{date}-{hm.replace(':', '')}"


def asks(d):
    return sum(i.get("asks", 1) for i in d["items"])


def oldest_h(d):
    for c in d.get("counts", []):
        m = OLDEST.search(c)
        if m:
            return int(m.group(1))
    return None


def tick(d):
    date, hm = when(d)
    day = datetime.date.fromisoformat(date).strftime("%a")
    return f"{day} {'am' if hm < '12:00' else 'pm'}"


def link(l):
    if SAFE_URL.match(l["url"]):
        return f'<a href="{html.escape(l["url"])}">{html.escape(l["text"])}</a>'
    return html.escape(l["text"])


def li(n, it):
    """One ask on one line (area, title, minutes) that opens to the full ask, the recommendation and links, with the reason behind "why".

    The first ask of a report is marked as the next one."""
    links = " ".join(link(l) for l in it.get("links", []))
    title = it.get("title") or it["item"]
    full = "" if title == it["item"] else f'<p>{inline(it["item"])}</p>'
    return f"""      <li{' class="next"' if n == 1 else ''}><details>
        <summary><span class="n">{n}</span><span class="what"><span class="area">{html.escape(it["area"])}</span><span class="item">{inline(title)}</span></span><span class="mins">{it["mins"]} min</span></summary>
        <div class="more">{full}<p class="rec">{inline(it["rec"])} {links}</p><details class="why"><summary>why</summary><p>{inline(it["why"])}</p></details></div>
      </details></li>"""


def fold(title, count, body):
    return f"""    <details class="fold">
      <summary>{title} <span>{count}</span></summary>
      <div class="fold-body">
{body}
      </div>
    </details>"""


def labels(text):
    """A markup text with each link reduced to its label."""
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r"\1", text)


def short_count(c):
    """A count line without its trailing parenthesis: 'oldest **35 h** (work thread)' becomes 'oldest **35 h**'."""
    return re.sub(r"\s*\(.*\)\s*$", "", c)


def build_report(d, current):
    items, shown = d["items"], d.get("shown", 8)
    date, hm = when(d)
    day = datetime.date.fromisoformat(date).strftime("%a %-d %b")
    kind = d["report"].removesuffix(" report")
    head = f'<h2>{html.escape(day)} · {html.escape(kind)}</h2><span class="mono">{html.escape(hm)} Bangkok</span>'
    if not current:
        head += '<span class="snap">snapshot</span>'
    summary = [f"<span><b>{asks(d)}</b> asks</span>"]
    counts = [c for c in d.get("counts", []) if not c.lower().startswith("open asks")]
    summary += [f"<span>{inline(short_count(c))}</span>" for c in counts]
    summary.append(f'<span>about <b>{sum(i["mins"] for i in items)}</b> min to clear</span>')
    nl = "\n"
    parts = [f"""  <article class="rep" id="{rep_id(d)}">
    <div class="rep-h">{head}</div>
    <div class="sum">{"".join(summary)}</div>
    <ol class="docket">
{nl.join(li(n + 1, it) for n, it in enumerate(items[:shown]))}
    </ol>"""]
    if len(items) > shown:
        rest = nl.join(li(n + 1, it) for n, it in enumerate(items) if n >= shown)
        parts.append(fold("More asks", len(items) - shown, f'        <ol class="docket" start="{shown + 1}">{nl}{rest}{nl}        </ol>'))
    areas = nl.join(
        f"""      <li><span class="nm">{html.escape(a["name"])}</span>{state(a)}<span>{inline(a.get("short") or labels(a["text"]))}</span></li>"""
        for a in d["areas"])
    parts.append(f'    <ul class="areas" aria-label="Areas">{nl}{areas}{nl}    </ul>')
    notes = [c for c in counts if short_count(c) != c] + d.get("notes", [])
    if notes:
        parts.append(fold("Notes", len(notes), nl.join(f"        <p>{inline(n)}</p>" for n in notes)))
    full = nl.join(f'        <p><b>{html.escape(a["name"])}</b>: {inline(a["text"])}</p>' for a in d["areas"])
    parts.append(fold("Areas in full", len(d["areas"]), full))
    m = d["machine"]
    parts.append(fold(f"Machine {html.escape(m['name'])}", "", f'        <div class="budget">{html.escape(m["budget"])}</div>{nl}        <p>{inline(m["note"])}</p>'))
    return nl.join(parts) + nl + "  </article>"


def state(a):
    """An area's state as a tag; an active area needs none."""
    if a["state"] == "active":
        return ""
    return f'<span class="state{" hold" if a["state"] == "hold" else ""}">{html.escape(a["state"])}</span>'


def build_strip(reports, days):
    top = max([asks(d) for d in reports] + [1])
    bars = []
    for d in reports:
        o = oldest_h(d)
        title = f"{tick(d)}: {asks(d)} asks" + (f", oldest {o} h" if o is not None else "")
        cls = ' class="old"' if o is not None and o > AGING_H else ""
        bars.append(f'<button type="button" data-r="{rep_id(d)}"{cls} aria-pressed="false" title="{html.escape(title)}">'
                    f'<span class="v">{asks(d)}</span><span class="b" style="height:{round(asks(d) / top * 50)}%"></span>'
                    f'<span class="t">{"<br>".join(html.escape(w) for w in tick(d).split())}</span></button>')
    return f"""  <section class="strip" aria-label="Open asks at each report">
    <div class="bars">{"".join(bars)}</div>
    <p>Open asks at each report, last {days} days, amber when the oldest waited over a day. Tap a bar or a date to open its report.</p>
  </section>"""


def build_tabs(reports):
    """One tab per report date, newest first and selected, with the asks open at that date's last report."""
    last = {}
    for d in reports:
        last[when(d)[0]] = d  # reports run oldest first, so the last one of each date wins
    tabs = []
    for n, date in enumerate(sorted(last, reverse=True)):
        d, o = last[date], oldest_h(last[date])
        label = datetime.date.fromisoformat(date).strftime("%a %-d")
        title = f"{label}: {asks(d)} asks at the last report" + (f", oldest {o} h" if o is not None else "")
        cls = ' class="old"' if o is not None and o > AGING_H else ""
        tabs.append(f'<button type="button" data-d="{date}"{cls} aria-pressed="{"true" if n == 0 else "false"}" title="{html.escape(title)}">'
                    f'{html.escape(label)}<span class="c">{asks(d)}</span></button>')
    return f'  <nav class="days" aria-label="Reports by date">{"".join(tabs)}</nav>'


def build_page(reports, days):
    """reports: oldest first; the last one is the current report."""
    cur = reports[-1]
    date, hm = when(cur)
    nl = "\n"
    body = nl.join(build_report(d, d is cur) for d in reversed(reports))
    return HEAD + f"""
<div class="page">
  <header>
    <h1>Chief of Staff Queue</h1>
    <span class="stamp">updated {html.escape(date)} {html.escape(hm)} Bangkok</span>
  </header>
{build_strip(reports, days)}
{build_tabs(reports)}
{body}
</div>
""" + SCRIPT


def load_history(current_path, cur, days, banned):
    """Earlier reports from the current items file's folder, within `days` days, oldest first."""
    last = datetime.date.fromisoformat(when(cur)[0])
    first = last - datetime.timedelta(days=days - 1)
    out = []
    folder = os.path.dirname(os.path.abspath(current_path))
    for p in sorted(glob.glob(os.path.join(glob.escape(folder), "????-??-??-*-items.json"))):
        if os.path.samefile(p, current_path):
            continue
        name = os.path.basename(p)
        try:
            if not first <= datetime.date.fromisoformat(name[:10]) <= last:
                continue
        except ValueError:
            pass  # a name that is not a date: its stamp decides below
        try:
            d = json.loads(read(p))
            if not when(d):
                raise ValueError("no date and time in its stamp")
            if not (first <= datetime.date.fromisoformat(when(d)[0]) and when(d) < when(cur)):
                continue
            rendered = build_report(d, False) + build_strip([d], days) + build_tabs([d])
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"warning: left off the page, not a report ({type(e).__name__}: {e}): {name}", file=sys.stderr)
            continue
        if banned_hits(banned, d, rendered) or page_hits(banned, rendered):
            print(f"warning: left off the page, banned strings: {name}", file=sys.stderr)
            continue
        out.append((name, d))
    out.sort(key=lambda nd: when(nd[1]))
    seen, uniq = {}, []
    for name, d in out:
        if rep_id(d) in seen:
            print(f"warning: left off the page, same time as {seen[rep_id(d)]}: {name}", file=sys.stderr)
            continue
        seen[rep_id(d)] = name
        uniq.append(d)
    return uniq


def bullet(text):
    """A state line is a bullet; one that starts with two spaces is kept as a sub-bullet."""
    return text if text.startswith("  ") else f"- {text}"


def build_state(d):
    items, shown = d["items"], d.get("shown", 8)
    lines = ["## CURRENT STATE", "", f'As of the {d["report"][0].lower() + d["report"][1:]}, {d["stamp"]}.', ""]
    lines += [bullet(b) for b in d.get("state_before", [])]
    lines.append(f"- Open owner asks ({len(items)}), in queue order; the page shows the first {min(shown, len(items))}:")
    lines += [f'  {n + 1}. {it["area"]}: {it["record"]}' for n, it in enumerate(items)]
    lines += [bullet(b) for b in d.get("state_after", [])]
    return "\n".join(lines) + "\n\n"


def build_record(d, old):
    """Keep the old header and Log, replace CURRENT STATE, add the log line once."""
    log = f'- {d["log"]}'
    tail = []
    if old is None:
        header = d.get("header", f'# Chief of staff record, {d["date"]}\n\nCommitted at each report and at handoff, not at every tick.\n')
        header = header.rstrip("\n") + "\n\n"
    else:
        state = re.search(r"^## CURRENT STATE[ \t]*\r?$", old, re.MULTILINE)
        log_heading = re.search(r"^## Log[ \t]*\r?$", old, re.MULTILINE)
        if not state:
            die("the record is missing ## CURRENT STATE")
        if not log_heading:
            die("the record is missing ## Log")
        if state.start() > log_heading.start():
            die("## CURRENT STATE must come before ## Log")
        header = old[:state.start()]
        tail = [l for l in old[log_heading.end():].splitlines() if l.strip() and l != log]
    return header + build_state(d) + "## Log\n\n" + "\n".join(tail + [log]) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--items", required=True, help="the current report's items file (JSON)")
    ap.add_argument("--record", required=True, help="the day's record file, rewritten in place")
    ap.add_argument("--page", required=True, help="where to write the queue page")
    ap.add_argument("--banned", required=True, help="file of strings that stop the run, one per line")
    ap.add_argument("--days", type=int, default=14, help="days of earlier reports the page keeps (default 14; 1 = today only)")
    ap.add_argument("--now", help="the clock as an ISO time with an offset, for tests (default: the real clock)")
    ap.add_argument("--dry", action="store_true", help="build and scan, write nothing")
    a = ap.parse_args()

    d = json.loads(read(a.items))
    missing = [k for k in ("date", "report", "stamp", "log", "items", "areas", "machine") if k not in d]
    if missing:
        die(f"the items file lacks {missing}")
    if a.days < 1:
        die("--days must be 1 or more")
    try:
        stamped = when(d)
    except ValueError as e:
        die(f"the current stamp has an impossible date or time: {e}")
    if not stamped:
        die("the current stamp has no date and time (YYYY-MM-DD HH:MM)")
    try:
        now = datetime.datetime.fromisoformat(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)
    except ValueError as e:
        die(f"--now is not an ISO time: {e}")
    if now.tzinfo is None:
        die("--now needs an offset, such as 2030-01-02T16:30+00:00")
    local = datetime.datetime.strptime(" ".join(stamped), "%Y-%m-%d %H:%M").replace(tzinfo=BANGKOK)
    if local - now > AHEAD:
        die(f"the current stamp {stamped[0]} {stamped[1]} Bangkok is ahead of the clock "
            f"({now.astimezone(BANGKOK):%Y-%m-%d %H:%M} Bangkok); stamp the report from the clock right before the build")
    banned = load_banned(a.banned)
    old = read(a.record, newline="") if os.path.exists(a.record) else None
    record = build_record(d, old)
    hits = banned_hits(banned, d, build_report(d, True) + build_state(d))
    if hits:
        die(f"banned strings in the current report: {hits}")
    reports = load_history(a.items, d, a.days, banned) + [d]
    page = build_page(reports, a.days)
    hits = page_hits(banned, page)
    if hits:
        die(f"banned strings in the page: {hits}")

    items = d["items"]
    print(f'{"dry" if a.dry else "wrote"}: items={len(items)} minutes={sum(i["mins"] for i in items)} '
          f'one_by_one={asks(d)} reports={len(reports)} page_bytes={len(page.encode())}')
    if a.dry:
        return
    write(a.page, page)
    write(a.record, record)


if __name__ == "__main__":
    main()
