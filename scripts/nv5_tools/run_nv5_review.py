import json
import os
from pathlib import Path
import time

root = Path(__file__).resolve().parents[2]
os.chdir(root)
path = root / 'notebooks/05_NV5_demand_forecasting.ipynb'
notebook = json.loads(path.read_text(encoding='utf-8'))
ns = {'__file__': str(path)}
for i in (2, 4, 6, 8, 10):
    exec(compile(''.join(notebook['cells'][i]['source']), f'cell_{i}', 'exec'), ns)
out = root / 'outputs/nv5_method_review_20261119'
out.mkdir(exist_ok=True)
start = time.perf_counter()
ns['main'](['--cluster-map', str(root / 'data/processed/station_cluster_map.csv'),
            '--splits-json', str(root / 'reports/nv5_splits.json'), '--output-dir', str(out)])
print('Total wall seconds:', time.perf_counter()-start, flush=True)
