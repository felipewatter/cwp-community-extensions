"""Black-box tests. Each case runs in a disposable working directory."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
SECRET = "private-marker"


class CLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.dump = self.tmp / "abcdefgh_shop.sql.gz"
        self.expected = self.tmp / "expected.json"
        self.expected.write_text('["abcdefgh_shop"]')

    def check(self, code, *args, stdin=""):
        p = subprocess.run([sys.executable, ROOT / "cwp_checks.py", *args],
                           cwd=self.tmp, text=True, capture_output=True,
                           timeout=8, input=stdin)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        self.assertNotIn(SECRET, p.stdout)
        self.assertNotIn("example.org", p.stdout)
        self.assertNotIn("abcdefgh", p.stdout)
        result = json.loads(p.stdout)
        self.assertEqual(result["status"], ["observed", "review", "inconclusive"][code])
        return result

    def api(self, data, code):
        path = self.tmp / "input.json"
        path.write_text(json.dumps(data))
        return self.check(code, "backup", "--expected", self.expected, "--api", path)

    def local(self, code, *extra):
        return self.check(code, "backup", "--expected", self.expected,
                          "--directory", self.tmp, *extra)

    def apache(self, code, text):
        f = self.tmp / "host.conf"
        f.write_text(text)
        return self.check(code, "vhosts", "--hostname", "server.example.org", f)

    def test_period_isolation_and_no_prefix_guess(self):
        data = self.check(1, "backup", "--expected", EX / "expected.json",
                          "--api", EX / "backups.json")
        self.assertEqual(data["counts"], {"listed": 1, "missing": 1})
        self.assertFalse(data["restore_tested"])

    def test_complete_weekly(self):
        data = self.check(0, "backup", "--expected", EX / "expected.json",
                          "--api", EX / "backups.json", "--period", "weekly")
        self.assertEqual(data["counts"], {"listed": 2})

    def test_absent_period(self):
        self.check(2, "backup", "--expected", self.expected, "--api",
                   EX / "backups.json", "--period", "monthly")

    def test_ambiguous_period(self):
        data = json.loads((EX / "backups.json").read_text())
        data["data"]["server_backup"]["copies"][1]["period"] = "daily"
        self.api(data, 2)

    def test_disabled(self):
        self.api({"data": {"server_backup": {"enabled": False, "copies": []}}}, 2)

    def test_unusable_sizes(self):
        data = json.loads((EX / "backups.json").read_text())
        row = data["data"]["server_backup"]["copies"][0]["databases"][0]
        row["size_bytes"] = 0
        self.assertEqual(self.api(data, 1)["counts"], {"empty": 1})
        for bad in [-1, True, "10"]:
            row["size_bytes"] = bad
            self.api(data, 2)

    def test_inventory_difference(self):
        observed = self.tmp / "snapshot.json"
        observed.write_text('["abcdefghi_shop"]')
        result = self.check(1, "backup", "--expected", self.expected,
                            "--observed", observed)
        self.assertEqual(result["counts"], {"missing": 1})

    def test_inventory_match(self):
        self.check(0, "backup", "--expected", self.expected, "--observed", self.expected)

    def test_unsafe_or_empty_inventory(self):
        for bad in [[], ["../private-marker"], ["db", "db"], None, ["x*"], ["x\n"]]:
            self.expected.write_text(json.dumps(bad))
            self.local(2)

    def test_gzip_unchanged(self):
        body = gzip.compress(b"synthetic SQL")
        self.dump.write_bytes(body)
        self.assertEqual(self.local(0)["counts"], {"nonempty": 1})
        self.assertEqual(self.dump.read_bytes(), body)

    def test_missing_dump(self):
        self.assertEqual(self.local(1)["counts"], {"missing": 1})

    def test_empty_dump(self):
        self.dump.write_bytes(gzip.compress(b""))
        self.assertEqual(self.local(1)["counts"], {"empty": 1})

    def test_corrupted_gzip(self):
        body = gzip.compress(b"SQL")
        for bad in [body[:-2], body[:-8] + bytes(8), b"not gzip"]:
            self.dump.write_bytes(bad)
            self.assertEqual(self.local(1)["counts"], {"corrupt": 1})

    def test_limit(self):
        self.dump.write_bytes(gzip.compress(bytes(1024 * 1024 + 1)))
        self.assertEqual(self.local(1, "--max-mib", "1")["counts"], {"over_limit": 1})

    def test_final_symlink(self):
        self.dump.symlink_to(self.expected)
        self.local(2)

    def test_ipv4_only_tls(self):
        data = self.apache(1, (EX / "hostname.conf").read_text())
        self.assertEqual(data["review_ports"], ["443"])

    def test_dual_stack(self):
        conf = (EX / "hostname.conf").read_text().replace(
            "192.0.2.10:443", "192.0.2.10:443 [2001:db8::10]:443")
        self.assertFalse(self.apache(0, conf)["connectivity_tested"])

    def test_unrelated_host_and_comment(self):
        text = (EX / "hostname.conf").read_text()
        other = text.replace("server.", "other.").replace("192.0.2.10", "[2001:db8::10]")
        self.assertEqual(self.apache(1, text + other)["explicit_tls"], ["ipv4"])

    def test_wildcard_ambiguous(self):
        conf = (EX / "hostname.conf").read_text().replace("192.0.2.10:443", "*:443")
        self.assertEqual(self.apache(1, conf)["explicit_tls"], ["wildcard"])

    def test_disabled_tls(self):
        conf = (EX / "hostname.conf").read_text().replace("on\n", "off\n")
        self.assertEqual(self.apache(1, conf)["explicit_tls"], [])

    def test_unsupported_config(self):
        for text in ["Include " + SECRET, "<VirtualHost *:80>", "<IfModule ssl_module>",
                     "<VirtualHost bad:443>\nServerName server.example.org\n</VirtualHost>"]:
            self.apache(2, text)

    def test_dkim_external_dns(self):
        result = self.check(1, "dkim", "--api", EX / "email-auth.json", "--zone",
                            "server.example.org", "--owner", "none", "--external-dns")
        self.assertEqual(set(result["review"]), {"signing_disabled", "local_txt_absent",
                         "review_unassigned_zone", "check_authoritative_txt_separately"})

    def test_dkim_wrong_zone(self):
        self.check(2, "dkim", "--api", EX / "email-auth.json", "--zone",
                   "other.example.org", "--owner", "assigned")

    def test_dkim_local_state(self):
        path = self.tmp / "dkim.json"
        path.write_text(json.dumps({"data": {"domain": "server.example.org",
                        "dkim": {"available": True, "enabled": True, "dns": SECRET}}}))
        result = self.check(0, "dkim", "--api", path, "--zone",
                            "SERVER.EXAMPLE.ORG.", "--owner", "assigned")
        self.assertFalse(result["public_dns_tested"])

    def test_queue_multiple_recipients(self):
        out = self.check(0, "queue", stdin=(EX / "queue.jsonl").read_text())
        self.assertEqual((out["entries"], out["recipient_entries"]), (2, 3))
        self.assertEqual(out["delay_groups"], {"quota": 1, "unspecified": 1, "timeout": 1})

    def test_queue_redaction_and_skew(self):
        raw = {"queue_name": SECRET, "arrival_time": int(time.time()) + 3600,
               "recipients": [{"address": SECRET, "delay_reason": SECRET}]}
        data = self.check(1, "queue", stdin=json.dumps(raw))
        self.assertEqual(data["queues"], {"other": 1})
        self.assertEqual(data["future_entries"], 1)

    def test_empty_queue(self):
        self.assertEqual(self.check(0, "queue")["entries"], 0)

    def test_malformed_partial_stream(self):
        raw = (EX / "queue.jsonl").read_text() + SECRET
        self.assertNotIn("entries", self.check(2, "queue", stdin=raw))

    def test_duplicate_json_keys(self):
        self.check(2, "queue", stdin='{"queue_name":"active","queue_name":"hold",'
                   '"arrival_time":2,"recipients":[]}')


    def maildir(self):
        for sub in ("new", "cur", "tmp"):
            (self.tmp / sub).mkdir()
        return self.tmp

    def test_maildir_unread(self):
        m = self.maildir()
        for filename in ["new/private-marker", "cur/a:2,", "cur/b:2,Sa",
                         "cur/c:2,T", "tmp/ignored", "cur/d:2,Fa", "new/.hidden"]:
            (m / filename).write_text(SECRET)
        before = sorted(m.rglob("*"))
        result = self.check(0, "spam", m)
        self.assertEqual(result["unread_by_folder"], {"new": 1, "cur": 2})
        self.assertEqual(result["total_unread"], 3)
        self.assertEqual(sorted(m.rglob("*")), before)

    def test_maildir_unsupported_flag_format(self):
        m = self.maildir()
        (m / "cur" / "a:1,foo").touch()
        self.check(2, "spam", m)

    def test_maildir_symlink(self):
        m = self.maildir()
        (m / "new" / "unsafe").symlink_to(self.expected)
        self.check(2, "spam", m)

    def test_maildir_missing_folder(self):
        self.check(2, "spam", self.tmp)

    def test_maildir_empty(self):
        self.assertEqual(self.check(0, "spam", self.maildir())["total_unread"], 0)

    def test_no_matching_hostname(self):
        self.apache(2, (EX / "hostname.conf").read_text().replace("server.", "other."))

    def test_queue_reasons(self):
        reasons = ["name service error", "connection refused", "rate limited", SECRET]
        raw = {"queue_name": "deferred", "arrival_time": 1, "recipients": [
            {"address": SECRET, "delay_reason": reason} for reason in reasons]}
        result = self.check(0, "queue", stdin=json.dumps(raw))
        self.assertEqual(result["delay_groups"], {"dns": 1, "refused": 1,
                                                 "rate": 1, "other": 1})


if __name__ == "__main__":
    unittest.main()
