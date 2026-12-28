"""Read a sanitized, local CWP operations worksheet. No service calls or writes."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from cwp_checks import unique_object, require


def shape(obj, fields):
    require(isinstance(obj, dict) and set(obj) == set(fields.split()))


def number(value, minimum=0, maximum=10**18):
    require(type(value) is int and minimum <= value <= maximum)
    return value


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?(?:Z|[+-](?:0\d|1\d|2[0-3]):[0-5]\d)", value))
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def key(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value))
    return value


def rows(data, allow_empty=False):
    require(isinstance(data, list) and (allow_empty or data) and len(data) <= 10000)
    return enumerate(data, start=1)


def schedule(data):
    """Find over-capacity intervals and the first slot for one extra job."""
    shape(data, "start end limit slot_minutes jobs")
    start, end = timestamp(data["start"]), timestamp(data["end"])
    require(start < end <= start + timedelta(days=31))
    limit = number(data["limit"], 1, 10000)
    duration = timedelta(minutes=number(data["slot_minutes"], 1, 44640))
    events = Counter({start: 0, end: 0})
    for _, job in rows(data["jobs"], allow_empty=True):
        shape(job, "start end")
        a, b = timestamp(job["start"]), timestamp(job["end"])
        require(a < b)
        if a < end and b > start:
            events[max(a, start)] += 1
            events[min(b, end)] -= 1
    active = peak = seconds = 0
    free_since = slot = None
    periods = []
    points = sorted(events)
    for a, b in zip(points, points[1:]):
        active += events[a]
        peak = max(active, peak)
        if active > limit:
            seconds += int((b - a).total_seconds())
            if periods and periods[-1][1] == a:
                periods[-1][1] = b
            else:
                periods.append([a, b])
        if active >= limit:
            free_since = None
        else:
            free_since = free_since or a
            if slot is None and b - free_since >= duration:
                slot = free_since.isoformat()
    return {"peak": peak, "over_limit_seconds": seconds,
            "conflicts_utc": [[a.isoformat(), b.isoformat()] for a, b in periods],
            "first_slot_utc": slot, "review": bool(periods) or slot is None}


def changes(data):
    """Compare the same endpoint, family and layer at two observations."""
    seen, buckets = set(), defaultdict(list)
    for index, row in rows(data):
        shape(row, "site family layer expected before after")
        pair = (key(row["site"]), row["family"], row["layer"])
        require(row["family"] in ("v4", "v6") and row["layer"] in ("edge", "origin"))
        require(pair not in seen)
        seen.add(pair)
        expected = number(row["expected"], 200, 399)
        before, after = row["before"], row["after"]
        for code in (before, after):
            if code is not None and code not in ("tls_error", "timeout"):
                number(code, 100, 599)
        if None in (before, after):
            state = "unknown"
        elif before == expected:
            state = "unchanged_ok" if after == expected else "regressed"
        else:
            state = "recovered" if after == expected else "preexisting"
        buckets[state].append(index)
    return {"rows": dict(buckets),
            "review": bool(set(buckets) & {"regressed", "unknown", "preexisting"})}


def recovery(data):
    """An archive, a verified copy and a successful application drill are distinct."""
    seen, buckets = set(), defaultdict(list)
    for index, row in rows(data):
        shape(row, "account copy_age_hours max_age_hours integrity offsite restore app")
        account = key(row["account"])
        require(account not in seen)
        seen.add(account)
        limit = number(row["max_age_hours"], 1, 87600)
        age = row["copy_age_hours"]
        flags = []
        if age is None:
            flags.append("copy_unknown")
        elif number(age) > limit:
            flags.append("stale")
        for field in ("integrity", "offsite", "restore", "app"):
            value = row[field]
            require(value in ("pass", "fail", "unknown"))
            if value != "pass":
                flags.append(field + "_" + value)
        require(row["app"] != "pass" or row["restore"] == "pass")
        require(age is not None or all(row[f] == "unknown"
                                       for f in ("integrity", "offsite", "restore", "app")))
        for flag in flags or ["evidence_complete"]:
            buckets[flag].append(index)
    return {"rows": dict(buckets), "review": bool(set(buckets) - {"evidence_complete"})}


def coverage(data):
    """Compare a declared isolation policy to an independent recorded observation."""
    seen, buckets = set(), defaultdict(list)
    for index, row in rows(data):
        shape(row, "account required observed age_minutes max_minutes")
        account = key(row["account"])
        require(account not in seen and type(row["required"]) is bool)
        seen.add(account)
        observed = row["observed"]
        require(observed in ("isolated", "shared", "unknown"))
        max_age = number(row["max_minutes"], 1, 525600)
        age = row["age_minutes"]
        if age is not None:
            number(age)
        if age is None or observed == "unknown":
            state = "unknown"
        elif age > max_age:
            state = "stale"
        elif observed == "shared":
            state = "policy_gap" if row["required"] else "shared_by_policy"
        else:
            state = "observed_isolated"
        buckets[state].append(index)
    return {"rows": dict(buckets),
            "review": bool(set(buckets) & {"unknown", "stale", "policy_gap"})}


def traffic(data):
    """Rank pseudonymous groups in each direction using disjoint byte deltas."""
    results = {}
    for dimension in ("process", "account", "peer"):
        sums = {"rx": Counter(), "tx": Counter()}
        first = {}
        for index, row in rows(data):
            shape(row, "process account peer rx tx")
            label = key(row[dimension])
            first.setdefault(label, index)
            for direction in sums:
                sums[direction][label] += number(row[direction])
        results[dimension] = {
            direction: [{"first_row": first[label], "bytes": size}
                        for label, size in totals.most_common(5)]
            for direction, totals in sums.items()
        }
    return {"top": results, "review": False}


def incidents(data):
    """Fold ordered observations into episodes without closing on missing data."""
    latest, active, opened, closed, uncertain = {}, {}, [], [], {}
    for index, row in rows(data):
        shape(row, "signal at state")
        signal, at = key(row["signal"]), timestamp(row["at"])
        require(signal not in latest or latest[signal] < at)
        latest[signal] = at
        state = row["state"]
        require(state in ("alert", "clear", "unknown"))
        if state == "unknown":
            uncertain[signal] = index
            continue
        uncertain.pop(signal, None)
        if state == "alert":
            if signal not in active:
                active[signal] = index
                opened.append(index)
        elif signal in active:
            closed.append({"opened": active.pop(signal), "cleared": index})
    return {"rows": {"opened": opened, "open_now": list(active.values()),
                     "last_unknown": list(uncertain.values())},
            "closed": closed, "review": bool(active or uncertain)}


CHECKS = {f.__name__: f for f in (schedule, changes, recovery, coverage, traffic, incidents)}


def review(data):
    require(isinstance(data, dict) and data and set(data) <= set(CHECKS))
    checks = {k: func(data[k]) for k, func in CHECKS.items() if k in data}
    return {"status": "review" if any(c["review"] for c in checks.values()) else "observed",
            "omitted": sorted(set(CHECKS) - set(checks)), "checks": checks}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("worksheet", type=Path)
    cli.add_argument("--html", choices=["en", "pt-BR"], help="render a static report")
    args = cli.parse_args()
    try:
        with args.worksheet.open("rb") as src:
            raw = src.read(4_194_305)
        require(len(raw) < 4_194_305)
        result = review(json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object))
    except (ValueError, TypeError, OSError, RecursionError, OverflowError):
        print('{"status":"inconclusive","error":"invalid or unavailable worksheet"}')
        return 2
    print(render(result, args.html) if args.html else json.dumps(result, sort_keys=True))
    return int(result["status"] == "review")


def render(result, lang):
    """Render only labels, indices, normalized times and counters."""
    pt = lang == "pt-BR"

    def t(en, br):
        return br if pt else en

    titles = {
        "schedule": t("Job windows", "Janelas de execução"),
        "changes": t("HTTP comparisons", "Comparações HTTP"),
        "recovery": t("Recovery evidence", "Evidências de recuperação"),
        "coverage": t("Account isolation", "Isolamento de contas"),
        "incidents": t("Incident history", "Histórico de incidentes"),
        "traffic": t("Traffic leaders", "Maiores consumos de rede"),
    }
    labels = {
        "unchanged_ok": "Resposta esperada mantida", "regressed": "Regressão",
        "recovered": "Recuperação", "preexisting": "Falha anterior persiste",
        "unknown": "Sem evidência", "copy_unknown": "Cópia sem data",
        "stale": "Fora do prazo", "evidence_complete": "Evidências completas",
        "policy_gap": "Divergência da política", "shared_by_policy": "Compartilhado permitido",
        "observed_isolated": "Isolamento observado", "process": "Processo",
        "opened": "Aberturas", "open_now": "Em aberto", "last_unknown": "Última leitura incerta",
        "account": "Conta", "peer": "IP remoto",
    }
    for field, name in (("integrity", "Integridade"), ("offsite", "Cópia externa"),
                        ("restore", "Restauração"), ("app", "Aplicação")):
        labels[field + "_unknown"] = name + " sem confirmação"
        labels[field + "_fail"] = name + " com falha"

    def label(name):
        return t(name.replace("_", " ").capitalize(), labels[name])

    def utc(value):
        dt = datetime.fromisoformat(value)
        return dt.strftime("%d/%m/%Y %H:%M:%S UTC" if pt else "%Y-%m-%d %H:%M:%S UTC")

    def line(name, value):
        return f"<div><dt>{name}</dt><dd>{value}</dd></div>"

    title = t("Operations review", "Revisão de operações")
    out = [f"""<!doctype html><html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title} | CWP Community Extensions</title>
<style>""", """
*{box-sizing:border-box}body{margin:0 auto;padding:24px;max-width:1120px;
background:#f0f5f8;color:#152b40;font:16px/1.5 system-ui,sans-serif}
header{background:#123047;color:white;padding:24px;border-radius:12px}
small{letter-spacing:.1em;font-weight:700;color:#94e6d7}
h1{line-height:1.2;margin:.45em 0}p{margin:.5em 0}
main{display:grid;gap:16px;margin-top:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr))}
section{background:white;border:1px solid #cedde5;border-radius:12px;padding:20px;min-width:0}
h2{font-size:1.25em;margin:0 0 .4em}b{color:#166854}b.flag{color:#99420c}
dl{margin:12px 0 0}div{display:flex;justify-content:space-between;flex-wrap:wrap;
border-top:1px solid #d5e2ea;padding:.45em 0;gap:4px 10px}
dd{margin:0;font-variant-numeric:tabular-nums;font-weight:600;overflow-wrap:anywhere}
@media(max-width:500px){body{padding:12px}header,section{padding:16px}}
@media print{section{break-inside:avoid}header,small{color:#152b40}}
</style>""", f"""<header><small>CWP COMMUNITY EXTENSIONS</small><h1>{title}</h1>"""]
    out.append(t("Offline worksheet · Numbers refer to input rows, starting at 1.",
                 "Análise local · A numeração das linhas começa em 1."))
    if result["omitted"]:
        out.append("<p>" + t("Omitted — ", "Sem análise — ") +
                   ", ".join(titles[k] for k in result["omitted"]) + "</p>")
    out.append("</header><main>")
    for name, check in result["checks"].items():
        out.append(f"<section><h2>{titles[name]}</h2>")
        out.append('<b class="flag">' + t("Review", "Revisar") if check["review"]
                   else "<b>" + t("Observed", "Observado"))
        out.append("</b><dl>")
        if name == "schedule":
            out.append(line(t("Peak jobs", "Pico simultâneo"), check["peak"]))
            out.append(line(t("Above limit", "Acima do limite"),
                            str(check["over_limit_seconds"]) + " s"))
            for a, b in check["conflicts_utc"]:
                out.append(line(t("Conflict", "Conflito"), utc(a) + " → " + utc(b)))
            out.append(line(t("First slot", "Primeira vaga"),
                            utc(check["first_slot_utc"]) if check["first_slot_utc"] else t("No fit", "Sem espaço")))
        elif name == "traffic":
            for field, by_direction in check["top"].items():
                for direction, items in by_direction.items():
                    head = label(field) + " · " + direction.upper()
                    value = " / ".join(f"#{i['first_row']} · {i['bytes']} B" for i in items)
                    out.append(line(head, value))
        else:
            for state, indices in check["rows"].items():
                out.append(line(label(state), ", ".join(f"#{i}" for i in indices) or "—"))
            for pair in check.get("closed", []):
                out.append(line(t("Closed", "Resolvido"),
                                f"#{pair['opened']} → #{pair['cleared']}"))
        out.append("</dl></section>")
    out.append("</main></html>")
    return "".join(out)


if __name__ == "__main__":
    sys.exit(main())
