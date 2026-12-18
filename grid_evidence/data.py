"""Read IESO hour-ending labels without silently converting market time to DST."""
import csv
from collections import defaultdict
from datetime import datetime, timedelta
from io import StringIO
from math import isfinite


def label(stamp):
    return f"{stamp:%Y-%m-%d} HE{stamp.hour + 1:02d}"


def read_demand(text):
    lines = text.lstrip('\ufeff').splitlines()
    start = next((i for i, line in enumerate(lines)
                  if line.lower().replace(' ', '').startswith('date,hour,')), None)
    if start is None:
        raise ValueError('Expected IESO columns Date, Hour, Market Demand, Ontario Demand.')
    reader = csv.DictReader(StringIO('\n'.join(lines[start:])))
    normalized = [name.strip().lower().replace(' ', '') for name in reader.fieldnames]
    if len(set(normalized)) != len(normalized):
        raise ValueError('Duplicate normalized CSV columns are not accepted.')
    fields = dict(zip(normalized, reader.fieldnames))
    if not {'date', 'hour', 'ontariodemand'} <= fields.keys():
        raise ValueError('Date, Hour and Ontario Demand are required.')
    groups, issues = defaultdict(list), []
    row_count = 0
    for line, row in enumerate(reader, start=start + 2):
        if not any(v for v in row.values()):
            continue
        row_count += 1
        try:
            if None in row or any(v is None for v in row.values()):
                raise ValueError('Wrong number of CSV values')
            day = datetime.strptime(row[fields['date']].strip(), '%Y-%m-%d')
            hour = int(row[fields['hour']])
            if not 1 <= hour <= 24:
                raise ValueError('Hour must be an integer from 1 to 24')
            stamp = day + timedelta(hours=hour - 1)
            value = float(row[fields['ontariodemand']])
            if not isfinite(value) or not 0 < value <= 100000:
                raise ValueError('Ontario demand must be finite and between 0 and 100,000 MW')
            groups[stamp].append((line, value))
        except (ValueError, TypeError, KeyError) as exc:
            issues.append({'kind': 'invalid_row', 'level': 'error', 'row': line,
                           'hour': row.get(fields['date'], ''), 'detail': str(exc)})
    series = {}
    for stamp, entries in groups.items():
        if len({value for _, value in entries}) > 1:
            issues.append({'kind': 'conflicting_duplicate', 'level': 'error',
                           'row': entries[-1][0], 'hour': label(stamp),
                           'detail': 'Conflicting readings: all values for this hour quarantined.'})
        else:
            series[stamp] = entries[0][1]
            if len(entries) > 1:
                issues.append({'kind': 'identical_duplicate', 'level': 'warning',
                               'row': entries[-1][0], 'hour': label(stamp),
                               'detail': 'Identical readings collapsed to one observation.'})
    if not series:
        raise ValueError('No usable demand readings remain after validation.')
    return dict(sorted(series.items())), issues, row_count


def perturb(text, scenario):
    """Inject known faults into a separate in-memory copy for a reproducible stress test."""
    allowed = {'clean', 'missing_hours', 'conflicting_duplicate', 'delayed_feed', 'invalid_reading'}
    if scenario not in allowed:
        raise ValueError('Unknown data scenario.')
    if scenario == 'clean':
        return text
    lines = text.splitlines()
    if len(lines) < 60:
        raise ValueError('Stress tests need at least 60 data rows.')
    if scenario == 'missing_hours':
        del lines[-12:-9]
    elif scenario == 'delayed_feed':
        del lines[-12:]
    elif scenario == 'conflicting_duplicate':
        row = next(csv.reader([lines[-6]]))
        row[-1] = str(float(row[-1]) + 900)
        lines.append(','.join(row))
    elif scenario == 'invalid_reading':
        row = next(csv.reader([lines[-3]]))
        row[-1] = '-200'
        lines[-3] = ','.join(row)
    return '\n'.join(lines) + '\n'


def audit(series, issues, row_count, as_of):
    first, last = min(series), max(series)
    expected = int((last - first).total_seconds() / 3600) + 1
    coverage = len(series) / expected
    recent = [as_of - timedelta(hours=h) for h in range(48, 0, -1)]
    missing = [stamp for stamp in recent if stamp not in series]
    recent_set = set(recent)
    historical_gaps = []
    point = first
    while point <= last:
        if point not in series and point not in recent_set:
            historical_gaps.append(point)
        point += timedelta(hours=1)
    issues = issues + [{'kind': 'historical_gap', 'level': 'warning', 'row': None,
                        'hour': label(stamp),
                        'detail': 'No reported observation. Left missing; not silently imputed.'}
                       for stamp in historical_gaps]
    lag = max(0, (as_of - (last + timedelta(hours=1))).total_seconds() / 3600)
    reasons = []
    if any(as_of + timedelta(hours=h-168) not in series for h in range(24)):
        reasons.append("Missing previous-week readings required for the next 24 hours.")
    if lag > 0:
        reasons.append(f'Feed is {lag:g} hours behind the analysis clock.')
    if missing:
        reasons.append(f'{len(missing)} of the latest 48 required hours are missing or quarantined.')
    if coverage < 0.99:
        reasons.append('Historical hour coverage is below the 99% threshold.')
    if len(series) < 24 * 56:
        reasons.append('At least 56 days of hourly history are required.')
    if missing:
        issues = issues + [{'kind': 'missing_hour', 'level': 'error', 'row': None,
                            'hour': label(stamp), 'detail': 'Required recent observation is unavailable.'}
                           for stamp in missing]
    return {
        'ready': not reasons, 'status': 'blocked' if reasons else ('review' if issues else 'ready'),
        'reasons': reasons, 'input_rows': row_count, 'valid_hours': len(series),
        'coverage_pct': round(coverage * 100, 3), 'feed_lag_hours': lag,
        'missing_recent': len(missing), 'issue_count': len(issues), 'issues': issues,
        'first_hour': label(first), 'last_hour': label(last),
        'as_of': as_of.isoformat(), 'thresholds': {'recent_hours': 48, 'coverage_pct': 99, 'minimum_days': 56},
    }
