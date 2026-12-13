from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

DEFAULT_TARGET = "trips_within_500m"
DEFAULT_FEATURES = ["dist_sc401_m", "stops_within_500m", "pop_total", "area_km2", "pop_density_km2"]


@dataclass(frozen=True)
class ModelRunMetrics:
    model_name: str
    cv_strategy: str
    n_samples: int
    n_folds: int
    mae: float
    rmse: float
    r2: float


@dataclass(frozen=True)
class BaselineEvaluationReport:
    target_variable: str
    cv_strategy: str
    n_samples: int
    features_used: list[str]
    dummy_median: ModelRunMetrics
    ridge_linear: ModelRunMetrics
    beats_dummy_on_rmse: bool
    methodological_note: str


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, float, float]:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = float(1.0 - (ss_res / ss_tot)) if ss_tot > 0 else 0.0
    return round(mae, 4), round(rmse, 4), round(r2, 4)


def _fit_predict_ridge(X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray, alpha: float = 1.0) -> np.ndarray:
    mean_x = np.mean(X_train, axis=0)
    std_x = np.std(X_train, axis=0)
    std_x = np.where(std_x == 0, 1.0, std_x)

    Xs_train = (X_train - mean_x) / std_x
    Xs_test = (X_test - mean_x) / std_x

    # Adiciona intercepto na coluna 0 (sem regularizar o intercepto)
    Phi_train = np.column_stack([np.ones(len(Xs_train)), Xs_train])
    Phi_test = np.column_stack([np.ones(len(Xs_test)), Xs_test])

    reg = np.eye(Phi_train.shape[1], dtype=float) * float(alpha)
    reg[0, 0] = 0.0

    weights = np.linalg.solve(Phi_train.T @ Phi_train + reg, Phi_train.T @ y_train)
    return Phi_test @ weights


def _build_spatial_block_groups(df: pd.DataFrame, n_blocks: int = 4) -> np.ndarray:
    """Cria blocos espaciais determinísticos para evitar vazamento entre setores vizinhos."""
    if "nm_bairro" in df.columns and df["nm_bairro"].notna().any():
        bairros = df["nm_bairro"].fillna("Nao_Informado").astype(str)
        # Ordena bairros de forma determinística e distribui em n_blocks grupos
        unique_b = sorted(bairros.unique().tolist())
        mapping = {b: idx % max(2, min(n_blocks, len(unique_b))) for idx, b in enumerate(unique_b)}
        return bairros.map(mapping).to_numpy(dtype=int)

    if "dist_sc401_m" in df.columns and df["dist_sc401_m"].notna().any():
        q = pd.qcut(
            pd.to_numeric(df["dist_sc401_m"], errors="coerce").fillna(0.0),
            q=max(2, min(n_blocks, len(df))),
            labels=False,
            duplicates="drop",
        )
        return pd.Series(q).fillna(0).astype(int).to_numpy()

    idx_arr = np.arange(len(df))
    return (idx_arr % max(2, min(n_blocks, len(df)))).astype(int)


def train_and_evaluate_baseline(
    df: pd.DataFrame,
    target_variable: str = DEFAULT_TARGET,
    features: list[str] | None = None,
    n_blocks: int = 4,
    ridge_alpha: float = 1.0,
) -> BaselineEvaluationReport:
    """Treina e avalia baseline ingênuo (mediana) e Ridge linear com validação em blocos espaciais."""
    feat_cols = features or [c for c in DEFAULT_FEATURES if c in df.columns and c != target_variable]
    available_feats = [c for c in feat_cols if c in df.columns and c != target_variable]
    if not available_feats:
        raise ValueError("Nenhuma coluna preditora válida disponível para o baseline da Fase 2.")
    if target_variable not in df.columns:
        raise KeyError(f"Variável alvo '{target_variable}' não encontrada no DataFrame.")

    needed = list(dict.fromkeys(available_feats + [target_variable]))
    work = df.dropna(subset=[target_variable]).reset_index(drop=True).copy()
    if len(work) < 6:
        raise ValueError(f"Número insuficiente de amostras válidas ({len(work)}) para validação cruzada em blocos.")

    X_df = work[available_feats].apply(pd.to_numeric, errors="coerce")
    X = X_df.fillna(X_df.median()).to_numpy(dtype=float)
    y = pd.to_numeric(work[target_variable], errors="coerce").to_numpy(dtype=float)

    groups = _build_spatial_block_groups(work, n_blocks=n_blocks)
    unique_groups = np.unique(groups)
    if len(unique_groups) < 2:
        groups = np.arange(len(work)) % max(2, min(n_blocks, len(work)))
        unique_groups = np.unique(groups)

    dummy_preds = np.zeros_like(y, dtype=float)
    ridge_preds = np.zeros_like(y, dtype=float)

    for g in unique_groups:
        test_mask = groups == g
        train_mask = ~test_mask
        if not np.any(train_mask) or not np.any(test_mask):
            continue

        y_train = y[train_mask]
        med_val = float(np.median(y_train))
        dummy_preds[test_mask] = med_val

        ridge_preds[test_mask] = _fit_predict_ridge(
            X[train_mask],
            y_train,
            X[test_mask],
            alpha=ridge_alpha,
        )

    d_mae, d_rmse, d_r2 = _compute_metrics(y, dummy_preds)
    r_mae, r_rmse, r_r2 = _compute_metrics(y, ridge_preds)

    cv_label = f"spatial_block_cv_{len(unique_groups)}_folds"
    return BaselineEvaluationReport(
        target_variable=target_variable,
        cv_strategy=cv_label,
        n_samples=int(len(work)),
        features_used=available_feats,
        dummy_median=ModelRunMetrics(
            model_name="dummy_median",
            cv_strategy=cv_label,
            n_samples=int(len(work)),
            n_folds=int(len(unique_groups)),
            mae=d_mae,
            rmse=d_rmse,
            r2=d_r2,
        ),
        ridge_linear=ModelRunMetrics(
            model_name=f"ridge_linear_alpha_{ridge_alpha}",
            cv_strategy=cv_label,
            n_samples=int(len(work)),
            n_folds=int(len(unique_groups)),
            mae=r_mae,
            rmse=r_rmse,
            r2=r_r2,
        ),
        beats_dummy_on_rmse=bool(r_rmse < d_rmse),
        methodological_note=(
            "Baseline exploratório de alvo único em EPSG:31982 com validação em blocos espaciais "
            "para reduzir vazamento entre vizinhos. Reflete associação estatística de oferta "
            "programada (GTFS), sem inferência causal."
        ),
    )


def persist_baseline_run(engine: Engine, report: BaselineEvaluationReport, notes: str | None = None) -> None:
    """Registra os resultados do baseline ingênuo e do modelo Ridge em analytics_eda.model_baseline_runs."""
    rows = []
    for metrics in [report.dummy_median, report.ridge_linear]:
        rows.append(
            {
                "target_variable": report.target_variable,
                "model_name": metrics.model_name,
                "cv_strategy": metrics.cv_strategy,
                "n_samples": metrics.n_samples,
                "mae": metrics.mae,
                "rmse": metrics.rmse,
                "r2": metrics.r2,
                "notes": notes or report.methodological_note,
            }
        )
    insert_sql = text(
        """
        INSERT INTO analytics_eda.model_baseline_runs (
            target_variable, model_name, cv_strategy, n_samples, mae, rmse, r2, notes
        ) VALUES (
            :target_variable, :model_name, :cv_strategy, :n_samples, :mae, :rmse, :r2, :notes
        )
        """
    )
    with engine.begin() as conn:
        for row in rows:
            conn.execute(insert_sql, row)


def export_baseline_report_json(report: BaselineEvaluationReport, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "target_variable": report.target_variable,
        "cv_strategy": report.cv_strategy,
        "n_samples": report.n_samples,
        "features_used": report.features_used,
        "beats_dummy_on_rmse": report.beats_dummy_on_rmse,
        "dummy_median": report.dummy_median.__dict__,
        "ridge_linear": report.ridge_linear.__dict__,
        "methodological_note": report.methodological_note,
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path
