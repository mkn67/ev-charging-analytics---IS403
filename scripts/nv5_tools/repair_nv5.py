import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
p = root / 'notebooks/05_NV5_demand_forecasting.ipynb'
n = json.loads(p.read_text(encoding='utf-8'))
def source(i): return ''.join(n['cells'][i]['source'])
def put(i, s): n['cells'][i]['source'] = s.splitlines(keepends=True)

put(0, '# NV5 — Dự báo số cổng có phiên kết nối và số phiên bắt đầu\n\n'
    'Gán 47 tên trạm vào 9 cụm vị trí theo từng phiên; chuẩn hóa MAC/cổng riêng để đếm cổng vật lý. '
    'Chạy các cell theo thứ tự. Cell audit chỉ kiểm tra đầu vào; cell cuối mới huấn luyện mô hình.\n\n'
    'Đánh giá dự báo một bước 15 phút: quan sát đến t−1, tham số fit trên train, chọn cấu hình bằng validation; '
    'test 2019 và stress 2020 chỉ dùng để đánh giá. Đây không phải dự báo cả ngày khi chưa có quan sát cập nhật.\n')
put(3, '## 2. Nạp NV1 và gán cụm theo vị trí của từng phiên\n\n'
    '`port_id = {MAC}_Port_{Port Number}`: MAC viết hoa, bỏ dấu phân cách, số cổng bỏ hậu tố `.0`. '
    'Không thay đổi parquet NV1. Cụm theo Station Name giúp xử lý cổng chuyển từ HAMILTON sang BRYANT. '
    'Thiếu định danh hoặc tên trạm chưa có mapping thì dừng để đối soát.\n')
s = source(2).replace('import argparse', 'import argparse\nimport time\nimport hashlib\nimport platform\nfrom importlib.metadata import version')
s += '''
def _normalize_port_id(values):
    parts = values.astype("string").str.rsplit("_Port_", n=1, expand=True)
    if parts.shape[1] != 2:
        return pd.Series(pd.NA, index=values.index, dtype="string")
    return _expected_port_id(pd.DataFrame({"MAC Address": parts[0], "Port Number": parts[1]}))


def clip_to_port_limit(values, port_limit=None):
    # Compatibility helper. Evaluation never uses a future-derived capacity cap.
    return np.clip(np.asarray(values, dtype=float), 0, port_limit)
'''
put(2, s)
s = source(4).replace('    df["port_id"] = _expected_port_id(df)', '''    expected = _expected_port_id(df)
    if "port_id" in df:
        actual = _normalize_port_id(df["port_id"])
        mismatch = expected.notna() & df["port_id"].notna() & actual.ne(expected).fillna(True)
        if mismatch.any():
            raise ValueError("Stored port_id disagrees with MAC Address + Port Number")
    df["port_id"] = expected''').replace('    valid = df.is_valid_session.fillna(False)', '    valid = df.get("is_valid_session", pd.Series(True, index=df.index)).fillna(False)')
put(4, s)
s = source(6).replace('for lag in (1, 4, 96, 672)', 'for lag in (1, 2, 4, 96, 672)').replace('for window in (4, 96, 672)', 'for window in (4, 12, 96, 672)')
s = s.replace('        slot = t.hour * 4 + t.minute // 15\n        dow = t.dayofweek', '''        if not t.is_unique or not (t.to_series().diff().dropna() == STEP).all():
            raise ValueError("Each cluster must have a unique regular 15-minute UTC grid")
        local = t.tz_localize("UTC").tz_convert("America/Los_Angeles")
        slot = local.hour * 4 + local.minute // 15
        dow = local.dayofweek''').replace('s["month"] = t.month.astype(int)', '''s["month"] = local.month.astype(int)
        s["year"] = local.year.astype(int)
        s["post_policy"] = (local.tz_localize(None) >= pd.Timestamp("2017-08-01")).astype(int)''')
put(6, s)
put(8, '''def metrics(y, p):
    y = np.asarray(y, dtype=float)
    return {"MAE": float(mean_absolute_error(y, p)),
            "RMSE": float(np.sqrt(mean_squared_error(y, p))),
            "R2": float(r2_score(y, p)),
            "constant_target": bool(np.ptp(y) == 0)}


def _parse_splits(splits):
    keys = ("train_end_utc", "validation_end_utc", "test_end_utc")
    train_end, validation_end, test_end = [pd.to_datetime(splits[k], utc=True).tz_convert(None) for k in keys]
    if not train_end < validation_end < test_end:
        raise ValueError("Require train_end_utc < validation_end_utc < test_end_utc")
    stress = splits.get("stress_start_utc")
    stress = pd.to_datetime(stress, utc=True).tz_convert(None) if stress is not None else None
    if stress is not None and stress < test_end:
        raise ValueError("stress_start_utc must be at or after test_end_utc")
    if splits.get("stress_end_utc") is not None:
        end = pd.to_datetime(splits["stress_end_utc"], utc=True).tz_convert(None)
        if stress is None or end <= stress:
            raise ValueError("stress_end_utc must follow stress_start_utc")
    return train_end, validation_end, test_end, stress


def ridge_predictions(train, validation, test, features, target, alpha=10.0):
    scaler = StandardScaler().fit(train[features])
    model = Ridge(alpha=alpha).fit(scaler.transform(train[features]), train[target])
    return model.predict(scaler.transform(validation[features])), model.predict(scaler.transform(test[features])), scaler


def run_target(series, target, splits):
    from xgboost import XGBRegressor
    train_end, validation_end, test_end, stress_start = _parse_splits(splits)
    data = add_features(series, target)
    cols = [c for c in data if c not in {target, "cluster_id", "timestamp_utc"}]
    records, frames, timings, candidates, importance = [], [], [], [], []
    for cluster, d in data.groupby("cluster_id", sort=True):
        d = d.sort_values("timestamp_utc")
        train = d.loc[d.timestamp_utc < train_end]
        parts = {"validation": d.loc[(d.timestamp_utc >= train_end) & (d.timestamp_utc < validation_end)],
                 "test": d.loc[(d.timestamp_utc >= validation_end) & (d.timestamp_utc < test_end)]}
        if stress_start is not None:
            mask = d.timestamp_utc >= stress_start
            if splits.get("stress_end_utc"):
                mask &= d.timestamp_utc < pd.to_datetime(splits["stress_end_utc"], utc=True).tz_convert(None)
            parts["stress_2020"] = d.loc[mask]
        if train.empty or any(part.empty for part in parts.values()):
            raise ValueError(f"Empty chronological split for {cluster}")
        assert train.timestamp_utc.max() < parts["validation"].timestamp_utc.min()
        assert parts["validation"].timestamp_utc.max() < parts["test"].timestamp_utc.min()
        hist = train.groupby(["dow", "slot"])[target].mean()
        default = float(train[target].mean())
        predictions = {"Historical Mean": {name: np.array([hist.get((int(r.dow), int(r.slot)), default)
                        for r in part.itertuples()]) for name, part in parts.items()}}
        for label, lag in (("Persistence t-1", 1), ("Persistence Day t-96", 96), ("Persistence Week t-672", 672)):
            predictions[label] = {name: part[f"lag_{lag}"].to_numpy() for name, part in parts.items()}
        scaler = StandardScaler().fit(train[cols])
        x_train = scaler.transform(train[cols])
        x_val = scaler.transform(parts["validation"][cols])
        configs = {"Ridge": [{"alpha": a} for a in (0.1, 1, 10, 100)],
                   "Random Forest": [{"n_estimators": 60, "max_depth": 12, "min_samples_leaf": 4}],
                   "XGBoost": [{"n_estimators": 100, "max_depth": 3}, {"n_estimators": 160, "max_depth": 4}]}
        for name, grid in configs.items():
            best, best_error, best_params = None, float("inf"), None
            for params in grid:
                start = time.perf_counter()
                if name == "Ridge":
                    model = Ridge(**params).fit(x_train, train[target])
                    pred = model.predict(x_val)
                elif name == "Random Forest":
                    model = RandomForestRegressor(**params, random_state=SEED, n_jobs=2).fit(train[cols], train[target])
                    pred = model.predict(parts["validation"][cols])
                else:
                    model = XGBRegressor(**params, learning_rate=.05, subsample=.85, colsample_bytree=.9,
                        tree_method="hist", objective="reg:squarederror", random_state=SEED, n_jobs=2).fit(train[cols], train[target])
                    pred = model.predict(parts["validation"][cols])
                elapsed = time.perf_counter() - start
                error = metrics(parts["validation"][target], np.maximum(0, pred))["RMSE"]
                candidates.append({"cluster_id": cluster, "target": target, "model": name,
                    "params": json.dumps(params), "validation_RMSE": error, "fit_and_validation_seconds": elapsed})
                if error < best_error:
                    best, best_error, best_params = model, error, params
            start = time.perf_counter()
            predictions[name] = {label: np.maximum(0, best.predict(scaler.transform(part[cols]) if name == "Ridge" else part[cols]))
                                 for label, part in parts.items()}
            timings.append({"cluster_id": cluster, "target": target, "model": name,
                            "selected_params": json.dumps(best_params), "prediction_seconds": time.perf_counter()-start})
            if name == "XGBoost" and hasattr(best, "feature_importances_"):
                importance.extend({"cluster_id": cluster, "target": target, "feature": feature, "gain_normalized": float(value)}
                                  for feature, value in zip(cols, best.feature_importances_))
        for name, pred_parts in predictions.items():
            for label, part in parts.items():
                pred = np.maximum(0, np.asarray(pred_parts[label], dtype=float))
                records.append({"cluster_id": cluster, "target": target, "model": name, "split": label,
                    "train_rows": len(train), "validation_rows": len(parts["validation"]), "test_rows": len(parts["test"]),
                    "evaluation_rows": len(part), "train_end_utc": str(train_end),
                    "validation_end_utc": str(validation_end), "test_end_utc": str(test_end), **metrics(part[target], pred)})
                frames.append(pd.DataFrame({"cluster_id": cluster, "target": target, "model": name,
                    "split": label, "timestamp_utc": part.timestamp_utc.to_numpy(),
                    "y_true": part[target].to_numpy(), "y_pred": pred}))
        print(f"{target} / {cluster}: train={len(train)}, validation={len(parts['validation'])}, test={len(parts['test'])}", flush=True)
    score = pd.DataFrame(records)
    score.attrs["candidates"] = candidates
    score.attrs["timings"] = timings
    score.attrs["importance"] = importance
    return score, pd.concat(frames, ignore_index=True)
''')
put(10, '''def main(argv=None):
    parser = argparse.ArgumentParser(description="NV5 audited one-step experiment")
    parser.add_argument("--cluster-map", required=True)
    parser.add_argument("--splits-json", required=True)
    parser.add_argument("--output-dir", default=str(OUT))
    args = parser.parse_args(argv)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with open(args.splits_json, encoding="utf-8") as f:
        splits = json.load(f)
    _parse_splits(splits)
    df, provenance, source_audit = load_sessions()
    df = attach_clusters(df, args.cluster_map)
    series, series_audit = make_regular_series(df)
    series_audit.update({"source": provenance, **source_audit, "cluster_mapping": df.attrs["cluster_mapping"]})
    (out / "data_audit.json").write_text(json.dumps(series_audit, indent=2), encoding="utf-8")
    series.to_csv(out / "timeseries_15min.csv", index=False)
    scores_all, candidates, timings, importance = [], [], [], []
    for number, target in enumerate(("occupancy_ports", "session_arrivals")):
        scores, predictions = run_target(series, target, splits)
        candidates.extend(scores.attrs["candidates"])
        timings.extend(scores.attrs["timings"])
        importance.extend(scores.attrs["importance"])
        scores.attrs = {}
        scores_all.append(scores)
        predictions.to_csv(out / "baseline_predictions.csv", index=False, mode="w" if number == 0 else "a", header=number == 0)
        del predictions
    comparison = pd.concat(scores_all, ignore_index=True)
    comparison.to_csv(out / "nv5_model_comparison.csv", index=False)
    pd.DataFrame(candidates).to_csv(out / "validation_candidates.csv", index=False)
    pd.DataFrame(timings).to_csv(out / "model_timings.csv", index=False)
    pd.DataFrame(importance).to_csv(out / "feature_importance.csv", index=False)
    for label, values in (("all_clusters", comparison), ("nonconstant_clusters", comparison.loc[~comparison.constant_target])):
        values.groupby(["target", "split", "model"])[["MAE", "RMSE", "R2"]].mean().to_csv(out / f"summary_{label}.csv")
    manifest = {"elapsed_seconds": time.perf_counter()-start, "splits": splits, "seed": SEED,
        "forecast": "one step; actual target available through t-1; frozen train models",
        "calendar_timezone": "America/Los_Angeles", "python": platform.python_version(),
        "packages": {k: version(k) for k in ("numpy", "pandas", "scikit-learn", "xgboost")},
        "notebook_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest() if "__file__" in globals() else None,
        "mapping_sha256": hashlib.sha256(Path(args.cluster_map).read_bytes()).hexdigest(),
        "metric_rows": len(comparison), "limitations": ["No time-varying availability: zero means no observed sessions, not confirmed downtime/free capacity", "Constant-target R2 excluded from nonconstant summary", "No causal or multi-step forecast claim"]}
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Completed:", out, "seconds:", round(manifest["elapsed_seconds"], 2))
    return comparison
''')
for i in (2,4,6,8,10): n['cells'][i]['metadata']['tags']=['nv5-definitions']
n['cells'][12]['metadata']['tags']=['nv5-audit']
n['cells'][14]['metadata']['tags']=['nv5-run']
put(14, '''# Keep previous runs intact. A new folder is created for every full experiment.
run_dir = OUT / pd.Timestamp.now(tz="UTC").strftime("run_%Y%m%dT%H%M%SZ")
main(["--cluster-map", str(ROOT / "data/processed/station_cluster_map.csv"),
      "--splits-json", str(ROOT / "reports/nv5_splits.json"), "--output-dir", str(run_dir)])
''')
put(13, '## 7. Huấn luyện và chấm điểm toàn bộ\n\n'
    'Cell dưới thực sự fit mô hình; mỗi lần chạy tạo thư mục mới để không ghi đè kết quả cũ. '
    'Đọc run_manifest.json, validation_candidates.csv, model_timings.csv và hai bảng summary. '
    'Không dùng lại số liệu mục 4.5 cũ nếu chưa đối chiếu lượt chạy này. '
    'Lịch dùng giờ Palo Alto; lưới và ranh giới tập dùng UTC.\n')
for c in n['cells']:
    if c['cell_type']=='code':
        c['outputs']=[]; c['execution_count']=None
p.write_text(json.dumps(n,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
print('Notebook updated')
