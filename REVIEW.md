# Offline operations review

Use this worksheet to evaluate the [community proposals](PROPOSALS.md). It accepts a small JSON document prepared by the operator. It does not connect to a panel, observe a network, schedule work, send email or perform restores.

## Run the example

From the repository root, on Linux with Python 3.10 or newer, no external packages required:

```sh
python3 cwp_review.py examples/review.json
python3 cwp_review.py examples/review.json --html en > review-en.html
python3 cwp_review.py examples/review.json --html pt-BR > review-pt.html
```

Each example returns **1** because the fixture contains intentional review conditions. Open the generated HTML locally. It has no scripts, remote resources or account names. Exit 0 means no configured review condition fired for the supplied sections. Exit 2 indicates inconclusive input or command usage. For invalid worksheets stdout contains an error object even in HTML mode. Check the exit status before using the output.

## What to expect

| Section | Example result |
| --- | --- |
| schedule | Two overlapping jobs, 900 seconds above the limit. First available start at 03:50 UTC (00:50 at UTC−03:00). |
| changes | Two regressions, one unchanged healthy response and one earlier problem that persists. |
| recovery | The first copy has no restore or application result. The second is stale, with a reported restore success and failed application check. |
| coverage | One observed isolated account, one stale observation and one unknown. No confirmed policy gap. |
| traffic | The first process received 9,000 bytes. The second sent 18,000 bytes. |
| incidents | Two alerts for the first signal form one closed incident. The second signal stays open after a missing observation. |

## Input contract

Start from [review.json](examples/review.json). Keep your real worksheets outside the checkout. Use synthetic identifiers (1–32 ASCII letters, digits, underscore or hyphen). Never include hostnames, message content, IP addresses, credentials or production logs. Even an aggregate report may reveal workload patterns. Review it before sharing.

The top-level object must include at least one of the six sections. Omitted sections are reported. Input is limited to 4 MiB of UTF-8, with unique keys and at most 10,000 rows per section. Unrecognized fields cause a validation error. Row references start at 1 within each section. Use integer counts and ISO dates with a UTC offset or Z. Convert recurrences to concrete occurrences in the scheduler's time zone first.

* **schedule** — supply a window up to 31 days, a positive concurrency limit, requested duration in whole minutes and zero or more concrete job intervals. Starts count, ends do not. Clip jobs to the window and group simultaneous boundaries before computing peak concurrency. Find the earliest continuous interval with room for one more job. Durations are estimates. Use one worksheet per resource pool.
* **changes** — one sample pair per site alias, IP family and observation layer. Expected HTTP responses range from 200 to 399. Supply observed codes, `tls_error`, `timeout` or null. Use the same URL, request method and redirect policy in each pair. Missing observations remain unknown. A code match alone does not validate page content.
* **recovery** — one row per account, all evidence for one specific snapshot. Report age and limit in hours and independent integrity, offsite, restore and application states (`pass`, `fail`, `unknown`). If no copy is known, use null age and all unknown. Application success requires a successful restore. A row can require more than one review. This checks the supplied evidence, never the underlying backup.
* **coverage** — per account, specify whether isolation is required, the observed state (`isolated`, `shared` or `unknown`), age and maximum age in minutes. A policy flag is insufficient evidence of runtime state. Missing age means unknown. Stale observations cannot confirm a policy gap.
* **traffic** — submit non-overlapping byte deltas for the same sampling interval, with stable pseudonyms for each process, account and remote peer. Use a dedicated placeholder for unknown attribution. Do not mix totals with individual flows. RX means received, TX means sent. Each ranking shows up to five groups, referenced by the first row containing that label. Ties retain first appearance. These totals do not represent rates.
* **incidents** — for each signal, supply strictly increasing timestamps and states (`alert`, `clear` or `unknown`). Repeated alerts stay in the same episode. Only an explicit clear closes an episode. The final unknown reading is tracked separately. The input window defines the available history.

## Reproduce the checks

```sh
python3 -m unittest discover -s tests -v
```

The scheduling test compares 300 deterministic randomized schedules against an independent minute-by-minute reference. Other cases cover mixed offsets, adjacent windows, stale evidence, repeated alerts, rejected input, redaction and both report languages. UI checks apply only to this project's static report.

## Em português

Copie o modelo fictício e remova as seções que não deseja avaliar. O relatório em português usa a opção `--html pt-BR`. Os números após # indicam a posição na lista de entrada de cada seção. Os horários são exibidos em UTC. Subtraia três horas para a Bahia, observando a mudança de data.

O exemplo retorna 1 de propósito. Um resultado 0 vale apenas para as verificações fornecidas. O código 2 indica que a entrada não pôde ser interpretada. Mantenha os arquivos reais fora do repositório e não publique dados de clientes.
