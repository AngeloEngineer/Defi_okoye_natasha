import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from build_features_pg import build_feature_matrix

CORE_DIFF_COLS = [
    "diff_combat_skill",
    "diff_strength",
    "diff_speed_mobility",
]

C_GRID = [0.02, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0]
REPORT_PATH = Path("artifacts/baseline_metrics.json")


def add_core_features(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    out = df.copy()
    prep_scale = np.log1p(out["prep_time_hours"].astype(float).clip(lower=0.0))

    out["stealth_x_allow"] = (
        out["diff_stealth"].astype(float) * out["allow_stealth"].astype(float)
    )
    out["combat_x_prep"] = out["diff_combat_skill"].astype(float) * prep_scale

    feature_cols = CORE_DIFF_COLS + ["stealth_x_allow", "combat_x_prep"]
    return out, feature_cols


def compute_effective_weights(df: pd.DataFrame) -> np.ndarray:
    w = df["sample_weight"].astype(float).to_numpy()
    if "source_type" in df.columns:
        src = df["source_type"].astype(str)
        w = np.where(src == "community_poll", w * 0.30, w)
    if "is_plot_armored" in df.columns:
        armored = df["is_plot_armored"].astype(bool).to_numpy()
        w = np.where(armored, w * 0.50, w)
    return np.clip(w, 1e-4, None)


def make_logreg_pipeline(c_val: float) -> Pipeline:
    params = inspect.signature(LogisticRegression).parameters
    if "alpha" in params:
        clf = LogisticRegression(
            alpha=1.0 / c_val,
            fit_intercept=False,
            solver="lbfgs",
            max_iter=2000,
        )
    else:
        clf = LogisticRegression(
            C=c_val,
            fit_intercept=False,
            solver="lbfgs",
            max_iter=2000,
        )
    return Pipeline(
        steps=[
            ("scaler", StandardScaler(with_mean=False)),
            ("clf", clf),
        ]
    )


def get_splitter(n_groups: int):
    if 2 <= n_groups <= 24:
        return LeaveOneGroupOut(), n_groups
    n_splits = min(5, n_groups)
    return GroupKFold(n_splits=n_splits), n_splits


def eval_oof(
    X: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    groups: np.ndarray,
    c_val: float,
    splitter,
) -> tuple[np.ndarray, list[Pipeline]]:
    oof_preds = np.zeros(len(y), dtype=float)
    models: list[Pipeline] = []

    for train_idx, val_idx in splitter.split(X, y, groups=groups):
        overlap = set(groups[train_idx]) & set(groups[val_idx])
        assert not overlap, f"Fuite détectée sur pair_group: {overlap}"

        pipe = make_logreg_pipeline(c_val)
        pipe.fit(X[train_idx], y[train_idx], clf__sample_weight=w[train_idx])
        oof_preds[val_idx] = pipe.predict_proba(X[val_idx])[:, 1]
        models.append(pipe)

    return oof_preds, models


def check_antisymmetry(models: list[Pipeline], X: np.ndarray) -> float:
    p_pos = np.mean([m.predict_proba(X)[:, 1] for m in models], axis=0)
    p_neg = np.mean([m.predict_proba(-X)[:, 1] for m in models], axis=0)
    max_err = float(np.max(np.abs(p_pos + p_neg - 1.0)))
    assert max_err < 1e-12, f"Rupture d'antisymétrie détectée : max_err={max_err}"
    return max_err


def train_antisymmetric_baseline(df: pd.DataFrame) -> dict:
    df_clean = df.drop_duplicates(subset=["matchup_id", "is_swapped"]).copy()
    df_bin = df_clean[df_clean["label_1_wins"].isin([0.0, 1.0])].copy()
    if df_bin.empty:
        raise ValueError("Aucune ligne binaire (0.0 / 1.0) disponible pour l'entraînement.")

    df_bin, feature_cols = add_core_features(df_bin)

    X = df_bin[feature_cols].astype(float).to_numpy()
    y = df_bin["label_1_wins"].astype(int).to_numpy()
    w = compute_effective_weights(df_bin)
    groups = df_bin["pair_group"].to_numpy()

    n_groups = len(np.unique(groups))
    splitter, n_splits = get_splitter(n_groups)

    dummy_preds = np.full(len(y), 0.5, dtype=float)
    dummy_loss = log_loss(y, dummy_preds, sample_weight=w, labels=[0, 1])
    dummy_brier = brier_score_loss(y, dummy_preds, sample_weight=w)

    # Sélection de C par GroupKFold imbriqué (hors fold de test) pour éviter le biais optimiste
    outer_oof = np.zeros(len(y), dtype=float)
    chosen_cs: list[float] = []
    final_models: list[Pipeline] = []

    for train_idx, val_idx in splitter.split(X, y, groups=groups):
        inner_groups = groups[train_idx]
        inner_splitter, _ = get_splitter(len(np.unique(inner_groups)))

        best_c_fold = C_GRID[0]
        best_inner_loss = float("inf")
        for c_val in C_GRID:
            inner_oof = np.zeros(len(train_idx), dtype=float)
            for tr_i, va_i in inner_splitter.split(X[train_idx], y[train_idx], groups=inner_groups):
                m = make_logreg_pipeline(c_val)
                m.fit(X[train_idx][tr_i], y[train_idx][tr_i], clf__sample_weight=w[train_idx][tr_i])
                inner_oof[va_i] = m.predict_proba(X[train_idx][va_i])[:, 1]
            loss_i = log_loss(y[train_idx], inner_oof, sample_weight=w[train_idx], labels=[0, 1])
            if loss_i < best_inner_loss:
                best_inner_loss = loss_i
                best_c_fold = c_val

        chosen_cs.append(best_c_fold)
        pipe = make_logreg_pipeline(best_c_fold)
        pipe.fit(X[train_idx], y[train_idx], clf__sample_weight=w[train_idx])
        outer_oof[val_idx] = pipe.predict_proba(X[val_idx])[:, 1]
        final_models.append(pipe)

    oof_loss = log_loss(y, outer_oof, sample_weight=w, labels=[0, 1])
    oof_brier = brier_score_loss(y, outer_oof, sample_weight=w)
    oof_acc = accuracy_score(y, (outer_oof >= 0.5).astype(int), sample_weight=w)
    sym_err = check_antisymmetry(final_models, X)
    median_c = float(np.median(chosen_cs))

    print(f"Splits ({type(splitter).__name__}) : {n_splits} | Lignes : {len(df_bin)} | C médian : {median_c}")
    print(f"Dummy (p=0.5) -> Log-loss : {dummy_loss:.4f} | Brier : {dummy_brier:.4f}")
    print(f"LogReg (OOF)  -> Log-loss : {oof_loss:.4f} | Brier : {oof_brier:.4f} | Acc pondérée : {oof_acc:.4f}")
    print(f"Antisymétrie  -> max |P(A,B) + P(B,A) - 1| = {sym_err:.2e}")

    mean_coef = np.mean([m.named_steps["clf"].coef_[0] for m in final_models], axis=0)
    print(pd.DataFrame({"feature": feature_cols, "coef_std_mean": np.round(mean_coef, 4)}).to_string(index=False))

    predictions_on = []
    mask_on = (
        (df_clean["fighter_1_id"] == "mcu_okoye")
        & (df_clean["fighter_2_id"] == "mcu_natasha_romanoff")
    )
    if mask_on.any():
        df_on, _ = add_core_features(df_clean[mask_on])
        df_on = df_on.drop_duplicates(subset=["context_id"])
        X_on = df_on[feature_cols].astype(float).to_numpy()
        p_okoye = np.mean([m.predict_proba(X_on)[:, 1] for m in final_models], axis=0)
        for ctx, prob in zip(df_on["context_id"], p_okoye):
            prob_f = float(prob)
            print(f"MCU Okoye vs Natasha ({ctx}) -> P(Okoye)={prob_f:.3f} | P(Natasha)={1.0 - prob_f:.3f}")
            predictions_on.append(
                {
                    "context_id": ctx,
                    "p_okoye": round(prob_f, 4),
                    "p_natasha": round(1.0 - prob_f, 4),
                }
            )

    metrics = {
        "splitter": type(splitter).__name__,
        "n_splits": n_splits,
        "n_rows_binary": int(len(df_bin)),
        "median_c": median_c,
        "dummy_log_loss": round(float(dummy_loss), 4),
        "dummy_brier": round(float(dummy_brier), 4),
        "oof_log_loss": round(float(oof_loss), 4),
        "oof_brier": round(float(oof_brier), 4),
        "oof_weighted_accuracy": round(float(oof_acc), 4),
        "antisymmetry_max_err": sym_err,
        "coefficients_standardized": {
            feat: round(float(val), 4) for feat, val in zip(feature_cols, mean_coef)
        },
        "okoye_vs_natasha_mcu": predictions_on,
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rapport exporté -> {REPORT_PATH}")
    return metrics


if __name__ == "__main__":
    df_feat = build_feature_matrix(exclude_cross_universe=True)
    train_antisymmetric_baseline(df_feat)