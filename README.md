# CWP Community Extensions

Independent, read-only command-line checks for administrators of [Control Web Panel](https://control-webpanel.com/). Investigate a missing database dump, compare Apache hostname bindings, or summarize local mail state without installing a panel module.

**Scope** · The tools run offline on inputs you supply. They do not contact CWP, change services, send mail or need API credentials. This community project is unaffiliated with the CWP team. The examples are synthetic. Live panel behavior and recovery have not been verified.

[Português](README.pt-BR.md) · [Regression scenarios and proposals](SCENARIOS.md) · [Developer guide](https://docs.control-webpanel.com/docs/developer)

## Community proposals and working examples

[30 proposals reviewed](PROPOSALS.md) · [Try the operations report](REVIEW.md) · [Synthetic worksheet](examples/review.json)

The second round retains 19 distinct requests, combines six overlaps, identifies three existing features and sets aside two QA reviews. Six new offline checks cover scheduling, HTTP changes, recovery evidence, isolation coverage, traffic rankings and incident history. The static report works in English and Brazilian Portuguese.

## Try it locally

Use Linux and Python 3.10+ with the standard library. Run as an unprivileged user on trusted copies. No package installation is required.

```sh
python3 -m unittest discover -s tests -v
python3 cwp_checks.py backup --expected examples/expected.json --api examples/backups.json
```

The daily example intentionally returns exit code **1**. One expected name is absent even though another name looks similar. The complete weekly copy is irrelevant to the daily result.

```json
{"counts":{"listed":1,"missing":1},"expected":2,"mode":"api_daily","restore_tested":false,"status":"review"}
```

| Exit | Meaning |
| --- | --- |
| 0 | Observations collected, no configured review condition triggered |
| 1 | Review the reported conditions |
| 2 | Inconclusive input, unsupported format or command usage error |

Results use JSON with aggregate counts and fixed labels. Argument errors appear on stderr. Keep raw inputs and command lines private. A zero exit does not establish system health.

## Database coverage

Use one independently verified list of exact database names per account and backup date. The list is a nonempty JSON array of unique ASCII names with letters, digits and underscores, up to 64 characters. Avoid deriving it from the same prefix filter used by the backup. Keep the expected list separate from the observed list.

Choose **one** source per check.

| Option | Evidence |
| --- | --- |
| `--observed FILE` | JSON array of names independently read from one snapshot, including an empty array |
| `--api FILE` | Saved response from [GET /v2/accounts/{username}/backups](https://docs.control-webpanel.com/docs/developer/api/api-v2/api-v2-backups), under data.server_backup.copies. Select daily (default), weekly or monthly with `--period`. Checks reported size only. |
| `--directory DIR` | Trusted copy of one MySQL dump directory with exact NAME.sql.gz filenames. Streams gzip to EOF to detect truncation, CRC errors and empty output. |

```sh
python3 cwp_checks.py backup --expected examples/expected.json --api examples/backups.json --period weekly
python3 cwp_checks.py backup --expected local/expected.json --observed local/snapshot.json
python3 cwp_checks.py backup --expected local/expected.json --directory local/mysql/daily
```

The v2 server backup, account tar archives and separate CWP Backup Server snapshots have different formats. For a snapshot use a reviewed name list. Do not assume the API describes that snapshot. Extra names are ignored. The gzip mode stops above 256 MiB expanded per file by default (`--max-mib`). A nonempty dump could still be stale or invalid SQL. Check timestamps independently and test restoration in an isolated environment.

## Apache hostname bindings

```sh
python3 cwp_checks.py vhosts --hostname server.example.org examples/hostname.conf
```

The sample flags port 443. Supply flat excerpts of the generated HTTP and HTTPS blocks with literal ServerName, explicit ports, IPv4 and bracketed IPv6 addresses. Port 443 counts only with an explicit SSLEngine on. A wildcard alone warrants review because it does not show two explicit addresses. This narrow parser does not expand includes, nested sections, aliases, macros or inherited settings. Review Apache's effective configuration separately. A binding check cannot establish routing, SNI, certificate validity or live reachability.

## DKIM state

```sh
python3 cwp_checks.py dkim --api examples/email-auth.json --zone server.example.org --owner none --external-dns
```

Read a saved [v2 email-auth response](https://docs.control-webpanel.com/docs/developer/api/api-v2/api-v2-dns). Specify the observed account association with `--owner assigned` or `--owner none`. Unassigned zones and external DNS are explicit review prompts. The program reports missing local state without printing key material. It does not infer panel eligibility, check a signature or query public DNS.

## Postfix and Spam Maildir

```sh
python3 cwp_checks.py queue < examples/queue.jsonl
python3 cwp_checks.py spam local/Spam
```

* **queue** reads [postqueue -j](https://manpages.debian.org/bookworm/postfix/postqueue.1.en.html) JSON lines from standard input. Check the producer exit status before interpreting an empty stream. Counts refer to entries, including possible repeats during a live listing. Reason groups are approximate English text matches per recipient. Review clock skew if arrival times are in the future.
* **spam** reads filenames in one trusted Spam Maildir snapshot. It counts new and current unread entries separately, excluding seen (S), trashed (T), hidden and temporary files. No message content is opened. Unread totals can include items seen in a prior report. Use a stable snapshot to avoid races. This check neither predicts spam scores nor delivers digests.

## Contributing

Use synthetic examples and include the smallest failing test, expected output and Python version. Never upload production exports, account names, host addresses, message content, credentials or private logs. Report sensitive panel issues directly to [CWP support](https://control-webpanel.com/contact). Keep local data outside this checkout.
