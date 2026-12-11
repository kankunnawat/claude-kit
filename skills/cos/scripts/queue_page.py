#!/usr/bin/env python3
"""Build the chief of staff queue page and the record's CURRENT STATE.

Every fact comes from items files, so a second run with the same files
writes the same page and record. The page carries the current report and
the earlier reports of the last few days (`--days`), each as a snapshot
picked from a strip of bars; the record carries the current report only.
Earlier reports are the other `YYYY-MM-DD-*-items.json` files in the
current items file's folder.

The run stops, writing nothing, when the current report's stamp (Bangkok
time) is more than 2 minutes ahead of the clock, or when the current
report holds a string listed in the banned-strings file. An earlier
report that holds one is left off the page, with a warning. The
banned-strings file lives in the chief of staff's local folder, never in
this repo: it is a list of private names.

Items file (JSON): date, report, stamp, shown, counts[], notes[], log,
state_before[], state_after[] (a line that starts with two spaces is kept
as written, for sub-bullets), machine{name, budget, note},
areas[{name, state, text}],
items[{area, item, why, rec, mins, asks, record, links[{text, url}]}].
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
<meta name="claude:search" content="A private status page that lists what waits on the owner, in order, with a recommendation, a link and the minutes each item takes. A strip of bars shows how many asks were open at each report of the last two weeks; tapping a bar opens that report as a snapshot. Notes, areas and the machine budget fold away under the list. Also called the owner queue, the to-do docket or the chief of staff report.">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* VOICE work: a docket read on a phone between meetings.
   IDEA a dispatcher's day sheet: today's sheet on top, earlier sheets kept on the same clipboard.
   PICTURE the strip of open asks per report over the last two weeks; each bar opens that report.
   COLOUR white ground, near-black ink, one teal for the report in view, amber for asks that age past a day.
   TYPE Instrument Sans for text, JetBrains Mono for numbers and stamps.
   LAYOUT one 720px column: title and stamp, the strip, the docket of asks, then folded notes, areas and machine. */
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
.bars { position: relative; display: flex; align-items: flex-end; gap: 4px; height: 150px; overflow-x: auto; scrollbar-width: none; }
.bars button { flex: 1 0 30px; min-width: 30px; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: stretch; gap: 3px; padding: 0; border: 0; background: none; cursor: pointer; color: var(--muted); font: 500 13px var(--font-data); }
.bars .v { text-align: center; font-variant-numeric: tabular-nums; }
.bars .b { background: var(--bar); border-radius: 3px 3px 0 0; min-height: 3px; }
.bars .t { text-align: center; font: 12px/1.25 var(--font-data); color: var(--muted); white-space: nowrap; border-top: 1px solid var(--line); padding-top: 4px; }
.bars button.old .v { color: var(--age); }
.bars button[aria-pressed="true"] { color: var(--fg); }
.bars button[aria-pressed="true"] .b { background: var(--accent); }
.strip p { margin: 0; font-size: 13px; color: var(--muted); }

.rep { display: flex; flex-direction: column; gap: 14px; }
.rep[hidden] { display: none; }
.rep-h { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.rep-h h2 { font-size: 20px; line-height: 1.2; margin: 0; letter-spacing: -0.01em; }
.snap { font-size: 12px; padding: 1px 7px; border-radius: 3px; background: var(--hold-soft); color: var(--hold); }
.sum { display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 15px; }
.sum b { font-family: var(--font-data); font-weight: 500; font-variant-numeric: tabular-nums; }

ol.docket { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--line); }
ol.docket > li { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; gap: 2px 10px; padding: 12px 0; border-bottom: 1px solid var(--line); }
.n { font: 500 14px var(--font-data); color: var(--muted); padding-top: 1px; }
.what { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.what .item { font-weight: 600; }
.area { font: 500 12px var(--font-data); color: var(--accent); margin-right: 6px; white-space: nowrap; }
.rec { font-size: 15px; color: var(--muted); }
.rec code, .fold code { font-family: var(--font-data); font-size: 13px; background: var(--surface); color: var(--fg); padding: 0 5px; border-radius: 3px; overflow-wrap: anywhere; }
.rec a { margin-left: 4px; }
.mins { font: 500 13px var(--font-data); color: var(--muted); white-space: nowrap; padding-top: 2px; }
details.why summary { font-size: 13px; color: var(--muted); cursor: pointer; width: fit-content; list-style: none; }
details.why summary::before { content: "+ "; }
details.why[open] summary::before { content: "− "; }
details.why p { margin: 4px 0 0; font-size: 14px; color: var(--muted); max-width: 64ch; }

details.fold { border-bottom: 1px solid var(--line); }
details.fold > summary { padding: 10px 0; cursor: pointer; font-weight: 600; font-size: 15px; list-style: none; }
details.fold > summary::-webkit-details-marker { display: none; }
details.fold > summary::before { content: "+ "; color: var(--muted); font-weight: 400; }
details.fold[open] > summary::before { content: "− "; }
details.fold > summary span { font: 13px var(--font-data); color: var(--muted); font-weight: 400; margin-left: 6px; }
.fold-body { display: flex; flex-direction: column; gap: 10px; padding: 0 0 14px; font-size: 15px; }
.fold-body p { margin: 0; max-width: 66ch; }
.fold ol.docket { border-top: 0; }
dl.rows { margin: 0; display: flex; flex-direction: column; gap: 10px; }
dl.rows > div { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 2px 14px; }
dl.rows dt { font: 13.5px var(--font-data); display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }
dl.rows dd { margin: 0; min-width: 0; }
.state { font-size: 12px; padding: 0 6px; border-radius: 3px; border: 1px solid var(--line); color: var(--muted); }
.state.hold { background: var(--hold-soft); color: var(--hold); border-color: transparent; }
.budget { font: 13px var(--font-data); overflow-x: auto; white-space: nowrap; color: var(--muted); }
@media (max-width: 560px) {
  h1 { font-size: 27px; }
  dl.rows > div { grid-template-columns: minmax(0, 1fr); }
}
</style>
'''

SCRIPT = '''<script>
(() => {
  const reps = [...document.querySelectorAll("article.rep")];
  const bars = [...document.querySelectorAll(".bars button")];
  function show(id, push) {
    if (!reps.some(r => r.id === id)) id = reps[0].id;
    reps.forEach(r => { r.hidden = r.id !== id; });
    bars.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.r === id)));
    if (push) history.replaceState(null, "", "#" + id);
  }
  bars.forEach(b => b.addEventListener("click", () => show(b.dataset.r, true)));
  addEventListener("hashchange", () => show(location.hash.slice(1), false));
  show(location.hash.slice(1), false);
  scrollTo(0, 0);
  const box = document.querySelector(".bars");
  const pressed = document.querySelector('.bars button[aria-pressed="true"]');
  if (box && pressed) box.scrollLeft = pressed.offsetLeft + pressed.offsetWidth - box.clientWidth;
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


def read(path):
    with open(path, encoding="utf-8") as f:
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
    links = " ".join(link(l) for l in it.get("links", []))
    return f"""      <li>
        <span class="n">{n}</span>
        <div class="what">
          <div><span class="area">{html.escape(it["area"])}</span><span class="item">{inline(it["item"])}</span></div>
          <div class="rec">{inline(it["rec"])} {links}</div>
          <details class="why"><summary>why</summary><p>{inline(it["why"])}</p></details>
        </div>
        <span class="mins">{it["mins"]} min</span>
      </li>"""


def fold(title, count, body):
    return f"""    <details class="fold">
      <summary>{title} <span>{count}</span></summary>
      <div class="fold-body">
{body}
      </div>
    </details>"""


def build_report(d, current):
    items, shown = d["items"], d.get("shown", 8)
    date, hm = when(d)
    day = datetime.date.fromisoformat(date).strftime("%a %-d %b")
    kind = d["report"].removesuffix(" report")
    head = f'<h2>{html.escape(day)} · {html.escape(kind)}</h2><span class="mono">{html.escape(hm)} Bangkok</span>'
    if not current:
        head += '<span class="snap">snapshot</span>'
    summary = [f"<span><b>{asks(d)}</b> asks</span>"]
    summary += [f"<span>{inline(c)}</span>" for c in d.get("counts", []) if not c.lower().startswith("open asks")]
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
    if d.get("notes"):
        parts.append(fold("Notes", len(d["notes"]), nl.join(f"        <p>{inline(n)}</p>" for n in d["notes"])))
    areas = nl.join(
        f"""          <div><dt>{html.escape(a["name"])} <span class="state{' hold' if a["state"] == 'hold' else ''}">{html.escape(a["state"])}</span></dt><dd>{inline(a["text"])}</dd></div>"""
        for a in d["areas"])
    parts.append(fold("Areas", len(d["areas"]), f'        <dl class="rows">{nl}{areas}{nl}        </dl>'))
    m = d["machine"]
    parts.append(fold(f"Machine {html.escape(m['name'])}", "", f'        <div class="budget">{html.escape(m["budget"])}</div>{nl}        <p>{inline(m["note"])}</p>'))
    return nl.join(parts) + nl + "  </article>"


def build_strip(reports, days):
    top = max([asks(d) for d in reports] + [1])
    bars = []
    for d in reports:
        o = oldest_h(d)
        title = f"{tick(d)}: {asks(d)} asks" + (f", oldest {o} h" if o is not None else "")
        cls = ' class="old"' if o is not None and o > AGING_H else ""
        bars.append(f'<button type="button" data-r="{rep_id(d)}"{cls} aria-pressed="false" title="{html.escape(title)}">'
                    f'<span class="v">{asks(d)}</span><span class="b" style="height:{round(asks(d) / top * 62)}%"></span>'
                    f'<span class="t">{"<br>".join(html.escape(w) for w in tick(d).split())}</span></button>')
    return f"""  <section class="strip" aria-label="Open asks at each report">
    <div class="bars">{"".join(bars)}</div>
    <p>Open asks at each report over the last {days} days. An amber number means the oldest ask had waited over a day. Tap a bar to open that report.</p>
  </section>"""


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
{body}
</div>
""" + SCRIPT


def load_history(current_path, cur, days, banned):
    """Earlier reports from the current items file's folder, within `days` days, oldest first."""
    last = datetime.date.fromisoformat(when(cur)[0])
    first = last - datetime.timedelta(days=days - 1)
    out = []
    for p in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(current_path)), "????-??-??-*-items.json"))):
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
            rendered = build_report(d, False) + build_strip([d], days)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"warning: left off the page, not a report ({type(e).__name__}: {e}): {name}", file=sys.stderr)
            continue
        if banned_hits(banned, d, rendered):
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
    header = d.get("header", f'# Chief of staff record, {d["date"]}\n\nCommitted at each report and at handoff, not at every tick.\n')
    tail = []
    if old:
        if "## CURRENT STATE" not in old or "## Log" not in old:
            die("the record has no CURRENT STATE or no Log heading")
        header = old[:old.index("## CURRENT STATE")].rstrip("\n") + "\n"
        tail = [l for l in old[old.index("## Log"):].splitlines()[1:] if l.strip() and l != log]
    return header.rstrip("\n") + "\n\n" + build_state(d) + "## Log\n\n" + "\n".join(tail + [log]) + "\n"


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
    old = read(a.record) if os.path.exists(a.record) else ""
    record = build_record(d, old)
    hits = banned_hits(banned, d, build_report(d, True) + build_state(d))
    if hits:
        die(f"banned strings in the current report: {hits}")
    reports = load_history(a.items, d, a.days, banned) + [d]
    page = build_page(reports, a.days)
    hits = [b for b in banned if b in page]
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
