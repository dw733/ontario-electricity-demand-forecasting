# Explain the work, not just the interface

## Start with the problem

An analysis can look plausible even when its source data is incomplete. Grid Evidence makes the missing information visible and uses a release gate before showing a forecast. The real snapshot has a historical gap; four deliberate stress cases test more recent failures.

## Read the code in this order

1. `read_demand` in `data.py`: find the header, parse reported hour labels, reject invalid numbers and handle duplicates.
2. `audit`: inspect the complete recent-hour window and the historical coverage policy.
3. `features` in `models.py`: explain why a 24-hour lag is available for a next-day prediction.
4. `evaluate`: identify the training, selection, calibration and test boundaries. Follow the fitted scaler as well as the fitted Ridge model.
5. `current` and `/api/export` in `app.py`: connect the input snapshot to the exported evidence.

## Questions to practise

- Why is the feed delay checked against the original snapshot clock?
- What happens when two different readings share one hour?
- Why does HE24 stay on the report date as an hour-ending label?
- Why does a 3.3% average-error improvement not establish better performance during high-demand hours?
- Why is 82.44% observed coverage important when the band was calibrated at 90%?
- Can earlier test observations become lag inputs for later test days? Explain the next-day origin.
- What would change if this were a live system rather than a historical demonstration?

## Make one change you can defend

Try another chronological holdout, record the source hash and split dates, and explain whether the selected model changes. Do not choose a new test window because it produces a nicer score. Alternatively, add a holiday feature with a documented calendar source and compare it on a new held-out block.

## Relevant internship skills

OPG: data preparation, operational reporting, checking missing readings, time-based analysis and communicating limits. BMO: reliable metrics, baselines, validation separation and auditability. Durham Region, federal student roles and the AI Hub: reproducible public-data analysis and usable reporting.
