# CWP Community Extensions · 30 proposals reviewed

**28 December 2026** · Independent review by a CWPpro customer. This is a proposal register for discussion with maintainers. Nothing here is an official product commitment or a claim of a vulnerability.

I compared [LTS 2.0.87][stable] and [Edge 2.1.1][edge] release notes with the admin and developer guides, the [Suggestions board][forum] and related discussions. Edge has a different base release. A feature documented for Edge or DataCenter should not be assumed to exist on every LTS installation. Public documentation and forum searches cannot rule out unpublished work.

**19 distinct requests** remain after combining six overlaps, retiring three covered requests and converting two broad requests into QA work. Each retained request below describes the incremental change. The [offline worksheet](REVIEW.md) illustrates a subset. Diagnostic output cannot change CWP or establish that a core fix has shipped.

## Features

| ID | Original idea | Decision | Existing behavior and concrete next step |
| --- | --- | --- | --- |
| 01 | Network usage by process, address and account | Keep | [Bandwidth Monitor][87] covers interfaces. [Cage LIVE][172] shows resources per account and [Edge][edge] adds domain traffic graphs. Rank received and sent bytes separately in one interval, with an unknown bucket for shared workers. See `traffic`. |
| 02 | Historical customer and domain usage | Merge → 01 | Use the same counters and attribution period. Preserve gaps on counter resets. Offer per-domain history only where the link to a site is reliable. |
| 03 | Disk exhaustion forecast | Covered on Edge | [Edge 2.1.1][edge] warns when the disk is expected to fill in under seven days. Check LTS parity before proposing another forecast. |
| 04 | Diagnose HTTP 500, 502, 503, 520 and 522 | Keep | [Fix my site][130] already checks HTTP and logs. Show a side-by-side timeline of origin and edge observations by address family. Mark missing evidence explicitly. Never infer a root cause from a status code alone. See `changes`. |
| 05 | Incident history and resolution | Keep | [Needs attention][13] summarizes issues and [DataCenter][dc] lists open and resolved alerts. Offer a single-server export where repeated samples form one episode and missing samples cannot close it. See `incidents`. |
| 06 | Group delivery delays | Keep | [Manage Mail Queue][146] provides individual reasons. Add aggregate counts by reason and age to the [v2 summary][v27], distinguishing recipient observations from messages. See the [existing queue example](README.md#postfix-and-spam-maildir). |
| 07 | Preview heavy job overlap | Keep | Combine [cron occurrences][30] and [backup windows][42] on one timeline. Display peak concurrency, time above a configurable limit and the first free slot. Touching intervals must not collide. See `schedule`. |
| 08 | Preview administrative changes | Keep | Generalize the [DNS sync preview][169] with a redacted diff, affected object count, known reversibility and a fresh comparison before applying. Invalidate an outdated preview. |
| 09 | Daily server health digest | Merge → 05 | Build a daily view from the same incident history. Separate new, unresolved, recovered and unobserved conditions. Suppress duplicate notifications. |
| 10 | AI integration API | Keep | [API v2][v26] already provides OpenAPI and scoped access. Offer a vendor-maintained, read-only integration profile with an explicit operation list and aggregate examples. No credentials or account content in sample requests. |
| 11 | Responsive admin panel | QA | [LTS][stable] records phone and small-screen fixes. Test individual tables, dialogs and actions at 320, 390 and 768 px with keyboard navigation. Report reproducible layout defects per screen. |
| 12 | Brazilian Portuguese | QA | [LTS][stable] already records Brazilian Portuguese work in login and user panels. Use [Languages][120] to track missing admin strings, placeholder consistency and truncation per release. |

## Reliability

| ID | Original idea | Decision | Existing behavior and concrete next step |
| --- | --- | --- | --- |
| 13 | Restore Apache and nginx configuration | Keep | [Panel rollback][28] covers panel code and its own web server. For hosting vhost rebuilds, keep the last working managed files, run both config tests and validate affected sites. Preserve concurrent user edits. |
| 14 | Site checks around updates | Keep | [Smart Update][229] tests WordPress on a copy. For broader changes, compare selected routes and expected redirects before and after. Separate a new regression from a pre-existing failure. See `changes`. |
| 15 | Backup concurrency controls | Merge → 07 | Add per-destination capacity constraints to the same preview. The [backup watchdog][42] deals with progress during a run. A projected overlap alone must never cancel a job. |
| 16 | Restart loop detection | Covered | [AI-Robot][103] already has a ten-minute cooldown and a notice for recurring failure. Reuse the notice in the incident timeline. |
| 17 | Isolated restore tests | Keep | [Archive checks][42] and [snapshot restores][44] address different stages. Record an isolated restore and an application check tied to the same copy, alongside freshness, offsite and integrity evidence. See `recovery`. |
| 18 | MariaDB resource pressure | Keep | [Auto-Tune][139] sizes settings. Show sustained pressure and time-correlated workload changes before recommending tuning. Suppress recommendations when the measurement period is too short. |
| 19 | Maintenance windows by account | Keep | [DataCenter][dc] has a server maintenance window. Define an account-scoped window, explicit affected domains, exclusions, end time and automatic expiry. Leave other accounts unaffected. |
| 20 | Administrative history with undo | Merge → 24 | Link reversible events to the responsible module, following [Fix my site][130]. Disable undo if later changes make the original inverse unsafe. |

## Defensive controls

| ID | Original idea | Decision | Existing behavior and concrete next step |
| --- | --- | --- | --- |
| 21 | Passkeys and fresh confirmation | Keep | The [admin 2FA guide][194] describes one-time codes. Consider optional passkeys and fresh verification for sensitive changes. Include recovery and audit requirements before enabling them. |
| 22 | Scoped administrators | Keep | [Feature Manager][117] controls user modules and [API v2][v27] scopes tokens. Define delegated human admin roles per task and account with server-side enforcement and an effective permissions screen. |
| 23 | Expiring, restricted API keys | Covered | [API v2][v27] documents expiry, allowed IP networks, scopes and ownership. Prefer the documented controls. |
| 24 | Administrative audit history | Keep | Connect [API change history][v27] and [module logs][130] in a redacted event stream. Record actor, time, target class, result, source, change reference and whether undo is available. |
| 25 | Privileged binary integrity | Keep | [Security Audit][195] and [LTS][stable] already cover selected binary changes. Add provenance, last verification and vendor evidence for third-party helpers. Distinguish unverified from changed. |
| 26 | Continuous isolation review | Keep | [Cage][196] tests activation and [resource controls][198] can fall back to shared execution. Compare declared policy with fresh observations. Missing or stale evidence must stay distinct from confirmed divergence. See `coverage`. |
| 27 | Unexpected configuration changes | Merge → 24 | Correlate a redacted baseline change with an authorized event and maintenance window. Unmatched changes need review without assuming malicious intent. |
| 28 | Per-domain security coverage | Keep | Combine [site diagnostics][130] and [dashboard alerts][13] in a domain-level coverage grid. Include observation time, unsupported controls and stale sources. Account isolation alone cannot establish site health. |
| 29 | Firewall impact preview | Keep | Extend [CSF management][171] with an affected-service summary, unresolved rule warnings and a recovery plan. Treat an uncertain result as inconclusive. Require an independent management path before a live trial. |
| 30 | Stronger bulk deletion confirmation | Merge → 08 | Reuse the preview for exact counts and exclusions. Require a fresh confirmation tied to that selection and refuse a changed target set. See [mail queue actions][146]. |

## Reproducible first proposal

For **07 + 15**, two jobs run 23:00–00:15 and 00:00–00:50 local time in a 23:00–03:00 window. At a concurrency limit of one the overlap is 15 minutes. A third 30-minute job first fits at 00:50. The [fixture](examples/review.json) uses two time offsets to catch date conversion errors. The tool reports the suggested start in UTC. It never modifies scheduled work.

Core changes to permissions, authentication, rollback or the firewall need maintainer review and a disposable CWP environment. The experiments here use synthetic observations and do not exercise production systems.

[stable]: https://control-webpanel.com/changelog
[edge]: https://control-webpanel.com/changelog-edge
[forum]: https://forum.centos-webpanel.com/suggestions/
[87]: https://docs.control-webpanel.com/docs/admin-guide/service-ssh/bandwidth-monitor
[172]: https://docs.control-webpanel.com/docs/admin-guide/security/cwp-cage-live
[130]: https://docs.control-webpanel.com/docs/admin-guide/domains/fix-my-site
[13]: https://docs.control-webpanel.com/docs/admin-guide/dashboard/needs-attention-card
[dc]: https://docs.control-webpanel.com/docs/cwp-datacenter/datacenter-dashboard
[146]: https://docs.control-webpanel.com/docs/admin-guide/email/mail-queue
[v27]: https://docs.control-webpanel.com/docs/developer/api/api-v2/api-v2-whats-new
[30]: https://docs.control-webpanel.com/docs/admin-guide/server-settings/crontab-for-root
[42]: https://docs.control-webpanel.com/docs/admin-guide/backup-and-restore/backup-manager-changes
[169]: https://docs.control-webpanel.com/docs/admin-guide/dns-functions/cloudflare-dns-sync
[v26]: https://docs.control-webpanel.com/docs/developer/api/api-v2
[120]: https://docs.control-webpanel.com/docs/admin-guide/user-accounts/features-themes-and-languages/languages
[28]: https://docs.control-webpanel.com/docs/admin-guide/cwp-settings/panel-updates-and-rollback
[229]: https://docs.control-webpanel.com/docs/admin-guide/wordpress-manager-admin/wordpress-manager-smart-update
[103]: https://docs.control-webpanel.com/docs/admin-guide/services-configuration/ai-robot-service-recovery
[44]: https://docs.control-webpanel.com/docs/admin-guide/backup-and-restore/backup-server-restore
[139]: https://docs.control-webpanel.com/docs/admin-guide/sql-services/mysql-mariadb-auto-tune
[194]: https://docs.control-webpanel.com/docs/admin-guide/security/two-factor-login-2fa
[117]: https://docs.control-webpanel.com/docs/admin-guide/user-accounts/features-themes-and-languages/feature-manager
[195]: https://docs.control-webpanel.com/docs/admin-guide/security/security-audit-additions
[196]: https://docs.control-webpanel.com/docs/admin-guide/security/cwp-cage
[198]: https://docs.control-webpanel.com/docs/admin-guide/security/cwp-cage-and-limits
[171]: https://docs.control-webpanel.com/docs/admin-guide/security/csf-firewall
