"""Explicitly refresh the bundled 2025 report; does not run automatically at app startup."""
import hashlib
import json
from datetime import date
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
URL='https://reports-public.ieso.ca/public/Demand/PUB_Demand_2025.csv'

if __name__=='__main__':
    with urlopen(URL,timeout=30) as response:
        data=response.read(2_000_001)
    if len(data)>2_000_000 or b'Date,Hour' not in data:
        raise ValueError('The response is not the expected small IESO demand CSV.')
    (ROOT/'data/ontario_demand_2025.csv').write_bytes(data)
    path=ROOT/'data/manifest.json'
    manifest=json.loads(path.read_text())
    manifest.update(retrieved_on=date.today().isoformat(),sha256=hashlib.sha256(data).hexdigest())
    path.write_text(json.dumps(manifest,indent=2))
    print('Refreshed',len(data),'bytes. Rerun the tests and benchmark before making new performance claims.')
