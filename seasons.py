"""Expanding quarterly fits with weather lagged by two calendar dates."""

from pathlib import Path
from datetime import datetime, timedelta
from urllib.request import urlopen
from collections import defaultdict
import hashlib, json, csv
from io import StringIO
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
WEATHER = "https://archive-api.open-meteo.com/v1/archive?latitude=43.65&longitude=-79.38&start_date=2023-01-01&end_date=2025-12-31&daily=temperature_2m_mean&timezone=America%2FToronto"


def source(name, url):
    p = ROOT / "cache" / name
    if not p.exists():
        p.parent.mkdir(exist_ok=True)
        with urlopen(url, timeout=90) as r:
            p.write_bytes(r.read())
    return p.read_bytes()


def inputs():
    series = {}
    hashes = {}
    for year in (2023, 2024, 2025):
        raw = (
            (ROOT / "data/ontario_demand_2025.csv").read_bytes()
            if year == 2025
            else source(
                f"{year}.csv",
                f"https://reports-public.ieso.ca/public/Demand/PUB_Demand_{year}.csv",
            )
        )
        hashes[str(year)] = hashlib.sha256(raw).hexdigest()
        for row in csv.DictReader(
            StringIO(
                raw.decode("utf-8-sig")[raw.decode("utf-8-sig").index("Date,Hour,") :]
            )
        ):
            hour = int(row["Hour"])
            stamp = datetime.fromisoformat(row["Date"]) + timedelta(hours=hour - 1)
            mw = float(row["Ontario Demand"])
            if (
                not 1 <= hour <= 24
                or stamp.year != year
                or stamp in series
                or not 0 < mw < 100000
            ):
                raise ValueError("Unexpected IESO data")
            series[stamp] = mw
    weather = json.loads(source("weather.json", WEATHER))["daily"]
    hashes["daily_weather"] = hashlib.sha256(
        json.dumps(weather, sort_keys=True).encode()
    ).hexdigest()
    temps = dict(zip(weather["time"], weather["temperature_2m_mean"], strict=True))
    return series, temps, hashes


def row(t, s, temps):
    prev = s.get(t - timedelta(hours=24))
    week = s.get(t - timedelta(hours=168))
    temp = temps.get((t - timedelta(days=2)).date().isoformat())
    if None in (prev, week, temp):
        return None
    return [
        prev,
        week,
        t.hour,
        t.weekday(),
        t.month,
        temp,
        max(0, 18 - temp),
        max(0, temp - 18),
    ]


def run():
    series, temps, hashes = inputs()
    rows = [(t, row(t, series, temps), y) for t, y in sorted(series.items())]
    rows = [r for r in rows if r[1] is not None]
    dates, x, y = zip(*rows)
    x = np.array(x)
    y = np.array(y)
    quarter = np.array([t.year * 4 + (t.month - 1) // 3 for t in dates])
    out = []
    for q in range(2024 * 4, 2026 * 4):
        train = quarter < q
        test = quarter == q
        high = y[test] >= np.quantile(y[train], 0.90)
        preds = {"Yesterday": x[test, 0], "Last week": x[test, 1]}
        for name, model, k in [
            ("Ridge", make_pipeline(StandardScaler(), Ridge(alpha=1)), 5),
            (
                "Trees",
                HistGradientBoostingRegressor(random_state=42, early_stopping=False),
                5,
            ),
            (
                "Trees + temp",
                HistGradientBoostingRegressor(random_state=42, early_stopping=False),
                8,
            ),
        ]:
            preds[name] = model.fit(x[train, :k], y[train]).predict(x[test, :k])
        for name, p in preds.items():
            err = p - y[test]
            out.append(
                dict(
                    period=f"{q//4} Q{q%4+1}",
                    model=name,
                    hours=len(p),
                    peak=int(high.sum()),
                    mae=round(abs(err).mean(), 2),
                    peak_mae=round(abs(err[high]).mean(), 2),
                    bias=round(err[high].mean(), 2),
                )
            )
    result = dict(rows=out, hashes=hashes, observations=len(series), weather=WEATHER)
    (ROOT / "seasons.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
