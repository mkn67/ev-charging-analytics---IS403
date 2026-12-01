import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
p = root / 'notebooks/05_NV5_demand_forecasting.ipynb'
nb = json.loads(p.read_text(encoding='utf-8'))
ns = {'__name__': 'nv5_method_audit'}
for c in nb['cells']:
    if c['cell_type'] == 'code' and 'nv5-definitions' in c.get('metadata', {}).get('tags', []):
        exec(compile(''.join(c['source']), str(p), 'exec'), ns)
out = root / 'outputs/nv5/method_audit_20261119'
scores = ns['main'](['--cluster-map', str(root / 'data/processed/station_cluster_map.csv'),
                     '--splits-json', str(root / 'reports/nv5_splits.json'),
                     '--output-dir', str(out)])
for name, data in [('all_clusters', scores), ('nonconstant_clusters', scores.loc[~scores.constant_target])]:
    summary = data.groupby(['target', 'split', 'model'])[['MAE', 'RMSE', 'R2']].mean()
    summary.to_csv(out / f'summary_{name}.csv')
    print(name, summary.to_string(), flush=True)
