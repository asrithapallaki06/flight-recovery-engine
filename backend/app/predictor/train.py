"""Train the delay model and compare it to a simple baseline.

Run directly:  python -m app.predictor.train

The baseline guesses each flight's delay chance from the average delay rate for
its departure hour. If XGBoost can't beat that, the model isn't worth using, so
we always report both.
"""
import json

import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score
from xgboost import XGBClassifier

from app.config import DATASETS_DIR, MODEL_META_PATH, MODEL_PATH
from app.data.loader import load_training_frame
from app.predictor.features import build_features


def main() -> dict:
    df = load_training_frame().sort_values("FL_DATE")
    # Time-based split: train on earlier days, test on later days, like real life.
    days = sorted(df["FL_DATE"].unique())
    cutoff = days[int(len(days) * 0.8)]
    train, test = df[df["FL_DATE"] < cutoff], df[df["FL_DATE"] >= cutoff]

    X_train, categories = build_features(train)
    X_test, _ = build_features(test, categories)
    y_train, y_test = train["DEP_DEL15"].astype(int), test["DEP_DEL15"].astype(int)

    # Hold back the last 15% of training days to decide when to stop adding trees.
    # Without this the model keeps memorizing the training months and does worse later.
    val_cut = sorted(train["FL_DATE"].unique())[int(train["FL_DATE"].nunique() * 0.85)]
    fit_mask = (train["FL_DATE"] < val_cut).to_numpy()
    model = XGBClassifier(n_estimators=2000, max_depth=4, learning_rate=0.05, min_child_weight=20,
                          subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0,
                          eval_metric="logloss", early_stopping_rounds=100)
    model.fit(X_train[fit_mask], y_train[fit_mask],
              eval_set=[(X_train[~fit_mask], y_train[~fit_mask])], verbose=False)
    best_trees = model.best_iteration + 1
    # Refit on all training days with the tree count that worked best.
    model = XGBClassifier(n_estimators=best_trees, max_depth=4, learning_rate=0.05, min_child_weight=20,
                          subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, eval_metric="logloss")
    model.fit(X_train, y_train)
    p_model = model.predict_proba(X_test)[:, 1]
    importance = model.get_booster().get_score(importance_type="gain")
    top_features = sorted(importance, key=importance.get, reverse=True)[:6]

    hourly_rate = train.groupby("HOUR")["DEP_DEL15"].mean()
    p_base = test["HOUR"].map(hourly_rate).fillna(y_train.mean()).to_numpy()

    source_file = DATASETS_DIR / "SOURCE.txt"
    source = source_file.read_text().strip() if source_file.exists() else "unknown"
    metrics = {
        "data_source": "real" if source.startswith("real") else "sample",
        "data_detail": source,
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "test_delay_rate": round(float(y_test.mean()), 3),
        "model_auc": round(float(roc_auc_score(y_test, p_model)), 3),
        "baseline_auc": round(float(roc_auc_score(y_test, p_base)), 3),
        "model_brier": round(float(brier_score_loss(y_test, p_model)), 4),
        "baseline_brier": round(float(brier_score_loss(y_test, p_base)), 4),
        "trees": best_trees,
        "top_features": top_features,
    }
    model.save_model(MODEL_PATH)
    MODEL_META_PATH.write_text(json.dumps({
        "categories": categories,
        "columns": list(X_train.columns),
        "metrics": metrics,
    }, indent=2))
    print(json.dumps(metrics, indent=2))
    if metrics["data_source"] == "real":
        print(f"\nTrained on REAL data: {source}")
    else:
        print("\nTrained on SAMPLE data. For real data, first run:\n"
              "  python scripts/download_bts.py --year 2025 --months 6 7 8   (from the repo root)")
    return metrics


if __name__ == "__main__":
    np.random.seed(0)
    main()
