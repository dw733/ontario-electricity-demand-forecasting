# Model and data card

## Intended use

Demonstrate data-quality reasoning, reproducible reporting and chronological model evaluation using public Ontario electricity data. The app supports inspection and learning. It does not recommend generator dispatch, equipment operation or an OPG maintenance schedule.

## Input and clock

The public report has Date, Hour, Market Demand and Ontario Demand columns after a short preamble. Only Ontario Demand is the target, in MW. Hour Ending is kept as a reported market label from 1 through 24. The internal naive datetime is an indexing convention: HE01 becomes that date's index hour 00. It is not an assertion that the time is UTC, nor a conversion to daylight-saving civil time.

The bundled 2025 snapshot has 8,759 source readings. The report lacks 2025-05-01 HE01. No cause is inferred. The original report creation line and downloaded-file SHA-256 are retained in `data/manifest.json`.

## Features

Previous-day demand, previous-week demand, sine and cosine encodings of hour and day of week, and a weekend indicator. For a forecast horizon of at most 24 hours, the demand features are available at the preceding end-of-day origin. Rows whose lag features are unavailable are excluded, with the evaluation block sizes reported.

## Splits and selection

Training ends before the final 28 days. The next seven days select the Ridge alpha and compare Ridge with the two seasonal baselines. After selecting the model family and alpha, Ridge is refitted on training plus the selection period, ending before calibration. The following seven days calibrate the selected model's absolute-error band. The last 14 days are used only for final evaluation. The model is not refitted after calibration or test.

Within the final test, each day's demand features use observations available before that day. Later test days can use earlier observed test days as lag inputs, matching a rolling next-day evaluation with a frozen fitted model. This is not a single 14-day-ahead forecast.

## Release policy

- Complete observations for the latest 48 expected market hours.
- At least 99% coverage between the first and last valid reported hours.
- At least 56 days of hourly observations.

These thresholds are design choices for this project. They are not validated operating policies. Stress scenarios alter only an in-memory copy and preserve the original analysis clock, so a delayed feed cannot redefine itself as fresh.

## Metrics and uncertainty

MAE, RMSE, signed bias, WAPE, test-hour coverage and high-demand MAE are reported. High-demand means actual test demand exceeds the 90th percentile of pre-calibration fitting targets. This definition is fixed before test evaluation. The subset count is included because small subsets are easy to overinterpret.

The interval uses a calibration residual quantile. It is not a formal independent-data conformal guarantee: time dependence and changing demand conditions can reduce coverage. The recorded 82.44% test coverage is below its nominal 90% level and should be discussed openly.

## Limits and next experiment

One retrospective year, revised source values, a single chronological holdout, no weather or holiday features, and no regional/site load model. A next version should evaluate multiple monthly rolling origins, add weather information that was actually available at each forecast time, test holiday effects, and recalibrate on a separate rolling block. A forecast archive would be needed to reproduce a true point-in-time comparison with published forecasts.
