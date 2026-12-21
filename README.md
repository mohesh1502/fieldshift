# Fieldshift

Compare two JSON responses and see where fields or observed types changed.

![CI](https://img.shields.io/github/actions/workflow/status/mohesh1502/fieldshift/verify.yml?branch=main) ![License](https://img.shields.io/github/license/mohesh1502/fieldshift) ![Release](https://img.shields.io/github/v/release/mohesh1502/fieldshift)

![Fieldshift offline report using synthetic data](preview.png)

## Quickstart

Compare two JSON API responses before rolling out a change. Get a machine-readable diff for CI and an interactive HTML report you can open offline. Python 3.10+ on Linux. No runtime packages.

    python3 fieldshift.py before.json after.json --html report.html --fail-on never
    python3 -B -m unittest -v

The synthetic example has five changed paths. Search for paid to see a key appearing in only one of two orders. Filter by types to see a numeric ID become a string and a date become nullable. Choose a fresh report filename each time.

### How to read a change

Objects use JSON-quoted keys. Array elements are pooled at [*] regardless of position. Added and absent describe observed paths. Types compares sets of JSON types, with all numbers treated as one kind. Partial means a formerly universal key is now missing from some object parents. Consistent means the reverse. Presence ratios that stay partial are ignored. Empty arrays reveal no item fields. Missing ancestors may produce multiple changes. There is no inference of required fields or schema compatibility.

The CLI prints changed paths as a JSON array. The default review mode exits 1 on absent paths, type changes or newly partial keys. Use --fail-on change for any difference or --fail-on never for reporting only. Otherwise exit 0. Input or output errors exit 2.

Use local regular UTF-8 JSON files without duplicate keys or final symlinks. Each is capped at 2,000,000 bytes, 80,000 nodes, 4,000 paths, 48 levels and 1,024 characters per serialized path. Treat inputs as trusted. Reports omit scalar values but include key names, types and counts. Keys can reveal sensitive information, so inspect before sharing. HTML output uses exclusive creation with owner-only permissions.

For optional browser tests run browser.py with Playwright installed and Chrome available at /usr/bin/google-chrome or CHROME_BIN. GitHub Actions runs the standard-library suite only. MIT licensed.
