# mic-ref-check

Offline checker for trade Market Identifier Codes (MICs) against a local ISO 10383 registry CSV.

[![Checks](https://github.com/bde-labs/mic-ref-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/mic-ref-check/actions/workflows/checks.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.10+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/mic-ref-check mic-ref-check --registry path/to/ISO10383_MIC.csv path/to/trades.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/mic-ref-check
mic-ref-check --registry path/to/ISO10383_MIC.csv path/to/trades.csv

# Or clone the repository and run on bundled samples
git clone https://github.com/bde-labs/mic-ref-check.git && cd mic-ref-check
python3 -B -m mic_ref_check --registry samples/legacy_warnings_registry.csv samples/legacy_warnings_trades.csv
```

The bundled legacy-warnings sample exits 0 with informational and warning findings:

```
registry:row-5 legacy-parent info: EXPIRED SGMT QQ0C parent QQ0B has type 'SGMT'
registry:row-6 legacy-parent info: EXPIRED SGMT QQ0D country GB differs from parent QQ0A country US
trade:w1 expiry-day warning: trade_date 2026-07-24 equals EXPIRY DATE 2026-07-24 for QQ1A
trade:w2 registry-may-be-superseded warning: trade_date 2026-12-28 is on or after next fourth Monday 2026-12-28 for snapshot 2026-11-23
```

## Overview

Check trade MICs offline against a local ISO 10383 registry CSV. Supply your own downloaded `ISO10383_MIC.csv` from the ISO 20022 MIC Registration Authority page. The official list is not bundled.

Run from this directory:

```sh
python3 -B -m mic_ref_check --registry path/to/ISO10383_MIC.csv path/to/trades.csv
```

The registry must use the official 17-column CSV layout. The trade CSV needs `row_id`, `trade_date` in YYYY-MM-DD form, and `mic`. It may also contain `operating_mic` and `country`. Columns may be reordered. Blank optional cells are ignored.

Findings identify the registry row or trade, rule, severity, and details. Registry checks cover code formats, dates and order, category, LEI, duplicates, operating MICs, expiry status, and parent relationships. Trade checks cover unknown, premature, and expired MICs, optional field mismatches, expiry day, and a potentially superseded registry. Expired segments with historical parent differences produce information findings. Expiry day and possible staleness produce warnings. Other failures produce errors.

Exit 0 means there are no errors, including when there are warnings or information. Exit 1 means findings include errors. Exit 2 means an input or command-line error. Staleness uses strict calendar fourth Mondays without holiday shifts.

This tool is not regulatory reporting advice. The Registration Authority states that regulators or markets decide which MIC to report.

## Check

```sh
bash check
```

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/mic-ref-check/issues) or start a [discussion](https://github.com/bde-labs/mic-ref-check/discussions). Run `bash check` from the repository root to verify all tests offline.
