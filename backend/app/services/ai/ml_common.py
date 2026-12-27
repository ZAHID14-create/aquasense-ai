"""Shared preprocessing, source-aware splitting, and model metadata helpers (pure NumPy/Pandas)."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.config.settings import BACKEND_DIR
from app.services.data_manager import CentralDataManager

MODELS_META_DIR = BACKEND_DIR / "app" / "data" / "models_meta"

CORE_PHYSICOCHEMICAL_FEATURES = [
    "Potential of Hydrogen (pH)",
    "Electric Conductivity (I 1/4 S/cm)",
    "Calcium (mg/L)",
    "Magnesium (mg/L)",
    "Sodium (mg/L)",
    "Sulphate (mg/L)",
    "Bicarbonate (mg/L)",
    "Total Hardness (mgCaCO3/L)",
    "Total Alkalinity (mg/L as CaCO3)",
]


def prepare_supervised_dataset(
    data_manager: CentralDataManager,
    target: str,
) -> Tuple[pd.DataFrame, pd.Series, pd.Series, List[str], Dict[str, Any]]:
    """Build leak-free feature matrix, target vector, and source_id groups."""
    df = data_manager._require_wq().dataframe.copy()

    if target == "water_type":
        features = CORE_PHYSICOCHEMICAL_FEATURES + ["Chloride (mg/L)"]
        sub = df.loc[df["Water_Type"].isin(["Groundwater", "Surface water"])].copy()
        y = (sub["Water_Type"] == "Surface water").astype(int)
        class_names = {"0": "Groundwater", "1": "Surface water"}
        notes = [
            "Target is actual recorded Water_Type (Groundwater vs Surface water); 4 Suspended sediments rows excluded.",
            "Severe class imbalance exists (~86.8% Groundwater vs ~13.2% Surface water).",
        ]
    elif target == "chloride_high":
        features = CORE_PHYSICOCHEMICAL_FEATURES
        sub = df.loc[df["Chloride (mg/L)"].notna()].copy()
        y = (sub["Chloride (mg/L)"] > 250.0).astype(int)
        class_names = {"0": "Chloride <= 250 mg/L", "1": "Chloride > 250 mg/L"}
        notes = [
            "Target is measured Chloride > 250 mg/L (BIS acceptable threshold) predicted from disjoint major-ion/pH/EC features.",
            "Chloride and TDS are excluded from input features to prevent target leakage.",
        ]
    else:
        raise ValueError(f"Unsupported target '{target}'.")

    valid_mask = sub[features].notna().sum(axis=1) >= 3
    sub = sub.loc[valid_mask]
    y = y.loc[valid_mask]
    X = sub[features].copy()
    groups = sub["_source_id"].astype(str)

    meta = {
        "target": target,
        "class_names": class_names,
        "total_samples": int(len(X)),
        "feature_count": len(features),
        "notes": notes,
    }
    return X, y, groups, features, meta


def source_aware_train_val_test_split(
    X: pd.DataFrame,
    y: pd.Series,
    groups: pd.Series,
    test_size: float = 0.2,
    val_size: float = 0.15,
    random_state: int = 42,
):
    """Split into train, validation, and test sets grouped by source_id to prevent leakage."""
    rng = np.random.RandomState(random_state)
    unique_groups = np.array(sorted(groups.unique()))
    rng.shuffle(unique_groups)

    n_total = len(unique_groups)
    n_test = max(1, int(round(n_total * test_size)))
    n_val = max(1, int(round(n_total * val_size)))

    test_groups = set(unique_groups[:n_test])
    val_groups = set(unique_groups[n_test : n_test + n_val])
    train_groups = set(unique_groups[n_test + n_val :])

    train_mask = groups.isin(train_groups).to_numpy()
    val_mask = groups.isin(val_groups).to_numpy()
    test_mask = groups.isin(test_groups).to_numpy()

    return (
        X.iloc[train_mask],
        X.iloc[val_mask],
        X.iloc[test_mask],
        y.iloc[train_mask],
        y.iloc[val_mask],
        y.iloc[test_mask],
    )


def compute_classification_metrics(y_true: pd.Series, y_pred: np.ndarray) -> Dict[str, Any]:
    """Compute binary classification metrics and confusion matrix in pure NumPy."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    n = len(yt)
    acc = float(np.mean(yt == yp)) if n else 0.0

    tn = int(np.sum((yt == 0) & (yp == 0)))
    fp = int(np.sum((yt == 0) & (yp == 1)))
    fn = int(np.sum((yt == 1) & (yp == 0)))
    tp = int(np.sum((yt == 1) & (yp == 1)))

    def _prf(tp_c: int, fp_c: int, fn_c: int) -> Tuple[float, float, float]:
        p = tp_c / (tp_c + fp_c) if (tp_c + fp_c) > 0 else 0.0
        r = tp_c / (tp_c + fn_c) if (tp_c + fn_c) > 0 else 0.0
        f = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        return p, r, f

    p0, r0, f0 = _prf(tn, fn, fp)
    p1, r1, f1 = _prf(tp, fp, fn)
    w0 = int(np.sum(yt == 0))
    w1 = int(np.sum(yt == 1))
    tot = max(1, w0 + w1)

    return {
        "accuracy": round(acc, 4),
        "precision_weighted": round((p0 * w0 + p1 * w1) / tot, 4),
        "recall_weighted": round((r0 * w0 + r1 * w1) / tot, 4),
        "f1_weighted": round((f0 * w0 + f1 * w1) / tot, 4),
        "f1_macro": round((f0 + f1) / 2.0, 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def save_model_metadata(
    model_key: str,
    metadata: Dict[str, Any],
    meta_dir: Optional[Path] = None,
) -> None:
    target_dir = meta_dir or MODELS_META_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    payload = {**metadata, "saved_at": datetime.now(timezone.utc).isoformat()}
    with open(target_dir / f"{model_key}_meta.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def load_all_model_metadata(meta_dir: Optional[Path] = None) -> Dict[str, Any]:
    target_dir = meta_dir or MODELS_META_DIR
    if not target_dir.exists():
        return {}
    out: Dict[str, Any] = {}
    for p in target_dir.glob("*_meta.json"):
        with open(p, "r", encoding="utf-8") as f:
            out[p.stem.replace("_meta", "")] = json.load(f)
    return out
