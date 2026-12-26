"""
02_train_models.py  -  trains the reference model and the advanced model   (task 6.2)

Run from the kit root folder:      python scripts/02_train_models.py

Reads    data/dataset.csv   (uses its 'split' column: train / test scenarios)
Writes   models/baseline_lr.joblib      (reference model: logistic regression)
         models/rf_float.joblib         (advanced model: small random forest, still in floating point)
         results/results_models.csv     (one table with all scores: copy it in your report)
         results/metrics.json, results/false_alarms_by_event.csv
         results/confusion_matrices.png, results/feature_importance.png
"""
import json
import os

import joblib
import matplotlib
matplotlib.use("Agg")                      # draw into files, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GridSearchCV, GroupKFold, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42
FEATURES = ["p", "vib", "f"]               # ORDER MATTERS: the chip uses the same order


def scores(y_true, y_pred):
    pr, rc, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", pos_label=1, zero_division=0)
    return dict(precision=float(pr), recall=float(rc), f1=float(f1), accuracy=float(accuracy_score(y_true, y_pred)))


def main():
    path = os.path.join("data", "dataset.csv")
    if not os.path.exists(path):
        raise SystemExit("data/dataset.csv not found. Run:  python scripts/01_make_dataset.py   (from the kit root folder)")
    df = pd.read_csv(path)
    X = df[FEATURES].to_numpy(dtype=float)
    y = df["label"].to_numpy(dtype=int)
    groups = df["scenario"].to_numpy()

    # ---- split BY SCENARIO (never by row): the test pipes are never seen during training ----
    if "split" in df.columns:                                   # decided by script 01 (with real vibration: also by recording)
        train_idx = np.where(df["split"].to_numpy() == "train")[0]
        test_idx = np.where(df["split"].to_numpy() == "test")[0]
    else:
        splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED)
        train_idx, test_idx = next(splitter.split(X, y, groups))
    assert set(groups[train_idx]).isdisjoint(set(groups[test_idx])), "LEAKAGE: a scenario is in both sets!"
    X_tr, X_te, y_tr, y_te, g_tr = X[train_idx], X[test_idx], y[train_idx], y[test_idx], groups[train_idx]
    src = ", ".join(sorted(df["vib_source"].unique())) if "vib_source" in df.columns else "unknown"
    print(f"vibration source in the data: {src}")
    print(f"train: {len(X_tr)} rows / {len(set(g_tr))} scenarios   test: {len(X_te)} rows / {len(set(groups[test_idx]))} scenarios")
    print(f"leak share  train {100 * y_tr.mean():.1f} %   test {100 * y_te.mean():.1f} %")

    # ---- reference model (baseline) ----
    baseline = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000, random_state=SEED))
    baseline.fit(X_tr, y_tr)
    s_base = scores(y_te, baseline.predict(X_te))

    # ---- advanced model: small random forest; settings chosen by cross-validation on the TRAIN scenarios only ----
    grid = {"n_estimators": [4, 8, 12], "max_depth": [4, 6, 8], "min_samples_leaf": [5, 10, 20]}
    search = GridSearchCV(RandomForestClassifier(class_weight="balanced", random_state=SEED, n_jobs=1),
                          grid, cv=GroupKFold(n_splits=5), scoring="f1", refit=True)
    search.fit(X_tr, y_tr, groups=g_tr)
    forest = search.best_estimator_
    s_rf = scores(y_te, forest.predict(X_te))
    n_nodes = int(sum(e.tree_.node_count for e in forest.estimators_))
    print("best forest settings:", search.best_params_, f"  CV F1 = {search.best_score_:.3f}   nodes = {n_nodes}")

    # ---- where does the forest make mistakes? (rows with label 0 predicted as leak, by type of event) ----
    ev_te = df["event"].to_numpy()[test_idx]
    pred_rf = forest.predict(X_te)
    fa = []
    for ev in sorted(set(ev_te[y_te == 0])):
        m = (ev_te == ev) & (y_te == 0)
        if m.sum() >= 10:
            fa.append(dict(event=ev, rows=int(m.sum()), predicted_leak=int(pred_rf[m].sum()), false_alarm_rate=round(float(pred_rf[m].mean()), 3)))
    fa_df = pd.DataFrame(fa).sort_values("false_alarm_rate", ascending=False)
    os.makedirs("results", exist_ok=True)
    fa_df.to_csv(os.path.join("results", "false_alarms_by_event.csv"), index=False)

    rows = [
        dict(model="Baseline: logistic regression", **s_base, size_note="4 numbers (3 weights + 1 bias) + scaler"),
        dict(model="Advanced: random forest (float)", **s_rf, size_note=f"{len(forest.estimators_)} trees, {n_nodes} nodes"),
    ]
    res = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True)
    os.makedirs("models", exist_ok=True)
    res.round(4).to_csv(os.path.join("results", "results_models.csv"), index=False)
    print("\nRESULTS ON THE TEST SCENARIOS (class 'leak' = 1)")
    print(res.round(3).to_string(index=False))

    joblib.dump(baseline, os.path.join("models", "baseline_lr.joblib"))
    joblib.dump(forest, os.path.join("models", "rf_float.joblib"))
    with open(os.path.join("models", "split.json"), "w") as fh:
        json.dump(dict(seed=SEED, test_scenarios=sorted(int(s) for s in set(groups[test_idx])),
                       train_scenarios=sorted(int(s) for s in set(g_tr)), features=FEATURES), fh)
    with open(os.path.join("results", "metrics.json"), "w") as fh:
        json.dump(dict(baseline=s_base, random_forest_float=s_rf, best_params=search.best_params_,
                       cv_f1=float(search.best_score_), n_nodes=n_nodes, n_train=int(len(X_tr)), n_test=int(len(X_te))), fh, indent=2)

    # ---- pictures for the report ----
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6))
    for ax, name, model in [(axes[0], "Baseline (logistic regression)", baseline), (axes[1], "Random forest (float)", forest)]:
        cm = confusion_matrix(y_te, model.predict(X_te), labels=[0, 1])
        ax.imshow(cm, cmap="Blues")
        for (i, j), v in np.ndenumerate(cm):
            ax.text(j, i, str(v), ha="center", va="center", color="white" if v > cm.max() / 2 else "black", fontsize=12)
        ax.set_xticks([0, 1]); ax.set_xticklabels(["normal", "leak"]); ax.set_yticks([0, 1]); ax.set_yticklabels(["normal", "leak"])
        ax.set_xlabel("model says"); ax.set_ylabel("reality"); ax.set_title(name, fontsize=10)
    plt.tight_layout(); plt.savefig(os.path.join("results", "confusion_matrices.png"), dpi=150); plt.close()

    fig, ax = plt.subplots(figsize=(5, 3))
    ax.barh(["flow f (L/min)", "vibration (g)", "pressure p (bar)"], forest.feature_importances_[::-1], color="#2E75B6")
    ax.set_title("What the forest looks at (feature importance)", fontsize=10)
    plt.tight_layout(); plt.savefig(os.path.join("results", "feature_importance.png"), dpi=150); plt.close()
    print("\nFALSE ALARMS of the forest on the test rows that are NOT leaks (by type of event):")
    print(fa_df.to_string(index=False))
    print("\nSaved models/ and results/ (table, metrics.json, false_alarms_by_event.csv, two PNG pictures).")


if __name__ == "__main__":
    main()
