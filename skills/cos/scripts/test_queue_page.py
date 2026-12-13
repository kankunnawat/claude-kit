#!/usr/bin/env python3
"""Tests for queue_page.py. Run: python3 skills/cos/scripts/test_queue_page.py"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "queue_page.py")

# Runs the page's own script against a stand-in for the few DOM calls it makes, then clicks one date tab.
TAB_CLICK = """
const [script, reports, barIds, tabDays, day] = JSON.parse(process.argv[1]);
const button = dataset => {
  const attrs = {}, on = {};
  return { dataset, offsetLeft: 0, offsetWidth: 0, on, setAttribute: (k, v) => { attrs[k] = v; },
           getAttribute: k => attrs[k], addEventListener: (e, f) => { on[e] = f; } };
};
const reps = reports.map(id => ({ id, hidden: false }));
const bars = barIds.map(r => button({ r }));
const tabs = tabDays.map(d => button({ d }));
const pressed = list => list.find(b => b.getAttribute("aria-pressed") === "true");
const all = { "article.rep": reps, ".bars button": bars, ".days button": tabs };
const one = { ".bars": () => ({ clientWidth: 0 }), ".days": () => ({}),
              '.bars button[aria-pressed="true"]': () => pressed(bars), '.days button[aria-pressed="true"]': () => pressed(tabs) };
globalThis.document = {
  querySelectorAll: s => { if (!(s in all)) throw new Error("unexpected selector " + s); return all[s]; },
  querySelector: s => { if (!(s in one)) throw new Error("unexpected selector " + s); return one[s](); },
};
globalThis.location = { hash: "" };
globalThis.history = { replaceState: (a, b, h) => { location.hash = h; } };
globalThis.addEventListener = () => {};
globalThis.scrollTo = () => {};
eval(script);
const before = reps.filter(r => !r.hidden).map(r => r.id);
tabs.find(t => t.dataset.d === day).on.click();
console.log(JSON.stringify({ before, shown: reps.filter(r => !r.hidden).map(r => r.id), hash: location.hash,
  bar: pressed(bars).dataset.r, tab: pressed(tabs).dataset.d }));
"""

RECORD = """# Chief of staff record, 2030-01-02

Committed at each report and at handoff, not at every tick.
A line the brain adds to its header.

## CURRENT STATE

- Old state.

## Log

- 2030-01-02 01:00Z Morning report.
- 2030-01-02 05:00Z Unblock pass.
"""


NOW = "2030-01-02T16:31:00+00:00"  # one minute after the default stamp, 23:30 Bangkok


def items(n=10, **over):
    d = {
        "date": "2030-01-02",
        "report": "Evening report",
        "stamp": "2030-01-02 23:30 Bangkok (16:30Z)",
        "shown": 8,
        "counts": ["oldest **12 h**"],
        "notes": ["Not shown, 2 more."],
        "log": "2030-01-02 16:30Z Evening report.",
        "state_before": ["Holder: this thread."],
        "state_after": ["Answered, do not ask again: none."],
        "machine": {"name": "mac-a", "budget": "slots=4", "note": "Room for 4 sessions."},
        "areas": [{"name": "alpha", "state": "active", "text": "Lead runs. See [PR 1](https://example.org/1)."},
                  {"name": "beta", "state": "hold", "text": "On hold since 2030-01-01."}],
        "items": [{"area": "alpha", "item": f"Item {i} <b>", "why": "Because.", "rec": "Say `yes`.", "mins": 2,
                   "asks": 3, "record": f"record line {i}", "links": [{"text": "thread", "url": "https://example.org/t"}]}
                  for i in range(1, n + 1)],
    }
    d.update(over)
    return d


class QueuePage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.record = self.path("record.md", RECORD)
        self.banned = self.path("banned.txt", "# names that must not leave\nSecretCo\nnpm \n")
        self.page = os.path.join(self.dir.name, "page.html")

    def path(self, name, text):
        p = os.path.join(self.dir.name, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_script(self, data, *extra, banned=None, name="items.json", now=NOW):
        clock = ["--now", now] if now else []
        return subprocess.run(
            [sys.executable, SCRIPT, "--items", self.path(name, json.dumps(data)), "--record", self.record,
             "--page", self.page, "--banned", banned or self.banned, *clock, *extra],
            capture_output=True, text=True, check=False)

    def earlier(self, date, hm, report, **over):
        """An earlier report's items file, named the way the chief of staff names them."""
        d = items(2, date=date, report=report, stamp=f"{date} {hm} Bangkok", **over)
        kind = report.split()[0].lower()
        self.path(f"{date}-{kind}-items.json", json.dumps(d))

    def read(self, p):
        with open(p, encoding="utf-8") as f:
            return f.read()

    def test_page_shows_first_eight_and_counts_all(self):
        r = self.run_script(items(10))
        self.assertEqual(r.returncode, 0, r.stderr)
        page = self.read(self.page)
        self.assertEqual(page.count('<summary><span class="n">'), 10)
        self.assertEqual(page.index("More asks"), page.index("More asks <span>2</span>"))
        self.assertLess(page.index("Item 8 "), page.index("More asks"))
        self.assertLess(page.index("More asks"), page.index("Item 9 "))
        self.assertIn("<span><b>30</b> asks</span>", page)
        self.assertIn("about <b>20</b> min to clear", page)
        self.assertIn("<span>oldest <b>12 h</b></span>", page)
        self.assertIn("Item 1 &lt;b&gt;", page)
        self.assertIn("Say <code>yes</code>.", page)
        self.assertIn('<a href="https://example.org/1">PR 1</a>', page)
        self.assertIn('class="state hold"', page)
        self.assertIn("one_by_one=30", r.stdout)

    def test_record_keeps_header_and_log_and_lists_every_ask(self):
        self.run_script(items(10))
        rec = self.read(self.record)
        self.assertIn("A line the brain adds to its header.", rec)
        self.assertNotIn("Old state.", rec)
        self.assertIn("- Open owner asks (10), in queue order; the page shows the first 8:", rec)
        self.assertIn("  10. alpha: record line 10", rec)
        self.assertTrue(rec.endswith("- 2030-01-02 01:00Z Morning report.\n- 2030-01-02 05:00Z Unblock pass.\n"
                                     "- 2030-01-02 16:30Z Evening report.\n"))

    def test_state_line_with_two_spaces_stays_a_sub_bullet(self):
        self.run_script(items(1, state_after=["Retro.", "  - P1, a proposal."]))
        self.assertIn("- Retro.\n  - P1, a proposal.\n", self.read(self.record))

    def test_second_run_changes_nothing(self):
        self.run_script(items(10))
        first = (self.read(self.page), self.read(self.record))
        self.run_script(items(10))
        self.assertEqual(first, (self.read(self.page), self.read(self.record)))

    def test_banned_string_stops_the_run_and_writes_nothing(self):
        for field in ("state_after", "notes"):
            r = self.run_script(items(10, **{field: ["A word from SecretCo."]}))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("refuse: banned strings in the current report", r.stderr)
        self.assertFalse(os.path.exists(self.page))
        self.assertEqual(self.read(self.record), RECORD)

    def test_banned_string_keeps_its_trailing_space(self):
        self.assertEqual(self.run_script(items(2, notes=["the npm"])).returncode, 0)
        self.assertNotEqual(self.run_script(items(2, notes=["run npm install"])).returncode, 0)

    def test_old_log_lines_are_not_scanned(self):
        self.record = self.path("record.md", RECORD + "- 2030-01-02 06:00Z A line that names SecretCo.\n")
        self.assertEqual(self.run_script(items(2)).returncode, 0)

    def test_missing_or_empty_banned_file_stops_the_run(self):
        for banned in (os.path.join(self.dir.name, "none.txt"), self.path("empty.txt", "# only a comment\n")):
            r = self.run_script(items(2), banned=banned)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("refuse:", r.stderr)

    def test_items_file_without_a_required_key_stops_the_run(self):
        data = items(1)
        del data["items"]
        r = self.run_script(data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refuse: the items file lacks ['items']", r.stderr)

    def test_dry_run_writes_nothing(self):
        r = self.run_script(items(3), "--dry")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("dry:"))
        self.assertFalse(os.path.exists(self.page))
        self.assertEqual(self.read(self.record), RECORD)

    def test_new_record_gets_a_header(self):
        os.remove(self.record)
        self.run_script(items(1))
        self.assertTrue(self.read(self.record).startswith("# Chief of staff record, 2030-01-02\n"))

    def test_page_carries_earlier_reports_of_the_last_days_newest_first(self):
        self.earlier("2029-12-19", "08:00", "Morning report")  # 14 days before: left off by the default
        self.earlier("2029-12-20", "08:00", "Morning report")  # 13 days before: kept by the default
        self.earlier("2030-01-01", "23:30", "Evening report")
        self.earlier("2030-01-02", "08:00", "Morning report")
        self.earlier("2030-01-03", "08:00", "Morning report")  # after the current report: left off
        r = self.run_script(items(3), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reports=4", r.stdout)
        page = self.read(self.page)
        ids = ["r-2030-01-02-2330", "r-2030-01-02-0800", "r-2030-01-01-2330", "r-2029-12-20-0800"]
        starts = [page.index(f'<article class="rep" id="{i}">') for i in ids]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(page.count('<span class="snap">snapshot</span>'), 3)
        self.assertNotIn("snapshot", page[starts[0]:starts[1]])
        bars = [page.index(f'data-r="{i}"') for i in reversed(ids)]
        self.assertEqual(bars, sorted(bars))
        self.assertNotIn("2029-12-19", page)
        self.assertNotIn("2030-01-03", page)

    def test_days_one_keeps_today_only(self):
        self.earlier("2030-01-01", "23:30", "Evening report")
        self.earlier("2030-01-02", "08:00", "Morning report")
        r = self.run_script(items(3), "--days", "1", name="2030-01-02-evening-items.json")
        self.assertIn("reports=2", r.stdout)
        self.assertNotIn("r-2030-01-01-2330", self.read(self.page))

    def test_earlier_report_with_a_banned_string_is_left_off_not_fatal(self):
        self.earlier("2030-01-01", "23:30", "Evening report", notes=["A word from SecretCo."])
        self.earlier("2030-01-02", "08:00", "Morning report")
        r = self.run_script(items(3), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("left off the page, banned strings: 2030-01-01-evening-items.json", r.stderr)
        page = self.read(self.page)
        self.assertNotIn("SecretCo", page)
        self.assertIn("r-2030-01-02-0800", page)

    def test_unreadable_earlier_file_is_left_off_with_a_warning(self):
        self.path("2030-01-02-morning-items.json", "{not json")
        r = self.run_script(items(3), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stderr, r"not a report \(JSONDecodeError.*\): 2030-01-02-morning-items\.json")
        self.assertIn("reports=1", r.stdout)

    def test_record_ignores_earlier_reports(self):
        self.run_script(items(10))
        alone = self.read(self.record)
        self.record = self.path("record.md", RECORD)
        self.earlier("2030-01-02", "08:00", "Morning report", state_after=["From the morning."])
        self.run_script(items(10), name="2030-01-02-evening-items.json")
        self.assertEqual(alone, self.read(self.record))

    def test_aging_bar_is_marked(self):
        self.earlier("2030-01-02", "08:00", "Morning report", counts=["oldest **30 h**"])
        self.run_script(items(1), name="2030-01-02-evening-items.json")
        page = self.read(self.page)
        self.assertIn("old", self.bar(page, "r-2030-01-02-0800").get("class", ""))
        self.assertNotIn("old", self.bar(page, "r-2030-01-02-2330").get("class", ""))

    def bar(self, page, rid):
        """The attributes of the strip button that opens report `rid`."""
        m = re.search(rf'<button ([^>]*data-r="{rid}"[^>]*)>', page)
        self.assertIsNotNone(m, rid)
        return dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))

    def test_other_reports_are_hidden_even_though_rep_is_flex(self):
        self.earlier("2030-01-02", "08:00", "Morning report")
        self.run_script(items(1), name="2030-01-02-evening-items.json")
        page = self.read(self.page)
        self.assertRegex(page, r"\.rep\[hidden\]\s*\{\s*display:\s*none")
        self.assertIn("r.hidden = r.id !== id", page)

    def test_counts_notes_stay_and_open_asks_count_is_not_repeated(self):
        self.run_script(items(1, counts=["open asks **15**", "oldest **39 h** (board T-114)"]))
        page = self.read(self.page)
        self.assertIn('<div class="sum"><span><b>3</b> asks</span><span>oldest <b>39 h</b></span>', page)
        notes = page[page.index("<summary>Notes <span>2</span></summary>"):]
        self.assertIn("<p>oldest <b>39 h</b> (board T-114)</p>", notes[:notes.index("</details>")])
        self.assertNotIn("<b>15</b>", page)

    def test_banned_string_split_by_markup_stops_the_run(self):
        for text in ("Secret**Co**", "`Secret`Co", "[Secret](https://example.org/x)Co"):
            r = self.run_script(items(1, notes=[text]))
            self.assertNotEqual(r.returncode, 0, text)
            self.assertIn("banned strings in the current report", r.stderr)
            self.assertFalse(os.path.exists(self.page))

    def test_banned_string_in_a_field_the_page_never_shows_stops_the_run(self):
        data = items(1)
        data["items"][0]["links"] = [{"text": "thread", "url": "https://example.org/SecretCo"}]
        r = self.run_script(data)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refuse: banned strings in the current report", r.stderr)
        self.assertFalse(os.path.exists(self.page))

    def test_earlier_report_with_banned_string_split_by_markup_is_left_off(self):
        self.earlier("2030-01-01", "23:30", "Evening report", notes=["Secret**Co**"])
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("banned strings: 2030-01-01-evening-items.json", r.stderr)
        self.assertNotIn("r-2030-01-01-2330", self.read(self.page))

    def test_earlier_file_with_wrong_shape_is_left_off_not_fatal(self):
        bad = [{"date": "2030-01-02", "stamp": "2030-01-02 08:00 Bangkok"},
               dict(items(1), stamp="2030-01-02 09:00 Bangkok", items="none"),
               dict(items(1), stamp="2030-01-02 10:00 Bangkok", counts=[3]),
               dict(items(1), stamp="2030-13-02 10:00 Bangkok"),
               ["a", "list"]]
        for n, d in enumerate(bad):
            self.path(f"2030-01-02-bad{n}-items.json", json.dumps(d))
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr.count("not a report"), len(bad), r.stderr)
        self.assertIn("reports=1", r.stdout)

    def test_bar_labels_sit_inside_their_buttons(self):
        self.earlier("2030-01-02", "08:00", "Morning report")
        self.run_script(items(1), name="2030-01-02-evening-items.json")
        page = self.read(self.page)
        self.assertIn('<span class="t">Wed<br>am</span></button>', page)
        self.assertIn('<span class="t">Wed<br>pm</span></button>', page)
        self.assertNotIn('class="ticks"', page)

    def test_noon_is_pm(self):
        self.run_script(items(1, stamp="2030-01-02 12:00 Bangkok"))
        self.assertIn('<span class="t">Wed<br>pm</span>', self.read(self.page))

    def test_unsafe_link_scheme_is_shown_as_text(self):
        data = items(1, notes=['[x](https://example.org/a"onmouseover="b)'])
        data["items"][0]["links"] = [{"text": "run me", "url": "javascript:alert(1)"}]
        r = self.run_script(data)
        self.assertEqual(r.returncode, 0, r.stderr)
        page = self.read(self.page)
        self.assertNotIn("javascript:", page)
        self.assertIn("run me", page)
        self.assertNotIn('"onmouseover', page)
        self.assertIn("&quot;onmouseover=&quot;", page)

    def test_current_stamp_without_a_time_stops_the_run(self):
        r = self.run_script(items(1, stamp="2030-01-02 Bangkok"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no date and time", r.stderr)
        self.assertFalse(os.path.exists(self.page))

    def test_earlier_stamp_without_a_time_is_left_off_with_a_warning(self):
        self.path("2030-01-02-morning-items.json", json.dumps(items(1, stamp="2030-01-02 Bangkok")))
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no date and time in its stamp", r.stderr)
        self.assertIn("reports=1", r.stdout)

    def test_two_earlier_reports_at_the_same_time_keep_one_and_warn(self):
        self.earlier("2030-01-02", "08:00", "Morning report")
        self.path("2030-01-02-pass-items.json", json.dumps(items(2, stamp="2030-01-02 08:00 Bangkok")))
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("same time as", r.stderr)
        self.assertIn("reports=2", r.stdout)
        self.assertEqual(self.read(self.page).count('id="r-2030-01-02-0800"'), 1)

    def test_single_report_page_has_one_bar_and_no_snapshot(self):
        r = self.run_script(items(1))
        self.assertIn("reports=1", r.stdout)
        page = self.read(self.page)
        self.assertEqual(page.count('<article class="rep"'), 1)
        self.assertEqual(page.count('<button type="button" data-r='), 1)
        self.assertEqual(page.count('<button type="button" data-d='), 1)
        self.assertNotIn('class="snap"', page)

    def test_old_files_outside_the_window_are_skipped_without_a_warning(self):
        self.path("2029-12-01-evening-items.json", json.dumps(items(1, stamp="2029-12-01 Bangkok")))
        self.path("2029-12-02-evening-items.json", "{not json")
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")

    def test_window_follows_the_stamp_date_not_the_date_field(self):
        self.earlier("2030-01-01", "23:30", "Evening report")
        r = self.run_script(items(1, date="2 Jan 2030"), "--days", "2", name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("r-2030-01-01-2330", self.read(self.page))

    def test_current_stamp_with_an_impossible_date_is_refused_cleanly(self):
        r = self.run_script(items(1, stamp="2030-02-30 10:00 Bangkok"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("impossible date", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(os.path.exists(self.page))

    def test_stamp_more_than_two_minutes_ahead_of_the_clock_stops_the_run(self):
        r = self.run_script(items(1), now="2030-01-02T16:27:59+00:00")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ahead of the clock", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(os.path.exists(self.page))
        self.assertEqual(self.read(self.record), RECORD)

    def test_stamp_two_minutes_ahead_of_the_clock_is_accepted(self):
        r = self.run_script(items(1), now="2030-01-02T16:28:00+00:00")
        self.assertEqual(r.returncode, 0, r.stderr)

    def bangkok_stamp(self, minutes_ahead=0):
        """A stamp at the real clock's Bangkok minute, moved by minutes_ahead."""
        t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7)))
        t += datetime.timedelta(minutes=minutes_ahead)
        return f"{t:%Y-%m-%d %H:%M} Bangkok"

    def test_real_clock_accepts_a_stamp_taken_from_it(self):
        r = self.run_script(items(1, stamp=self.bangkok_stamp()), now=None)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_real_clock_refuses_a_stamp_ten_minutes_ahead(self):
        r = self.run_script(items(1, stamp=self.bangkok_stamp(10)), now=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ahead of the clock", r.stderr)
        self.assertFalse(os.path.exists(self.page))

    def test_now_without_an_offset_is_refused(self):
        r = self.run_script(items(1), now="2030-01-02T16:31:00")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("needs an offset", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_now_that_is_not_a_time_is_refused(self):
        r = self.run_script(items(1), now="garbage")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--now is not an ISO time", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def tabs(self, page):
        """The date tabs in page order, each as (date, attributes, inner HTML)."""
        nav = re.search(r'<nav class="days"[^>]*>(.*?)</nav>', page)
        self.assertIsNotNone(nav)
        return [(m.group(1), dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(2))), m.group(3))
                for m in re.finditer(r'<button type="button" data-d="([^"]+)"([^>]*)>(.*?)</button>', nav.group(1))]

    def test_one_tab_per_report_date_newest_first_and_selected(self):
        self.earlier("2029-12-31", "23:30", "Evening report", counts=["oldest **30 h**"])
        self.earlier("2030-01-01", "08:00", "Morning report")
        self.earlier("2030-01-01", "23:30", "Evening report", items=items(1)["items"])
        self.earlier("2030-01-02", "08:00", "Morning report")
        r = self.run_script(items(3), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reports=5", r.stdout)
        tabs = self.tabs(self.read(self.page))
        self.assertEqual([date for date, _, _ in tabs], ["2030-01-02", "2030-01-01", "2029-12-31"])
        self.assertEqual([a["aria-pressed"] for _, a, _ in tabs], ["true", "false", "false"])
        # Each tab counts the asks open at its date's last report: 9 tonight, 3 at the 1 Jan evening report.
        self.assertEqual([inner for _, _, inner in tabs][:2], ['Wed 2<span class="c">9</span>', 'Tue 1<span class="c">3</span>'])
        self.assertEqual([a.get("class", "") for _, a, _ in tabs], ["", "", "old"])

    def asks_on_page(self, page):
        """Each ask of the current report as (li attributes, summary HTML, body HTML)."""
        return re.findall(r'<li([^>]*)><details([^>]*)>\s*<summary>(.*?)</summary>\s*(.*?)\s*</details></li>', page, re.DOTALL)

    def test_each_ask_is_one_line_with_the_reason_behind_why(self):
        data = items(2)
        data["items"][0]["title"] = "Short one"
        self.run_script(data)
        page = self.read(self.page)
        rows = self.asks_on_page(page)
        self.assertEqual(len(rows), 2)
        for n, (li_attrs, details_attrs, summary, body) in enumerate(rows, 1):
            self.assertEqual(details_attrs, "", "an ask starts closed, as its one line")
            self.assertRegex(summary, rf'^<span class="n">{n}</span><span class="what"><span class="area">alpha</span>'
                                      r'<span class="item">[^<]*</span></span><span class="mins">2 min</span>$')
            self.assertTrue(body.startswith('<div class="more">'), body)
            self.assertIn('<p class="rec">Say <code>yes</code>. <a href="https://example.org/t">thread</a></p>', body)
            self.assertTrue(body.endswith('<details class="why"><summary>why</summary><p>Because.</p></details></div>'), body)
        self.assertEqual([li_attrs for li_attrs, _, _, _ in rows], [' class="next"', ""])
        self.assertIn('<span class="item">Short one</span>', rows[0][2])
        self.assertIn("<p>Item 1 &lt;b&gt;</p>", rows[0][3])
        self.assertIn('<span class="item">Item 2 &lt;b&gt;</span>', rows[1][2])
        self.assertNotIn("Item 2", rows[1][3])
        self.assertRegex(page, r"\n\.what \{[^}]*white-space: nowrap;[^}]*text-overflow: ellipsis;")

    def test_each_area_is_one_line_with_the_full_text_in_a_fold(self):
        areas = items(1)["areas"] + [{"name": "gamma", "state": "active", "text": "A long text. More.", "short": "Short line"}]
        self.run_script(items(1, areas=areas))
        page = self.read(self.page)
        ul = re.search(r'<ul class="areas" aria-label="Areas">\s*(.*?)\s*</ul>', page, re.DOTALL)
        self.assertIsNotNone(ul)
        self.assertEqual(re.split(r"\s*\n\s*", ul.group(1)), [
            '<li><span class="nm">alpha</span><span>Lead runs. See PR 1.</span></li>',
            '<li><span class="nm">beta</span><span class="state hold">hold</span><span>On hold since 2030-01-01.</span></li>',
            '<li><span class="nm">gamma</span><span>Short line</span></li>'])
        self.assertRegex(page, r"\nul\.areas > li \{[^}]*white-space: nowrap;[^}]*text-overflow: ellipsis;")
        fold = page[page.index("<summary>Areas in full <span>3</span></summary>"):]
        fold = fold[:fold.index("</details>")]
        self.assertIn('<p><b>alpha</b>: Lead runs. See <a href="https://example.org/1">PR 1</a>.</p>', fold)
        self.assertIn("<p><b>gamma</b>: A long text. More.</p>", fold)

    def test_opening_a_tab_shows_that_dates_last_report(self):
        self.earlier("2030-01-01", "08:00", "Morning report")
        self.earlier("2030-01-01", "23:30", "Evening report")
        self.earlier("2030-01-02", "08:00", "Morning report")
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        page = self.read(self.page)
        script = re.search(r"<script>(.*)</script>", page, re.DOTALL).group(1)
        reports = re.findall(r'<article class="rep" id="([^"]+)">', page)
        bars = re.findall(r'<button type="button" data-r="([^"]+)"', page)
        tabs = [date for date, _, _ in self.tabs(page)]
        node = shutil.which("node")
        self.assertIsNotNone(node, "this test runs the page script in Node; install Node")
        out = subprocess.run([node, "-e", TAB_CLICK, json.dumps([script, reports, bars, tabs, "2030-01-01"])],
                             capture_output=True, text=True, check=False)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), {
            "before": ["r-2030-01-02-2330"], "shown": ["r-2030-01-01-2330"], "hash": "#r-2030-01-01-2330",
            "bar": "r-2030-01-01-2330", "tab": "2030-01-01"})

    def test_link_markup_that_hides_a_banned_string_until_rendered_stops_the_run(self):
        areas = [{"name": "alpha", "state": "active", "text": "[[Secret](a)](https://example.org)Co"}]
        r = self.run_script(items(1, areas=areas))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refuse: banned strings in the page: ['SecretCo']", r.stderr)
        self.assertFalse(os.path.exists(self.page))
        self.assertEqual(self.read(self.record), RECORD)

    def test_earlier_report_that_renders_a_banned_string_is_left_off_not_fatal(self):
        areas = [{"name": "alpha", "state": "active", "text": "[[Secret](a)](https://example.org)Co"}]
        self.earlier("2030-01-01", "23:30", "Evening report", areas=areas)
        r = self.run_script(items(1), name="2030-01-02-evening-items.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("left off the page, banned strings: 2030-01-01-evening-items.json", r.stderr)
        self.assertNotIn("r-2030-01-01-2330", self.read(self.page))

    def test_one_line_area_text_is_escaped(self):
        areas = [{"name": "alpha", "state": "active", "text": "<img onerror=x>"}]
        r = self.run_script(items(1, areas=areas))
        self.assertEqual(r.returncode, 0, r.stderr)
        page = self.read(self.page)
        self.assertIn('<li><span class="nm">alpha</span><span>&lt;img onerror=x&gt;</span></li>', page)
        self.assertNotIn("<img", page)

    def test_days_zero_is_refused(self):
        r = self.run_script(items(1), "--days", "0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--days must be 1 or more", r.stderr)


if __name__ == "__main__":
    unittest.main()
