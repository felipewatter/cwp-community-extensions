"""Tests use synthetic schedules, status samples and evidence only."""
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

import cwp_review as cr

ROOT = Path(__file__).resolve().parents[1]


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        assert not any(k in ("src", "href") or k.startswith("on") for k, _ in attrs)


class Review(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "examples/review.json").read_text())
        self.window = self.data["schedule"]

    def test_midnight_and_offsets(self):
        r = cr.schedule(self.window)
        self.assertEqual(r["peak"], 2)
        self.assertEqual(r["over_limit_seconds"], 900)
        self.assertEqual(r["first_slot_utc"], "2026-01-02T03:50:00+00:00")

    def test_adjacent(self):
        self.window["jobs"][0]["end"] = "2026-01-02T00:00-03:00"
        self.assertFalse(cr.schedule(self.window)["review"])

    def test_no_space(self):
        self.window["limit"] = 2
        self.window["slot_minutes"] = 180
        r = cr.schedule(self.window)
        self.assertIsNone(r["first_slot_utc"])
        self.assertTrue(r["review"])
        self.assertEqual(r["conflicts_utc"], [])

    def test_offset_required(self):
        self.window["start"] = "2026-01-01T23:00"
        with self.assertRaises(ValueError):
            cr.schedule(self.window)

    def test_impossible_interval(self):
        self.window["end"] = self.window["start"]
        with self.assertRaises(ValueError):
            cr.schedule(self.window)

    def test_random_windows_against_minute_oracle(self):
        rng = random.Random(142)
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def ts(n):
            return (start + timedelta(minutes=n)).isoformat()

        for _ in range(300):
            limit, duration = rng.randint(1, 4), rng.randint(1, 65)
            slots = [0] * 60
            jobs = []
            for _ in range(rng.randrange(17)):
                a = rng.randrange(-30, 80)
                b = a + rng.randint(1, 60)
                jobs.append({"start": ts(a), "end": ts(b)})
                for n in range(max(a, 0), min(b, 60)):
                    slots[n] += 1
            got = cr.schedule(dict(start=ts(0), end=ts(60), limit=limit,
                                   slot_minutes=duration, jobs=jobs))
            expected = next((ts(n) for n in range(61 - duration)
                             if max(slots[n:n+duration]) < limit), None)
            self.assertEqual(got["first_slot_utc"], expected)
            self.assertEqual(got["peak"], max(slots))
            self.assertEqual(got["over_limit_seconds"], sum(s > limit for s in slots) * 60)

    def test_change_categories(self):
        rows = cr.changes(self.data["changes"])["rows"]
        self.assertEqual(rows["preexisting"], [4])
        self.assertEqual(rows["regressed"], [2, 3])
        self.assertEqual(rows["unchanged_ok"], [1])

    def test_missing_not_recovered(self):
        item = self.data["changes"][0]
        item["before"] = None
        self.assertEqual(cr.changes([item])["rows"], {"unknown": [1]})

    def test_duplicate_target(self):
        item = self.data["changes"][0]
        with self.assertRaises(ValueError):
            cr.changes([item, item])

    def test_redirect_recovery(self):
        item = self.data["changes"][3]
        item.update(before="timeout", after=301)
        self.assertEqual(cr.changes([item])["rows"], {"recovered": [1]})

    def test_copy_is_not_app_test(self):
        r = cr.recovery(self.data["recovery"])
        self.assertEqual(r["rows"]["restore_unknown"], [1])
        self.assertEqual(r["rows"]["app_fail"], [2])
        self.assertNotIn("evidence_complete", r["rows"])

    def test_complete_on_boundary(self):
        item = self.data["recovery"][0]
        item.update(restore="pass", app="pass", copy_age_hours=24)
        self.assertFalse(cr.recovery([item])["review"])

    def test_unknown_copy(self):
        row = self.data["recovery"][0]
        row.update(copy_age_hours=None, integrity="unknown", offsite="unknown")
        self.assertIn("copy_unknown", cr.recovery([row])["rows"])

    def test_contradictory_restore(self):
        row = self.data["recovery"][0]
        row["app"] = "pass"
        with self.assertRaises(ValueError):
            cr.recovery([row])

    def test_stale_is_not_a_confirmed_gap(self):
        result = cr.coverage(self.data["coverage"])["rows"]
        self.assertEqual(result["stale"], [2])
        self.assertEqual(result["unknown"], [3])
        self.assertNotIn("policy_gap", result)

    def test_policy_difference(self):
        row = self.data["coverage"][1]
        row["age_minutes"] = 1
        self.assertTrue(cr.coverage([row])["review"])
        row["required"] = False
        self.assertFalse(cr.coverage([row])["review"])

    def test_rx_tx_separate(self):
        data = cr.traffic(self.data["traffic"])["top"]
        self.assertEqual(data["process"]["rx"][0], {"first_row": 1, "bytes": 9000})
        self.assertEqual(data["peer"]["tx"][0], {"first_row": 2, "bytes": 18400})

    def test_top_limit_and_ties(self):
        items = [dict(process=str(i), peer="one", account="two", rx=1, tx=2)
                 for i in range(10)]
        leaders = cr.traffic(items)["top"]["process"]["rx"]
        self.assertEqual([x["first_row"] for x in leaders], [1, 2, 3, 4, 5])

    def test_invalid_amounts(self):
        for value in [-1, True, "12", None, 0.5]:
            self.data["traffic"][0]["rx"] = value
            with self.assertRaises(ValueError):
                cr.review(self.data)

    def test_omitted(self):
        out = cr.review({"traffic": self.data["traffic"]})
        self.assertEqual(len(out["omitted"]), 5)
        self.assertEqual(out["status"], "observed")

    def test_extra_keys(self):
        for bad in [{}, {"changes": []}, {"secret": 1}, {"coverage": [None]}]:
            with self.assertRaises(ValueError):
                cr.review(bad)

    def test_markup_and_redaction(self):
        self.data["traffic"][0]["peer"] = "PRIVATE_PEER"
        self.data["changes"][0]["site"] = "PRIVATE_SITE"
        r = cr.review(self.data)
        self.assertNotIn("PRIVATE", json.dumps(r))
        for lang in ("en", "pt-BR"):
            doc = cr.render(r, lang)
            markup = Markup()
            markup.feed(doc)
            markup.close()
            self.assertNotIn("PRIVATE", doc)
            self.assertNotIn("script", markup.tags)
            self.assertEqual(markup.tags.count("section"), 6)
            self.assertIn("default-src 'none'", doc)
            self.assertIn("Revisão" if lang == "pt-BR" else "Operations", doc)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample"
            for raw, code in [(json.dumps(self.data), 1),
                              (json.dumps({"traffic": self.data["traffic"]}), 0),
                              ('{"x":"PRIVATE","x":2}', 2),
                              ("x" * 4194305, 2)]:
                path.write_text(raw)
                p = subprocess.run([sys.executable, ROOT / "cwp_review.py", path],
                                   text=True, capture_output=True, timeout=10, cwd=tmp)
                self.assertEqual(p.returncode, code, p.stderr)
                self.assertEqual(p.stderr, "")
                self.assertNotIn("PRIVATE", p.stdout)
                self.assertEqual(json.loads(p.stdout)["status"],
                                 ("observed", "review", "inconclusive")[code])

    def test_repeated_alert_single_episode(self):
        result = cr.incidents(self.data["incidents"])
        self.assertEqual(result["rows"]["opened"], [1, 4])
        self.assertEqual(result["closed"], [{"opened": 1, "cleared": 3}])

    def test_unknown_does_not_close(self):
        result = cr.incidents(self.data["incidents"])
        self.assertEqual(result["rows"]["open_now"], [4])
        self.assertEqual(result["rows"]["last_unknown"], [5])
        self.assertTrue(result["review"])

    def test_explicit_clear(self):
        result = cr.incidents(self.data["incidents"][:3])
        self.assertFalse(result["review"])

    def test_out_of_order(self):
        with self.assertRaises(ValueError):
            cr.incidents(self.data["incidents"][::-1])

    def test_reopen(self):
        data = self.data["incidents"][:3]
        data.append(dict(signal="x1", at="2026-01-03T01:00Z", state="alert"))
        self.assertEqual(cr.incidents(data)["rows"]["open_now"], [4])
