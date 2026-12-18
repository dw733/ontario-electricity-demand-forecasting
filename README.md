# Ontario electricity demand forecasting

Which model would I trust on a high-demand day? Across **17,541 evaluation hours**, boosted trees averaged 670 MW of absolute error. On the 2,779 peak hours, yesterday’s demand did better at 886 MW versus 1,075 MW. The trees underpredicted those peaks by 863 MW on average.

[**Compare the forecasts**](https://dw733.github.io/applied-data-science-portfolio/electricity.html) · [Download HTML](https://github.com/dw733/ontario-electricity-demand-forecasting/raw/refs/heads/main/explore.html)

![Ontario electricity demand forecasting interactive preview](preview.png)

Select a quarter in the demo to see how much error the trees added or removed compared with repeating yesterday’s demand.

The [quarterly study](seasons.json) uses 26,303 IESO readings from 2023–25. Models refit each quarter from 2024 onward using earlier quarters. The tree model with temperature averaged 682 MW overall. A two-day lag keeps temperature observations in the past. Toronto is only one weather station proxy for a province. Historical revisions limit what this says about real-time performance.

Run `python seasons.py` to retrieve earlier [IESO annual reports](https://reports-public.ieso.ca/public/Demand/) and [Open-Meteo historical weather](https://open-meteo.com/) and rebuild the metrics. Weather attribution [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original 2025 app below also checks that every required previous-week reading is available.

[![Project checks](https://github.com/dw733/ontario-electricity-demand-forecasting/actions/workflows/tests.yml/badge.svg)](https://github.com/dw733/ontario-electricity-demand-forecasting/actions/workflows/tests.yml)

## Original 2025 forecast and data checks

An electricity forecast is only as good as the data behind it, so this project treats the data check as the product rather than a preliminary step. The app reads an actual IESO hourly demand snapshot and refuses to release a forecast when that snapshot has a problem: a missing recent hour, a conflicting duplicate, an invalid reading or a delayed feed.

On the bundled 2025 report, the snapshot holds **8,759 readings** with one absent observation at **2025-05-01 HE01**. Rather than fill the gap, the app reports it, leaves it missing and records what it does to coverage. When the data does pass, the forecast is compared against previous-day and previous-week baselines on a chronological split.

**What this demonstrates for a data role:** a release gate that can say no, a documented reason every time it does, and a result that reports where the model loses rather than only where it wins.

## Start locally

Use Python 3.11 or 3.12. No API key, paid service or database account is needed.

```bash
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

Then run:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:8765**. The CSV is bundled, so the app works offline after installing dependencies.

## A 90-second demonstration

1. Inspect the source, coverage and selected model on Overview.
2. Choose **Feed delayed by 12 hours**. The forecast is withheld and the last 48 required hours are checked against the original snapshot clock.
3. Open **Data checks** to inspect the explanation. Restore the bundled snapshot.
4. Open **Evaluation**. Compare average error with high-demand error and the actual coverage of the uncertainty band.
5. Export the backtest CSV and JSON report. Both preserve the snapshot hash; the JSON also records thresholds, split dates, all findings and provenance.

## What makes the experiment useful

| Decision | Implementation |
|---|---|
| Which readings can be used? | Invalid values are quarantined; conflicting duplicate hours are withheld; identical duplicates are collapsed. No missing demand is imputed. |
| When can the app release a forecast? | All latest 48 hours must be present, historical hour coverage must reach 99%, and at least 56 days of readings must exist. These are explicit portfolio policies, not IESO or OPG standards. |
| What is known at forecast time? | Features use the calendar and demand at least 24 hours earlier. A forecast issued after the last completed day can use them for the next 24 hours. |
| How is the model selected? | Training comes first, followed by seven days for model/alpha selection, seven different days for band calibration, and a final 14-day test. |
| What does the band mean? | A symmetric band based on the calibration block's 90th percentile absolute error. Its actual test coverage is measured; a 90% future guarantee is not claimed. |
| How can someone inspect the result? | Exported predictions, a source hash, split dates, baselines, tests and a frozen benchmark are included. |

## Recorded results

The complete reproducible output is in [docs/benchmark.json](docs/benchmark.json). On the bundled snapshot, model selection chose Ridge with alpha 0.1. The untouched final test contains 336 hours.

| Model | Test MAE, MW | Test RMSE, MW | High-demand MAE, MW |
|---|---:|---:|---:|
| Previous day | 736.61 | 911.01 | 716.33 |
| Previous week | 964.32 | 1,145.65 | 703.00 |
| Selected Ridge | 712.29 | 874.79 | 825.45 |

Read the two results together. Ridge lowers average absolute error by about **3.3%** against the previous-day baseline, and the simple baselines do better on the high-demand subset, so the model is not the better choice everywhere: it wins on average error and loses on high-demand hours. The measured band coverage of **82.44%** against a nominal 90% is reported for the same reason. A single overall score would hide both disagreements. The benchmark records the subset size and its training-derived threshold.

The next-day panel is a continuation of the historical snapshot using the same frozen evaluated model. It is not a live Ontario forecast. The data describes Ontario-wide demand, not demand or operating capacity at an OPG site.

## Verify it

```bash
python -m unittest discover -s tests -v
```

Tests cover hour-ending parsing, invalid values, duplicate rules, all four stress cases, chronological separation and a perturbation check showing that test labels cannot change model selection. The code does not train on the final test block.

## Project map

- `grid_evidence/data.py`: CSV reading, fault injection and the data release gate.
- `grid_evidence/models.py`: time-safe features, model selection, calibration and test metrics.
- `app.py`: local API and exports.
- `web/`: responsive interface, SVG charts and visible failure states.
- `scripts/fetch_ieso.py`: explicit refresh of the public source.
- [MODEL_CARD.md](MODEL_CARD.md): assumptions and evaluation limits.
- [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md): code reading and explanation prompts.

## Data and attribution

Source: [IESO Hourly Demand Report, 2025](https://reports-public.ieso.ca/public/Demand/PUB_Demand_2025.csv), retrieved December 9, 2026. [IESO report directory](https://reports-public.ieso.ca/public/Demand/) and [data directory](https://www.ieso.ca/power-data/data-directory).

Copyright © 2004-2026 Independent Electricity System Operator, all rights reserved. This information is subject to the Terms of Use set out in the IESO’s website (www.ieso.ca).

Data is governed by the [IESO terms](https://www.ieso.ca/terms-of-use), not the project's code licence. Report values may include revisions published after the original delivery date. This is a retrospective analysis, not a point-in-time archive. It is an independent student portfolio project, with no OPG or IESO affiliation or endorsement.

[Verification record](docs/VERIFICATION.md)

Independent project. AI assistance used for development and documentation.
