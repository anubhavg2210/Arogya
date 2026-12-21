"""Train and evaluate the multi-target ML cost estimator on data/ml_cost_training.csv.

Compares RandomForestRegressor vs. ExtraTreesRegressor vs. HistGradientBoosting
(wrapped in MultiOutputRegressor) on an 80/20 holdout split predicting all 4
itemized cost components simultaneously so:
    base_treatment_cost_inr + diagnostics_cost_inr + medicines_cost_inr + followup_cost_inr == total_cost_inr

Usage:
    backend/.venv/Scripts/python.exe ai/train_cost_model.py
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, train_test_split
from sklearn.multioutput import MultiOutputRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "ml_cost_training.csv"
MODELS_DIR = PROJECT_ROOT / "ai" / "models"
MODEL_PATH = MODELS_DIR / "cost_model.joblib"
METRICS_PATH = MODELS_DIR / "cost_model_metrics.json"

CAT_COLS = ["city_tier", "hospital_category", "specialty", "treatment_type", "room_category"]
NUM_COLS = ["stay_days", "num_tests"]
FEATURE_COLS = CAT_COLS + NUM_COLS
TARGET_COLS = [
    "base_treatment_cost_inr",
    "diagnostics_cost_inr",
    "medicines_cost_inr",
    "followup_cost_inr",
]


def _make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CAT_COLS,
            ),
            ("num", "passthrough", NUM_COLS),
        ]
    )


def _evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_pred_clipped = np.clip(y_pred, 0.0, None)
    true_total = y_true.sum(axis=1)
    pred_total = y_pred_clipped.sum(axis=1)
    mae_total = float(mean_absolute_error(true_total, pred_total))
    rmse_total = float(math.sqrt(mean_squared_error(true_total, pred_total)))
    r2_total = float(r2_score(true_total, pred_total))
    mape_total = float(np.mean(np.abs(true_total - pred_total) / np.maximum(true_total, 1.0)) * 100.0)
    per_target_mae = {
        col: round(float(mean_absolute_error(y_true[:, idx], y_pred_clipped[:, idx])), 2)
        for idx, col in enumerate(TARGET_COLS)
    }
    per_target_r2 = {
        col: round(float(r2_score(y_true[:, idx], y_pred_clipped[:, idx])), 4)
        for idx, col in enumerate(TARGET_COLS)
    }
    return {
        "total_mae_inr": round(mae_total, 2),
        "total_rmse_inr": round(rmse_total, 2),
        "total_r2": round(r2_total, 4),
        "total_mape_percent": round(mape_total, 2),
        "component_mae_inr": per_target_mae,
        "component_r2": per_target_r2,
    }


def _extract_feature_importances(pipeline: Pipeline) -> list[dict[str, float | str]]:
    pre = pipeline.named_steps["preprocessor"]
    reg = pipeline.named_steps["regressor"]
    names = list(pre.get_feature_names_out())
    importances = None
    if hasattr(reg, "feature_importances_"):
        importances = reg.feature_importances_
    elif hasattr(reg, "estimators_") and all(hasattr(e, "feature_importances_") for e in reg.estimators_):
        importances = np.mean([e.feature_importances_ for e in reg.estimators_], axis=0)
    if importances is None:
        return []
    pairs = sorted(zip(names, importances), key=lambda x: x[1], reverse=True)[:10]
    return [{"feature": n.replace("cat__", "").replace("num__", ""), "importance": round(float(v), 4)} for n, v in pairs]


def train() -> dict:
    df = pd.read_csv(DATA_PATH)
    X = df[FEATURE_COLS]
    y = df[TARGET_COLS].to_numpy(dtype=float)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42
    )

    candidates = {
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=160,
            max_depth=16,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1,
        ),
        "ExtraTreesRegressor": ExtraTreesRegressor(
            n_estimators=120,
            max_depth=16,
            min_samples_leaf=2,
            bootstrap=True,
            random_state=42,
            n_jobs=-1,
        ),
        "HistGradientBoosting": MultiOutputRegressor(
            HistGradientBoostingRegressor(max_iter=250, learning_rate=0.08, max_depth=8, random_state=42)
        ),
    }

    # Note: keep log1p? Raw INR preserves tree-spread uncertainty cleanly for min/max bands;
    # evaluate candidates directly on MAPE & total MAE.
    results: dict[str, dict] = {}
    fitted: dict[str, Pipeline] = {}
    for name, estimator in candidates.items():
        pipe = Pipeline([("preprocessor", _make_preprocessor()), ("regressor", estimator)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        metrics = _evaluate_predictions(y_test, preds)
        results[name] = metrics
        fitted[name] = pipe
        print(
            f"[{name}] total_MAE=Rs.{metrics['total_mae_inr']} | "
            f"RMSE=Rs.{metrics['total_rmse_inr']} | R2={metrics['total_r2']} | "
            f"MAPE={metrics['total_mape_percent']}%"
        )

    # Pick best balance of high R2 and low MAPE (protects both large surgeries and small OPD bills)
    best_name = max(
        results,
        key=lambda k: results[k]["total_r2"] - 0.0025 * results[k]["total_mape_percent"],
    )
    best_pipe = fitted[best_name]
    best_metrics = results[best_name]
    train_metrics = _evaluate_predictions(y_train, best_pipe.predict(X_train))
    importances = _extract_feature_importances(best_pipe)

    # Per-treatment breakdown on holdout split
    test_preds = np.clip(best_pipe.predict(X_test), 0.0, None)
    per_treatment: dict[str, dict[str, float]] = {}
    for tt in sorted(X_test["treatment_type"].unique()):
        mask = (X_test["treatment_type"] == tt).to_numpy()
        if int(mask.sum()) >= 5:
            m_tt = _evaluate_predictions(y_test[mask], test_preds[mask])
            per_treatment[str(tt)] = {
                "count": int(mask.sum()),
                "r2": m_tt["total_r2"],
                "mae_inr": m_tt["total_mae_inr"],
                "mape_percent": m_tt["total_mape_percent"],
            }

    # 5-fold cross-validation + conformal residual quantile for calibrated intervals
    kf = KFold(n_splits=5, shuffle=True, random_state=42)
    cv_r2s, cv_maes, cv_mapes = [], [], []
    oof_rel_errors: list[np.ndarray] = []
    for tr_idx, te_idx in kf.split(X):
        if best_name == "ExtraTreesRegressor":
            cv_est = ExtraTreesRegressor(
                n_estimators=120, max_depth=16, min_samples_leaf=2, bootstrap=True, random_state=42, n_jobs=-1
            )
        elif best_name == "RandomForestRegressor":
            cv_est = RandomForestRegressor(
                n_estimators=160, max_depth=16, min_samples_leaf=2, random_state=42, n_jobs=-1
            )
        else:
            cv_est = MultiOutputRegressor(
                HistGradientBoostingRegressor(max_iter=250, learning_rate=0.08, max_depth=8, random_state=42)
            )
        cv_pipe = Pipeline([("preprocessor", _make_preprocessor()), ("regressor", cv_est)])
        cv_pipe.fit(X.iloc[tr_idx], y[tr_idx])
        fold_pred = np.clip(cv_pipe.predict(X.iloc[te_idx]), 0.0, None)
        m_fold = _evaluate_predictions(y[te_idx], fold_pred)
        cv_r2s.append(m_fold["total_r2"])
        cv_maes.append(m_fold["total_mae_inr"])
        cv_mapes.append(m_fold["total_mape_percent"])
        true_tot = y[te_idx].sum(axis=1)
        pred_tot = fold_pred.sum(axis=1)
        oof_rel_errors.append(np.abs(true_tot - pred_tot) / np.maximum(pred_tot, 1.0))

    all_rel = np.concatenate(oof_rel_errors)
    # 75th percentile absolute relative residual gives ~75% nominal empirical coverage
    calibrated_rel_q75 = round(float(np.percentile(all_rel, 75)), 4)
    cv_summary = {
        "folds": 5,
        "r2_mean": round(float(np.mean(cv_r2s)), 4),
        "r2_std": round(float(np.std(cv_r2s)), 4),
        "mae_mean_inr": round(float(np.mean(cv_maes)), 2),
        "mape_mean_percent": round(float(np.mean(cv_mapes)), 2),
        "calibrated_rel_halfwidth_p75": calibrated_rel_q75,
    }
    print(
        f"\n[Train vs Holdout - {best_name}] train_R2={train_metrics['total_r2']} "
        f"train_MAE=Rs.{train_metrics['total_mae_inr']} | test_R2={best_metrics['total_r2']} "
        f"test_MAE=Rs.{best_metrics['total_mae_inr']}"
    )
    print(
        f"[5-fold CV - {best_name}] R2={cv_summary['r2_mean']} +/- {cv_summary['r2_std']} | "
        f"MAE=Rs.{cv_summary['mae_mean_inr']} | MAPE={cv_summary['mape_mean_percent']}% | "
        f"cal_p75_rel=+/-{calibrated_rel_q75*100:.1f}%"
    )

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model_name": best_name,
        "pipeline": best_pipe,
        "feature_cols": FEATURE_COLS,
        "cat_cols": CAT_COLS,
        "num_cols": NUM_COLS,
        "target_cols": TARGET_COLS,
        "known_specialties": sorted(df["specialty"].unique().tolist()),
        "known_categories": {col: sorted(df[col].unique().tolist()) for col in CAT_COLS},
        "calibrated_rel_halfwidth": calibrated_rel_q75,
        "trained_rows": int(len(df)),
        "data_source": "synthetic_ml_cost_training_v2",
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(bundle, MODEL_PATH, compress=3)

    report = {
        "selected_model": best_name,
        "selected_metrics": best_metrics,
        "train_metrics": {
            "total_r2": train_metrics["total_r2"],
            "total_mae_inr": train_metrics["total_mae_inr"],
        },
        "per_treatment_metrics": per_treatment,
        "cross_validation_5fold": cv_summary,
        "all_models_comparison": results,
        "top_feature_importances": importances,
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "total_rows": int(len(df)),
        "known_specialties_count": int(df["specialty"].nunique()),
        "known_specialties": bundle["known_specialties"],
        "data_source": bundle["data_source"],
        "trained_at": bundle["trained_at"],
    }
    METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved best model ({best_name}) -> {MODEL_PATH}")
    print(f"Saved metrics report -> {METRICS_PATH}")
    return report


if __name__ == "__main__":
    train()
