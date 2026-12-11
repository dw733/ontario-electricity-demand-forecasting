"""Run: python app.py --port 8765"""
import argparse
import csv
from datetime import datetime, timedelta
from functools import lru_cache
import hashlib
from io import StringIO
import json
from pathlib import Path
from threading import Lock

from grid_evidence.data import audit, perturb, read_demand
from grid_evidence.models import evaluate
from localweb import ApiError, Response, run

ROOT = Path(__file__).resolve().parent
DEFAULT_TEXT = (ROOT / 'data/ontario_demand_2025.csv').read_text(encoding='utf-8-sig')
MANIFEST = json.loads((ROOT / 'data/manifest.json').read_text())
STATE = {'text': DEFAULT_TEXT, 'source': MANIFEST}
LOCK = Lock()


@lru_cache(maxsize=8)
def report(text, scenario):
    original, _, _ = read_demand(text)
    as_of = max(original) + timedelta(hours=1)
    modified = perturb(text, scenario)
    series, issues, rows = read_demand(modified)
    quality = audit(series, issues, rows, as_of)
    result = evaluate(series) if quality['ready'] else None
    return {'quality': quality, 'evaluation': result, 'scenario': scenario,
            'snapshot_sha256': hashlib.sha256(text.encode()).hexdigest(),
            'stress_snapshot_sha256': hashlib.sha256(modified.encode()).hexdigest()}


def current(scenario):
    with LOCK:
        text, source = STATE['text'], STATE['source'].copy()
    return {**report(text, scenario), 'source': source}


def application(method, path, query, payload):
    if method == 'GET' and path == '/api/health':
        return {'status': 'ok', 'project': 'Grid Evidence'}
    if method == 'GET' and path == '/api/report':
        return current(query.get('scenario', ['clean'])[0])
    if method == 'POST' and path == '/api/import':
        text = payload.get('csv')
        if not isinstance(text, str) or not text.strip():
            raise ApiError('Choose a non-empty IESO demand CSV.')
        parsed, _, _ = read_demand(text)
        if len(parsed) > 24 * 366 * 5:
            raise ApiError('Import up to five years of hourly data.')
        with LOCK:
            STATE.update(text=text, source={'name': 'User-imported demand CSV',
                                           'file_name': str(payload.get('name', 'upload.csv'))[:120],
                                           'source_url': None, 'kind': 'user_import'})
        return current('clean')
    if method == 'POST' and path == '/api/reset':
        with LOCK:
            STATE.update(text=DEFAULT_TEXT, source=MANIFEST)
        return current('clean')
    if method == 'GET' and path == '/api/export':
        result = current(query.get('scenario', ['clean'])[0])
        if query.get('format', ['json'])[0] == 'csv':
            if result['evaluation'] is None:
                raise ApiError('Evaluation is withheld until the data gate passes.', 409)
            rows = result['evaluation']['test_rows']
            stream = StringIO(newline='')
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]) + ['snapshot_sha256'])
            writer.writeheader()
            for row in rows:
                writer.writerow({**row, 'snapshot_sha256': result['snapshot_sha256']})
            return Response(stream.getvalue().encode(), 'text/csv; charset=utf-8',
                            headers={'Content-Disposition': 'attachment; filename="grid-evidence-backtest.csv"'})
        return Response(json.dumps(result, indent=2, allow_nan=False).encode(),
                        headers={'Content-Disposition': 'attachment; filename="grid-evidence-report.json"'})
    raise ApiError('Route not found.', 404)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Ontario demand data quality and forecast evaluation')
    parser.add_argument('--port', type=int, default=8765)
    run(application, ROOT / 'web', parser.parse_args().port)
