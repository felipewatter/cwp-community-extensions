"""Independent offline checks for CWP administrators. Python 3.10+."""
import argparse
from collections import Counter
import gzip
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import zlib


def require(condition):
    if not condition:
        raise ValueError("invalid or unsupported input")


def unique_object(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result))
    return result


def load_json(path):
    with path.open(encoding="utf-8") as src:
        return json.load(src, object_pairs_hook=unique_object)


def names(items):
    """Require an explicit inventory, never infer ownership from a prefix."""
    require(isinstance(items, list))
    require(all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_]{1,64}", x)
                for x in items))
    require(len(items) == len(set(items)))
    return set(items)


def inspect_dump(folder, name, limit):
    """Only open regular files in a trusted directory. Reject final symlinks."""
    path = folder / (name + ".sql.gz")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return "missing"
    with os.fdopen(fd, "rb") as raw:
        require(stat.S_ISREG(os.fstat(raw.fileno()).st_mode))
        size = 0
        try:
            with gzip.GzipFile(fileobj=raw) as stream:
                while chunk := stream.read(min(65536, limit - size + 1)):
                    size += len(chunk)
                    if size > limit:
                        return "over_limit"
        except (EOFError, gzip.BadGzipFile, zlib.error):
            return "corrupt"
        return "nonempty" if size else "empty"


def backup(args):
    expected = names(load_json(args.expected))
    require(expected and args.max_mib > 0)
    counts = Counter()
    if args.directory:
        require(args.directory.is_dir())
        for name in expected:
            counts[inspect_dump(args.directory, name, args.max_mib * 2**20)] += 1
        mode, good = "gzip", "nonempty"
    else:
        if args.api:
            server = load_json(args.api)["data"]["server_backup"]
            require(server["enabled"] is True)
            copies = server["copies"]
            require(isinstance(copies, list))
            matches = [c for c in copies if c["period"] == args.period]
            require(len(matches) == 1)
            rows = matches[0]["databases"]
            require(isinstance(rows, list))
            actual = names([r["database"] for r in rows])
            require(all(type(r["size_bytes"]) is int and r["size_bytes"] >= 0
                        for r in rows))
            empty = {r["database"] for r in rows if not r["size_bytes"]}
            mode = "api_" + args.period
        else:
            actual = names(load_json(args.observed))
            empty = set()
            mode = "inventory"
        for name in expected:
            if name in empty:
                counts["empty"] += 1
            elif name in actual:
                counts["listed"] += 1
            else:
                counts["missing"] += 1
        good = "listed"
    return {"mode": mode, "expected": len(expected), "counts": dict(counts),
            "restore_tested": False}, counts[good] != len(expected)


def parse_vhosts(text):
    """Read literal, flat Apache blocks. Refuse dynamic or conditional routing."""
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        require(not line.endswith("\\") and "${" not in line)
        start = re.fullmatch(r"<VirtualHost\s+([^<>]+)>", line, re.I)
        if start:
            require(current is None)
            current = {"bind": start[1].split()}
        elif line.lower() == "</virtualhost>":
            require(current is not None and "servername" in current)
            yield current
            current = None
        else:
            key, *values = line.split()
            key = key.lower()
            require(not key.startswith("<") and key not in
                    {"include", "includeoptional", "use", "define"})
            if key in {"servername", "sslengine"}:
                require(current is not None and len(values) == 1 and key not in current)
                current[key] = values[0].lower()
    require(current is None)


def vhosts(args):
    target = args.hostname.lower().rstrip(".")
    require(re.fullmatch(r"[a-z0-9.-]+", target))
    families = {80: set(), 443: set()}
    matched = False
    for path in args.files:
        for host in parse_vhosts(path.read_text(encoding="utf-8")):
            if host["servername"].split(":")[0].rstrip(".") != target:
                continue
            matched = True
            for bind in host["bind"]:
                addr, sep, port = bind.rpartition(":")
                require(sep and port.isdecimal())
                if int(port) not in families:
                    continue
                port = int(port)
                if addr.lower() in ("*", "_default_"):
                    family = "wildcard"
                else:
                    match = re.fullmatch(r"\[([^\]]+)\]", addr)
                    ip = ipaddress.ip_address(match[1] if match else addr)
                    require((ip.version == 6) == bool(match))
                    family = "ipv" + str(ip.version)
                    if ip.is_unspecified or getattr(ip, "ipv4_mapped", None):
                        family = "ambiguous"
                if port == 80 or host.get("sslengine") == "on":
                    families[port].add(family)
    require(matched)
    issues = [str(port) for port, seen in families.items()
              if not {"ipv4", "ipv6"} <= seen]
    return {"explicit_http": sorted(families[80]),
            "explicit_tls": sorted(families[443]), "review_ports": issues,
            "connectivity_tested": False}, bool(issues)


def dkim(args):
    data = load_json(args.api)["data"]
    require(re.fullmatch(r"[A-Za-z0-9.-]+", args.zone) and args.zone.rstrip("."))
    require(data["domain"].lower().rstrip(".") == args.zone.lower().rstrip("."))
    row = data["dkim"]
    require(type(row["enabled"]) is bool and type(row["available"]) is bool)
    require(row["dns"] is None or isinstance(row["dns"], str))
    flags = []
    if not row["available"]:
        flags.append("opendkim_unavailable")
    if not row["enabled"]:
        flags.append("signing_disabled")
    if not (row["dns"] or "").strip():
        flags.append("local_txt_absent")
    if args.owner == "none":
        flags.append("review_unassigned_zone")
    if args.external_dns:
        flags.append("check_authoritative_txt_separately")
    return {"review": flags, "public_dns_tested": False,
            "delivery_tested": False}, bool(flags)


def queue(args):
    queues, reasons = Counter(), Counter()
    now = int(time.time())
    oldest = recipients = future = 0
    for line in sys.stdin:
        msg = json.loads(line, object_pairs_hook=unique_object)
        started, bucket = msg["arrival_time"], msg["queue_name"]
        require(type(started) is int and started >= 0 and isinstance(bucket, str))
        require(isinstance(msg["recipients"], list))
        queues[bucket if bucket in {"incoming", "active", "deferred", "hold",
                                    "maildrop"} else "other"] += 1
        oldest = max(oldest, now - started)
        future += int(started > now)
        for recipient in msg["recipients"]:
            require(isinstance(recipient, dict) and isinstance(recipient["address"], str))
            recipients += 1
            reason = recipient.get("delay_reason", "")
            require(isinstance(reason, str))
            if not reason:
                reasons["unspecified"] += 1
                continue
            for label, pattern in (
                ("dns", r"host or domain name not found|name service error|dns lookup"),
                ("quota", r"quota exceeded|mailbox full|over quota"),
                ("timeout", r"timed out|timeout"),
                ("refused", r"connection refused"),
                ("rate", r"rate limit|too many (?:connections|messages)"),
            ):
                if re.search(pattern, reason, re.I):
                    reasons[label] += 1
                    break
            else:
                reasons["other"] += 1
    return {"entries": sum(queues.values()), "queues": dict(queues),
            "oldest_seconds": oldest, "future_entries": future,
            "recipient_entries": recipients, "delay_groups": dict(reasons)}, bool(future)


def spam(args):
    """Count unread messages by Maildir filename without reading any message."""
    require(not args.folder.is_symlink())
    counts = {"new": 0, "cur": 0}
    for subdir in counts:
        folder = args.folder / subdir
        require(not folder.is_symlink())
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                require(entry.is_file(follow_symlinks=False))
                name, sep, info = entry.name.partition(":")
                require(name and (sep or subdir == "new"))
                if sep:
                    require(info.startswith("2,"))
                    flags = info[2:].split(",", 1)[0]
                    require(re.fullmatch(r"[a-zA-Z]*", flags))
                    if "S" in flags or "T" in flags:
                        continue
                counts[subdir] += 1
    return {"unread_by_folder": counts, "total_unread": sum(counts.values()),
            "messages_opened": 0}, False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    b = commands.add_parser("backup", help="compare an independent database inventory")
    b.set_defaults(run=backup)
    b.add_argument("--expected", type=Path, required=True)
    source = b.add_mutually_exclusive_group(required=True)
    source.add_argument("--api", type=Path, help="CWP v2 account backups JSON")
    source.add_argument("--observed", type=Path, help="JSON array from one snapshot")
    source.add_argument("--directory", type=Path, help="trusted folder with NAME.sql.gz")
    b.add_argument("--period", choices=("daily", "weekly", "monthly"), default="daily")
    b.add_argument("--max-mib", type=int, default=256, help="expanded limit per dump")
    v = commands.add_parser("vhosts", help="check explicit dual-stack hostname bindings")
    v.set_defaults(run=vhosts)
    v.add_argument("--hostname", required=True)
    v.add_argument("files", type=Path, nargs="+")
    d = commands.add_parser("dkim", help="summarize local CWP v2 DKIM state")
    d.set_defaults(run=dkim)
    d.add_argument("--api", type=Path, required=True)
    d.add_argument("--zone", required=True)
    d.add_argument("--owner", choices=("assigned", "none"), required=True)
    d.add_argument("--external-dns", action="store_true")
    commands.add_parser("queue", help="summarize postqueue -j on stdin").set_defaults(run=queue)
    m = commands.add_parser("spam", help="count unread entries in one Spam Maildir")
    m.set_defaults(run=spam)
    m.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        result, review = args.run(args)
    except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
        print('{"status":"inconclusive","error":"check input format and access"}')
        return 2
    result["status"] = "review" if review else "observed"
    print(json.dumps(result, sort_keys=True))
    return int(review)


if __name__ == "__main__":
    sys.exit(main())
