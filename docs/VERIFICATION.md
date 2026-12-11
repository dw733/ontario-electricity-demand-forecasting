# Verification

Checked on December 11, 2026 with Python 3.12.

## Automated tests

`python -m unittest discover -s tests -v`: **11 tests passed**.

## Run and interaction checks

- Live HTTP checks: clean data, delayed-feed blocking, duplicate-header rejection, forecast and backtest exports.
- JavaScript DOM checks: scenario changes, restoring the snapshot and evaluation navigation.

Interface interactions were checked with a JavaScript DOM runtime against the actual pages and running APIs. This checks controls and application logic; it does not establish native browser layout or rendering.
