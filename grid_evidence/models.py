"""Next-day forecasts, selected before a separate calibration and final test period."""
from datetime import timedelta
import math

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def features(stamp, series):
    """All demand features are at least 24 hours old: available for a next-day forecast."""
    yesterday = series.get(stamp - timedelta(hours=24))
    last_week = series.get(stamp - timedelta(hours=168))
    if yesterday is None or last_week is None:
        return None
    return [yesterday, last_week, math.sin(2 * math.pi * stamp.hour / 24),
            math.cos(2 * math.pi * stamp.hour / 24),
            math.sin(2 * math.pi * stamp.weekday() / 7),
            math.cos(2 * math.pi * stamp.weekday() / 7), float(stamp.weekday() >= 5)]


def scores(actual, prediction, high_threshold):
    actual, prediction = np.asarray(actual), np.asarray(prediction)
    error = prediction - actual
    high = actual >= high_threshold
    return {'mae_mw': round(float(np.abs(error).mean()), 2),
            'rmse_mw': round(float(np.sqrt(np.mean(error ** 2))), 2),
            'bias_mw': round(float(error.mean()), 2),
            'wape_pct': round(float(np.abs(error).sum() / np.abs(actual).sum() * 100), 2),
            'high_demand_mae_mw': round(float(np.abs(error[high]).mean()), 2) if high.any() else None,
            'high_demand_hours': int(high.sum()),
            'hours': len(actual)}


def evaluate(series):
    end = max(series) + timedelta(hours=1)
    test_start = end - timedelta(days=14)
    calibration_start = test_start - timedelta(days=7)
    selection_start = calibration_start - timedelta(days=7)
    samples = [(t, features(t, series), y) for t, y in sorted(series.items())]
    samples = [(t, x, y) for t, x, y in samples if x is not None]

    def block(start=None, stop=None):
        rows = [(t, x, y) for t, x, y in samples
                if (start is None or t >= start) and (stop is None or t < stop)]
        if not rows:
            raise ValueError('A chronological evaluation block has no valid samples.')
        return [r[0] for r in rows], np.asarray([r[1] for r in rows]), np.asarray([r[2] for r in rows])

    _, train_x, train_y = block(stop=selection_start)
    _, selection_x, selection_y = block(selection_start, calibration_start)
    calibration_times, calibration_x, calibration_y = block(calibration_start, test_start)
    test_times, test_x, test_y = block(test_start)
    candidates = []
    for alpha in (0.1, 1.0, 10.0, 100.0):
        model = make_pipeline(StandardScaler(), Ridge(alpha=alpha))
        model.fit(train_x, train_y)
        mae = float(np.abs(model.predict(selection_x) - selection_y).mean())
        candidates.append((mae, alpha))
    _, alpha = min(candidates)
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=alpha))
    _, fit_x, fit_y = block(stop=calibration_start)
    ridge.fit(fit_x, fit_y)
    # Model selection uses the original training fit, never the calibration or final test labels.
    selection_model = make_pipeline(StandardScaler(), Ridge(alpha=alpha)).fit(train_x, train_y)
    selection_mae = {
        'Previous day': float(np.abs(selection_x[:, 0] - selection_y).mean()),
        'Previous week': float(np.abs(selection_x[:, 1] - selection_y).mean()),
        'Ridge': float(np.abs(selection_model.predict(selection_x) - selection_y).mean()),
    }
    selected = min(selection_mae, key=selection_mae.get)

    def predict(name, matrix):
        return matrix[:, 0] if name == 'Previous day' else matrix[:, 1] if name == 'Previous week' else ridge.predict(matrix)

    calibration_prediction = predict(selected, calibration_x)
    residuals = np.abs(calibration_y - calibration_prediction)
    radius = float(np.quantile(residuals, 0.90, method='higher'))
    threshold = float(np.quantile(fit_y, 0.90))
    predictions = {name: predict(name, test_x) for name in selection_mae}
    chosen = predictions[selected]
    table = [{'name': name, 'selected': name == selected,
              'selection_mae_mw': round(selection_mae[name], 2),
              **scores(test_y, predictions[name], threshold)} for name in selection_mae]
    test_rows = []
    for i, stamp in enumerate(test_times):
        test_rows.append({'date': stamp.strftime('%Y-%m-%d'), 'hour_ending': stamp.hour + 1,
                          'actual_mw': float(test_y[i]), 'predicted_mw': round(float(chosen[i]), 2),
                          'previous_day_mw': float(test_x[i, 0]), 'previous_week_mw': float(test_x[i, 1]),
                          'lower_mw': round(max(0, float(chosen[i]) - radius), 2),
                          'upper_mw': round(float(chosen[i]) + radius, 2), 'model': selected})
    next_times = [end + timedelta(hours=h) for h in range(24)]
    next_x = [features(t, series) for t in next_times]
    forecast = []
    if all(x is not None for x in next_x):
        next_y = predict(selected, np.asarray(next_x))
        for stamp, value in zip(next_times, next_y):
            forecast.append({'date': stamp.strftime('%Y-%m-%d'), 'hour_ending': stamp.hour + 1,
                             'predicted_mw': round(float(value), 2),
                             'lower_mw': round(max(0, float(value) - radius), 2),
                             'upper_mw': round(float(value) + radius, 2)})
    hour_errors = []
    for hour in range(24):
        indices = [i for i, stamp in enumerate(test_times) if stamp.hour == hour]
        hour_errors.append({'hour_ending': hour + 1,
                            'mae_mw': round(float(np.abs(chosen[indices] - test_y[indices]).mean()), 2)
                            if indices else None})
    return {'selected': selected, 'ridge_alpha': alpha, 'models': table, 'test_rows': test_rows,
            'forecast': forecast, 'hour_errors': hour_errors,
            'band_radius_mw': round(radius, 2),
            'band_coverage_pct': round(float(np.mean(np.abs(chosen - test_y) <= radius) * 100), 2),
            'high_demand_threshold_mw': round(threshold, 2),
            'split': {'selection_start': selection_start.isoformat(),
                      'calibration_start': calibration_start.isoformat(), 'test_start': test_start.isoformat(),
                      'end': end.isoformat(), 'training_rows': len(train_y),
                      'selection_rows': len(selection_y), 'calibration_rows': len(calibration_y),
                      'test_rows': len(test_y), 'expected_test_rows': 336,
                      'test_coverage_pct': round(len(test_y) / 336 * 100, 2)},
            'notes': ['Historical report values may include later revisions.',
                      'Error bands are calibrated on seven separate days; serial dependence prevents a coverage guarantee.',
                      'Next-day preview uses the same frozen evaluated model, not a retrained production forecast.']}
