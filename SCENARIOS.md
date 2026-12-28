# Regression scenarios for CWP maintainers

These proposals are based on public reports. The CLI exercises the observable inputs with synthetic fixtures. It cannot establish the cause, reproduce a live panel installation or change CWP behavior.

## 1. Database inventory by account

[Community report](https://forum.centos-webpanel.com/cwp-backup-server/cwp-backup-skips-databases-for-long-usernames/) · [Database API](https://docs.control-webpanel.com/docs/developer/api/api-v2/api-v2-databases)

A report describes an eight-character database prefix for a longer username. Comparing two inventories produced by the same naming rule could hide the omission.

* Test account lengths 7, 8 and 9, plus two accounts sharing their first eight characters where supported. Include managed databases, explicitly excluded databases and an account with none.
* Establish ownership using authoritative account mappings. Treat a shared prefix or a grant alone as insufficient evidence. Flag unresolved ownership and prevent cross-account restore.
* At snapshot completion compare the expected set with the exact exported names. Publish expected, exported, skipped and failed counts with reasons. Mark a discrepancy as incomplete even when the home files succeeded.
* Restore into an isolated target and check a synthetic sentinel row for each expected database. Also assert that unrelated databases cannot be selected.

## 2. Hostname rebuild on IPv6 enablement

[Community report](https://forum.centos-webpanel.com/centos-webpanel-bugs/enabling-ipv6-does-not-update-apache-hostname-virtualhosts-https-fails-over-ipv6/) · [Apache matching rules](https://httpd.apache.org/docs/2.4/vhosts/details.html)

On a disposable Apache-only installation, test zero and one hosting account. Record the effective hostname mappings before enablement, after saving and after a second rebuild. Include the hostname in the rebuild independently of the customer loop. Check both families on both ports. For HTTPS require a TLS handshake with the hostname as SNI and the expected certificate before reporting success. Include a wildcard case, a missing listener and a wrong default vhost. Preserve a working configuration if validation fails.

## 3. DKIM eligibility for standalone zones

[Community report](https://forum.centos-webpanel.com/centos-webpanel-bugs/dkim-manager-lists-the-server-hostname-but-cannot-generate-dkim-keys-for-it/)

Cross assigned and unassigned zones with OpenDKIM unavailable, installed but disabled, and enabled. Check local and external DNS separately. Use the same eligibility decision for the table, selector and bulk operation. For each skipped zone show an actionable reason. If hostname signing requires a separate workflow, surface it. Keep successful per-domain results when another row is ineligible. Do not assume a local TXT record is published externally.

## 4. Mailbox digest and delivery diagnostics

[Community proposal](https://forum.centos-webpanel.com/suggestions/spam-report-for-each-mailbox-and-tagging-dnsbl-no-ptr-mail-instead-of-reject/)

A Spam folder snapshot answers how many items are unread now. For an optional digest, track prior successful delivery separately for each mailbox, using stable IMAP UIDs scoped to UIDVALIDITY. Test repeated schedules, read/unread transitions, deletes, renames, retries and UIDVALIDITY resets. Suppress empty runs and respect opt-out at send time. Keep message previews out of a shared administrator report. Evaluate filtering policy separately from notification preferences.

For queue diagnostics, distinguish message counts from recipient counts. A single message may have different delay reasons per recipient. An aggregate reason breakdown would complement the existing [queue summary](https://docs.control-webpanel.com/docs/developer/api/api-v2/api-v2-server).
